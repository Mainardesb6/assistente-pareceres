"""Fixtures compartilhadas."""

from __future__ import annotations

from pathlib import Path

import pytest

from parecer.config import Config
from parecer.indice.indice import Indice
from parecer.servico import ServicoConsulta

RAIZ = Path(__file__).resolve().parents[1]
CORPUS = RAIZ / "corpus" / "exemplos"

NORMA_MINIMA = """---
id: lei-teste-1-2020
tipo: lei
numero: 1
ano: 2020
ementa: Norma minima de teste.
ficticia: true
---
Art. 1º O prazo de entrega será de 30 (trinta) dias corridos.
§ 1º O prazo poderá ser prorrogado uma única vez, por igual período.
I - mediante justificativa escrita;
II - antes do vencimento.
Art. 2º (Revogado)
"""


@pytest.fixture(scope="session")
def indice() -> Indice:
    return Indice.a_partir_do_corpus(CORPUS)


@pytest.fixture
def servico(tmp_path, indice: Indice) -> ServicoConsulta:
    config = Config(corpus_dir=CORPUS, dados_dir=tmp_path, limiar_relevancia=0.25)
    config.preparar_diretorios()
    return ServicoConsulta(config, indice=indice)
