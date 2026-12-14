"""Portas do dominio.

O nucleo declara o que precisa; ``indice`` e ``geracao`` decidem como. Trocar
TF-IDF por embeddings, ou o gerador extrativo por um LLM, nao toca o dominio -
e e isso que permite comparar as alternativas no capitulo de avaliacao.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from typing import Protocol, runtime_checkable

from parecer.dominio.modelos import Citacao, Dispositivo, Passagem, Resposta


@runtime_checkable
class Recuperador(Protocol):
    """Devolve os dispositivos mais relevantes para uma pergunta."""

    nome: str

    def indexar(self, dispositivos: Sequence[Dispositivo]) -> None: ...

    def buscar(self, pergunta: str, k: int) -> list[tuple[str, float]]:
        """Pares (id_dispositivo, escore), do mais relevante para o menos."""
        ...


@runtime_checkable
class Gerador(Protocol):
    """Monta a resposta a partir das passagens recuperadas."""

    nome: str

    def gerar(
        self, pergunta: str, passagens: Sequence[Passagem], data_referencia: date
    ) -> Resposta: ...


@runtime_checkable
class ValidadorCitacoes(Protocol):
    """Confere, contra o indice, toda citacao que a resposta afirma."""

    def validar(self, texto: str, passagens: Sequence[Passagem]) -> list[Citacao]: ...
