"""Servico de aplicacao: orquestra indice, gerador e validador.

Esta e a unica camada que conhece arquivos, configuracao e a ordem das etapas.
O dominio nao sabe que existe Parquet nem HTTP; a API nao sabe como se valida
uma citacao.
"""

from __future__ import annotations

import logging
from datetime import date
from pathlib import Path

from parecer.config import Config, carregar_config
from parecer.dominio.erros import IndiceAusente
from parecer.dominio.modelos import Confianca, Resposta
from parecer.geracao.extrativo import GeradorExtrativo, relevancia
from parecer.geracao.validador import Validador, renderizar, reprovadas
from parecer.indice.indice import Indice

log = logging.getLogger(__name__)


class ServicoConsulta:
    """Fachada usada pela API, pela CLI e pela avaliacao."""

    def __init__(
        self,
        config: Config | None = None,
        *,
        indice: Indice | None = None,
        gerador: object | None = None,
    ) -> None:
        self.config = config or carregar_config()
        self._indice = indice
        self._gerador = gerador or GeradorExtrativo(limiar=self.config.limiar_relevancia)
        self._validador: Validador | None = None

    # ------------------------------------------------------------- carregamento
    @property
    def indice(self) -> Indice:
        if self._indice is None:
            self._indice = Indice.carregar(
                self.config.indice, k_rrf=self.config.k_rrf, braco=self.config.braco
            )
        return self._indice

    @property
    def validador(self) -> Validador:
        if self._validador is None:
            self._validador = Validador(self.indice.dispositivos)
        return self._validador

    @property
    def pronto(self) -> bool:
        try:
            return not self.indice.vazio
        except IndiceAusente:
            return False

    # ----------------------------------------------------------------- consulta
    def consultar(
        self,
        pergunta: str,
        *,
        data_referencia: date | None = None,
        top_k: int | None = None,
        incluir_revogados: bool = False,
    ) -> Resposta:
        referencia = data_referencia or date.today()
        k = top_k or self.config.top_k

        passagens = self.indice.buscar(
            pergunta,
            top_k=k,
            data_referencia=referencia,
            incluir_revogados=incluir_revogados,
        )
        cobertura = self.indice.lexical.cobertura(pergunta)

        resposta = self._gerador.gerar(
            pergunta, passagens, referencia, cobertura=cobertura
        )

        # Validacao depois da geracao, sempre - inclusive sobre a saida do
        # gerador extrativo, que em tese nao erra. Confiar que um componente
        # nao erra e exatamente o que esta sob teste aqui.
        citacoes = self.validador.validar(resposta.texto, passagens)
        invalidas = reprovadas(citacoes)

        texto = resposta.texto
        confianca = resposta.confianca
        alertas = list(resposta.alertas)

        if invalidas and confianca is not Confianca.ABSTENCAO:
            log.warning("resposta bloqueada: %s citacao(oes) reprovada(s)", len(invalidas))
            texto = (
                "A resposta gerada foi bloqueada pelo validador de citações: "
                "ela apoiava-se em dispositivo que não consta do corpus recuperado. "
                "Nenhum conteúdo não verificável é apresentado.\n\n"
                "Dispositivos recuperados para a consulta estão listados abaixo, "
                "para conferência direta."
            )
            confianca = Confianca.BAIXA
            alertas.append(
                f"{len(invalidas)} citação(ões) reprovada(s): "
                + "; ".join(sorted({c.motivo or "" for c in invalidas}))
            )

        return Resposta(
            pergunta=pergunta,
            texto=renderizar(texto, passagens),
            confianca=confianca,
            passagens=passagens,
            citacoes=citacoes,
            alertas=alertas,
            data_referencia=referencia,
            gerador=resposta.gerador,
            corpus_ficticio=self.indice.corpus_ficticio,
        )

    def relevancia_da_consulta(self, pergunta: str, top_k: int = 1) -> float:
        passagens = self.indice.buscar(pergunta, top_k=top_k)
        return relevancia(self.indice.lexical.cobertura(pergunta), passagens)

    # ----------------------------------------------------------------- indexacao
    def indexar(self, corpus_dir: Path | None = None) -> dict[str, float | bool]:
        diretorio = corpus_dir or self.config.corpus_dir
        indice = Indice.a_partir_do_corpus(
            diretorio, k_rrf=self.config.k_rrf, braco=self.config.braco
        )
        indice.salvar(self.config.indice)
        self._indice = indice
        self._validador = None
        return indice.resumo()
