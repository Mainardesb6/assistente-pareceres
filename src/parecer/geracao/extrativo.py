"""Gerador extrativo: a resposta e montada com o texto da propria norma.

Por que o padrao e extrativo, e nao um LLM:

* **roda offline**, sem chave de API, o que torna a suite de testes
  deterministica e o projeto reproduzivel por quem avaliar o trabalho;
* **e fundamentado por construcao** - como nenhuma frase e inventada, serve de
  piso de comparacao: qualquer ganho do LLM precisa ser medido contra ele;
* **nao alucina citacao**, o que isola a variavel na hora de avaliar o
  validador.

A limitacao e real e esta declarada: ele nao sintetiza nem concilia
dispositivos de normas diferentes; apresenta o que encontrou, na ordem em que
encontrou. Para sintese, use o adaptador de LLM - com o validador no caminho.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from datetime import date

from parecer.dominio.modelos import Confianca, Passagem, Resposta


def relevancia(cobertura: float, passagens: Sequence[Passagem]) -> float:
    """Media geometrica entre cobertura de termos e similaridade do topo.

    Exige os dois sinais: vocabulario distintivo presente no corpus **e**
    proximidade semantica. Qualquer um sozinho produz falso positivo - uma
    pergunta tributaria pontua bem no cosseno so por dividir palavras
    genericas com um corpus de contratacoes.
    """
    if not passagens:
        return 0.0
    return math.sqrt(max(cobertura, 0.0) * max(passagens[0].escore_semantico, 0.0))


# Faixas calibradas sobre a distribuicao de relevancia do conjunto dourado:
# a mediana das perguntas validas fica em 0,49 e o primeiro quartil em 0,39.
# Marcar como BAIXA metade das perguntas que o sistema responde corretamente
# treinaria o usuario a ignorar o indicador - que e o pior desfecho possivel
# para um sinal de confianca.
RELEVANCIA_ALTA = 0.48
RELEVANCIA_MEDIA = 0.36


def _confianca(valor: float, passagens: Sequence[Passagem], limiar: float) -> Confianca:
    if valor < limiar or not passagens:
        return Confianca.ABSTENCAO

    topo = passagens[0]
    # Os dois recuperadores concordarem no primeiro lugar e o sinal mais forte
    # de que a passagem certa foi encontrada: um confirma o outro por caminhos
    # independentes (termo exato x proximidade vetorial).
    concordam = topo.posicao_lexical == 1 and topo.posicao_semantica == 1

    if valor >= RELEVANCIA_ALTA and concordam:
        return Confianca.ALTA
    if valor >= RELEVANCIA_MEDIA or (concordam and valor >= limiar * 1.2):
        return Confianca.MEDIA
    return Confianca.BAIXA


class GeradorExtrativo:
    """Monta a resposta a partir do texto dos dispositivos recuperados."""

    nome = "extrativo"

    def __init__(self, *, limiar: float = 0.25, max_dispositivos: int = 4) -> None:
        self.limiar = limiar
        self.max_dispositivos = max_dispositivos

    def gerar(
        self,
        pergunta: str,
        passagens: Sequence[Passagem],
        data_referencia: date,
        *,
        cobertura: float = 1.0,
    ) -> Resposta:
        valor = relevancia(cobertura, passagens)
        confianca = _confianca(valor, passagens, self.limiar)

        if confianca is Confianca.ABSTENCAO:
            return Resposta(
                pergunta=pergunta,
                texto=(
                    "Não encontrei no corpus indexado dispositivo que responda a esta "
                    "pergunta com segurança. Reformule com os termos usados pela norma, "
                    "ou verifique se a norma aplicável já foi incluída no corpus."
                ),
                confianca=Confianca.ABSTENCAO,
                passagens=list(passagens[:3]),
                data_referencia=data_referencia,
                gerador=self.nome,
                alertas=[
                    f"relevância {valor:.2f} abaixo do limiar {self.limiar:.2f}",
                    "nenhuma resposta é melhor do que uma resposta sem fundamento",
                ],
            )

        selecionadas = list(passagens[: self.max_dispositivos])
        linhas = ["Os dispositivos abaixo tratam da questão:", ""]
        for passagem in selecionadas:
            marcador = f"[[cit:{passagem.dispositivo.id_dispositivo}]]"
            linhas.append(f"- {marcador}: «{passagem.dispositivo.texto}»")

        alertas: list[str] = []
        normas = {p.norma.id_norma for p in selecionadas}
        if len(normas) > 1:
            alertas.append(
                "os dispositivos vêm de normas diferentes; confira a hierarquia "
                "e a compatibilidade entre elas antes de concluir"
            )
        if confianca is Confianca.BAIXA:
            alertas.append(
                "relevância próxima do limiar: trate o resultado como indicação "
                "de onde procurar, não como resposta"
            )

        return Resposta(
            pergunta=pergunta,
            texto="\n".join(linhas),
            confianca=confianca,
            passagens=selecionadas,
            data_referencia=data_referencia,
            gerador=self.nome,
            alertas=alertas,
        )
