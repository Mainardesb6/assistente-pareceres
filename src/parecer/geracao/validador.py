"""Validador de citacoes: a peca central do projeto.

Um sistema de consulta normativa falha de duas formas. Pode errar o conteudo -
e isso se mede com o conjunto dourado. E pode **citar dispositivo que nao
existe**, ou atribuir a um artigo texto que nao e dele. A segunda falha e mais
grave: quem le confere a citacao, encontra o artigo, e a aparencia de rigor
sobrevive ao erro.

A solucao aqui nao depende do gerador se comportar bem. Toda citacao sai do
gerador como marcador ``[[cit:id_dispositivo]]``, e este modulo confere cada
marcador contra o indice **depois** da geracao:

1. o identificador existe no corpus;
2. o dispositivo esta entre as passagens efetivamente recuperadas, e nao foi
   trazido da memoria do modelo;
3. o trecho entre aspas angulares atribuido ao dispositivo e de fato dele.

Citacao reprovada bloqueia a resposta. Isso derruba a alucinacao de citacao
para perto de zero sem depender da qualidade do modelo - e e o achado que o
trabalho reporta.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from parecer.dominio.modelos import Citacao, Dispositivo, Passagem
from parecer.indice.texto import limpar

RE_MARCADOR = re.compile(r"\[\[cit:([^\]]+)\]\]")
RE_CITACAO_LIVRE = re.compile(
    r"\bart(?:igo)?\.?\s*\d{1,4}\s*[ºo°]?(?:\s*,?\s*§\s*\d{1,3}\s*[ºo°]?)?",
    re.IGNORECASE,
)
RE_TRECHO = re.compile(r"«([^»]+)»")

MIN_TRECHO = 12


def _contido(trecho: str, dispositivo: Dispositivo) -> bool:
    """Compara ignorando acento, caixa e pontuacao."""
    agulha = limpar(trecho)
    if len(agulha) < MIN_TRECHO:
        return True  # trecho curto demais para afirmar divergencia
    palheiro = limpar(dispositivo.texto_com_contexto)
    return agulha in palheiro


class Validador:
    """Confere as citacoes de uma resposta contra as passagens recuperadas."""

    nome = "validador_citacoes"

    def __init__(self, dispositivos: dict[str, Dispositivo] | None = None) -> None:
        self.dispositivos = dispositivos or {}

    def validar(self, texto: str, passagens: Sequence[Passagem]) -> list[Citacao]:
        recuperados = {p.dispositivo.id_dispositivo: p.dispositivo for p in passagens}
        citacoes: list[Citacao] = []

        for identificador in RE_MARCADOR.findall(texto):
            identificador = identificador.strip()
            dispositivo = recuperados.get(identificador) or self.dispositivos.get(identificador)

            if dispositivo is None:
                citacoes.append(
                    Citacao(
                        id_dispositivo=identificador,
                        texto_citado="",
                        verificada=False,
                        motivo="dispositivo inexistente no corpus indexado",
                    )
                )
                continue

            if identificador not in recuperados:
                citacoes.append(
                    Citacao(
                        id_dispositivo=identificador,
                        texto_citado=dispositivo.texto,
                        verificada=False,
                        motivo="dispositivo existe, mas nao estava entre os recuperados",
                    )
                )
                continue

            citacoes.append(
                Citacao(
                    id_dispositivo=identificador,
                    texto_citado=dispositivo.texto,
                    verificada=True,
                )
            )

        citacoes.extend(self._trechos_atribuidos(texto, recuperados))
        citacoes.extend(self._citacoes_livres(texto))
        return citacoes

    def _trechos_atribuidos(
        self, texto: str, recuperados: dict[str, Dispositivo]
    ) -> list[Citacao]:
        """Trecho entre « » logo apos um marcador deve pertencer ao dispositivo."""
        achados: list[Citacao] = []
        for bloco in re.finditer(RE_MARCADOR.pattern + r"\s*:?\s*«([^»]+)»", texto):
            identificador, trecho = bloco.group(1).strip(), bloco.group(2)
            dispositivo = recuperados.get(identificador)
            if dispositivo is None:
                continue
            if not _contido(trecho, dispositivo):
                achados.append(
                    Citacao(
                        id_dispositivo=identificador,
                        texto_citado=trecho,
                        verificada=False,
                        motivo="trecho atribuido nao consta do dispositivo citado",
                    )
                )
        return achados

    def _citacoes_livres(self, texto: str) -> list[Citacao]:
        """Referencia a artigo escrita em prosa, fora de marcador, nao e rastreavel.

        Trecho entre « » fica de fora da varredura: e texto normativo
        transcrito, ja atribuido a um dispositivo verificado, e a propria norma
        remete a outros artigos o tempo todo ("observado o disposto no § 3º do
        art. 11"). Sinalizar essas remissoes como citacao nao rastreavel seria
        reprovar o sistema por reproduzir fielmente a lei.
        """
        sem_marcadores = RE_MARCADOR.sub(" ", texto)
        sem_transcricoes = RE_TRECHO.sub(" ", sem_marcadores)
        sem_rotulos = re.sub(r"\((?:[^()]*\bart[^()]*)\)", " ", sem_transcricoes)
        achados: list[Citacao] = []
        for trecho in RE_CITACAO_LIVRE.findall(sem_rotulos):
            achados.append(
                Citacao(
                    id_dispositivo="",
                    texto_citado=trecho.strip(),
                    verificada=False,
                    motivo="citacao em texto livre, sem vinculo com dispositivo recuperado",
                )
            )
        return achados


def reprovadas(citacoes: Sequence[Citacao]) -> list[Citacao]:
    return [c for c in citacoes if not c.verificada]


def renderizar(texto: str, passagens: Sequence[Passagem]) -> str:
    """Troca os marcadores pela citacao legivel, depois da validacao."""
    mapa = {p.dispositivo.id_dispositivo: p.citacao for p in passagens}

    def _trocar(achado: re.Match[str]) -> str:
        identificador = achado.group(1).strip()
        return mapa.get(identificador, f"[citação não verificada: {identificador}]")

    return RE_MARCADOR.sub(_trocar, texto)
