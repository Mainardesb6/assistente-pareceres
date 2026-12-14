"""Conjunto dourado: perguntas com os dispositivos que as respondem."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ItemDourado:
    id: str
    pergunta: str
    dispositivos: list[str]
    referencia: str = ""
    fora_do_corpus: bool = False


@dataclass
class ConjuntoDourado:
    descricao: str
    itens: list[ItemDourado]

    @property
    def respondiveis(self) -> list[ItemDourado]:
        return [i for i in self.itens if not i.fora_do_corpus]

    @property
    def negativos(self) -> list[ItemDourado]:
        """Perguntas cuja resposta correta e a abstencao.

        Sem elas a avaliacao mede so metade do problema: um sistema que sempre
        responde pontua bem em recall e e inutil na pratica.
        """
        return [i for i in self.itens if i.fora_do_corpus]


def carregar_conjunto(caminho: Path) -> ConjuntoDourado:
    dados = json.loads(caminho.read_text(encoding="utf-8"))
    itens = [
        ItemDourado(
            id=item["id"],
            pergunta=item["pergunta"],
            dispositivos=list(item.get("dispositivos", [])),
            referencia=item.get("referencia", ""),
            fora_do_corpus=bool(item.get("fora_do_corpus", False)),
        )
        for item in dados["itens"]
    ]
    return ConjuntoDourado(descricao=dados.get("descricao", ""), itens=itens)


def validar_contra_indice(conjunto: ConjuntoDourado, ids_existentes: set[str]) -> list[str]:
    """Aponta referencias a dispositivos que nao existem no corpus."""
    problemas: list[str] = []
    for item in conjunto.itens:
        for identificador in item.dispositivos:
            if identificador not in ids_existentes:
                problemas.append(f"{item.id}: {identificador}")
    return problemas
