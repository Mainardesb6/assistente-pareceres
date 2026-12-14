"""Testes das metricas e do experimento comparativo."""

import math
from pathlib import Path

import pytest

from parecer.avaliacao import metricas
from parecer.avaliacao.conjunto import carregar_conjunto, validar_contra_indice
from parecer.avaliacao.experimento import BRACOS, rodar_experimento
from parecer.indice.indice import Indice

CONJUNTO = Path(__file__).resolve().parents[1] / "corpus" / "exemplos" / "conjunto_dourado.json"


def test_recall_e_precisao() -> None:
    recuperados = ["a", "b", "c", "d"]
    relevantes = ["b", "d"]
    assert metricas.recall_em_k(recuperados, relevantes, 2) == pytest.approx(0.5)
    assert metricas.recall_em_k(recuperados, relevantes, 4) == pytest.approx(1.0)
    assert metricas.precisao_em_k(recuperados, relevantes, 4) == pytest.approx(0.5)


def test_mrr_usa_a_primeira_posicao_relevante() -> None:
    assert metricas.rr(["x", "y", "alvo"], ["alvo"]) == pytest.approx(1 / 3)
    assert metricas.rr(["x"], ["alvo"]) == 0.0


def test_ndcg_premia_relevante_no_topo() -> None:
    topo = metricas.ndcg_em_k(["alvo", "x", "y"], ["alvo"], 10)
    fundo = metricas.ndcg_em_k(["x", "y", "alvo"], ["alvo"], 10)
    assert topo > fundo
    assert topo == pytest.approx(1.0)


def test_metricas_sem_relevantes_devolvem_nan() -> None:
    assert math.isnan(metricas.recall_em_k(["a"], [], 3))


def test_conjunto_dourado_so_cita_dispositivos_existentes(indice: Indice) -> None:
    """Guarda-costas: um id errado no conjunto invalidaria toda a avaliação."""
    conjunto = carregar_conjunto(CONJUNTO)
    assert validar_contra_indice(conjunto, set(indice.dispositivos)) == []


def test_conjunto_tem_negativos() -> None:
    conjunto = carregar_conjunto(CONJUNTO)
    assert conjunto.negativos, "sem negativos, mede-se só metade do problema"


def test_experimento_cobre_os_tres_bracos(indice: Indice) -> None:
    conjunto = carregar_conjunto(CONJUNTO)
    resultado = rodar_experimento(indice, conjunto, k=10, limiar=0.25)
    assert set(resultado.bracos) == set(BRACOS)
    for nome in BRACOS:
        agregado = resultado.bracos[nome].agregado()
        assert 0.0 <= agregado["recall@10"] <= 1.0
        assert 0.0 <= agregado["mrr"] <= 1.0


def test_recuperacao_encontra_a_maioria_das_respostas(indice: Indice) -> None:
    conjunto = carregar_conjunto(CONJUNTO)
    resultado = rodar_experimento(indice, conjunto, k=10, limiar=0.25)
    assert resultado.bracos["hibrido"].agregado()["acerto@5"] >= 0.8


def test_abstencao_separa_pergunta_fora_do_corpus(indice: Indice) -> None:
    conjunto = carregar_conjunto(CONJUNTO)
    resultado = rodar_experimento(indice, conjunto, k=10, limiar=0.25)
    assert resultado.abstencao["taxa_abstencao_correta"] == pytest.approx(1.0)
    assert resultado.abstencao["margem_separacao"] > 0


def test_validador_bloqueia_todas_as_sabotagens(indice: Indice) -> None:
    conjunto = carregar_conjunto(CONJUNTO)
    resultado = rodar_experimento(indice, conjunto, k=10, limiar=0.25)
    assert resultado.citacoes["aprovacao_de_resposta_fundamentada"] == pytest.approx(1.0)
    assert resultado.citacoes["bloqueio_de_id_inventado"] == pytest.approx(1.0)
    assert resultado.citacoes["bloqueio_de_trecho_falso"] == pytest.approx(1.0)
    assert resultado.citacoes["bloqueio_de_dispositivo_nao_recuperado"] == pytest.approx(1.0)


PARAFRASEADO = (
    Path(__file__).resolve().parents[1] / "corpus" / "exemplos" / "conjunto_parafraseado.json"
)


def test_conjunto_original_reusa_o_vocabulario_das_normas(indice: Indice) -> None:
    """Documenta o viés: as perguntas foram escritas lendo o texto legal."""
    resultado = rodar_experimento(indice, carregar_conjunto(CONJUNTO), k=10, limiar=0.25)
    assert resultado.sobreposicao["sobreposicao_media"] > 0.5


def test_conjunto_parafraseado_evita_o_vocabulario_das_normas(indice: Indice) -> None:
    """Guarda-costas: se alguém editar as paráfrases usando os termos da norma,
    o experimento volta a medir o redator em vez do método."""
    resultado = rodar_experimento(indice, carregar_conjunto(PARAFRASEADO), k=10, limiar=0.25)
    assert resultado.sobreposicao["sobreposicao_media"] < 0.25


def test_desempenho_cai_muito_com_pergunta_parafraseada(indice: Indice) -> None:
    """Resultado central do trabalho, travado em teste para não se perder.

    Os números do conjunto original estavam inflados pelo vazamento de
    vocabulário. Com pergunta em linguagem natural o recall despenca.
    """
    original = rodar_experimento(indice, carregar_conjunto(CONJUNTO), k=10, limiar=0.25)
    parafraseado = rodar_experimento(indice, carregar_conjunto(PARAFRASEADO), k=10, limiar=0.25)

    recall_original = original.bracos["hibrido"].agregado()["recall@10"]
    recall_parafraseado = parafraseado.bracos["hibrido"].agregado()["recall@10"]
    assert recall_parafraseado < recall_original - 0.3


def test_semantico_deixa_de_perder_quando_o_vies_sai(indice: Indice) -> None:
    """No conjunto original o BM25 vencia; sem o vazamento, ele não vence mais."""
    parafraseado = rodar_experimento(indice, carregar_conjunto(PARAFRASEADO), k=10, limiar=0.25)
    lexical = parafraseado.bracos["lexical"].agregado()["recall@10"]
    semantico = parafraseado.bracos["semantico"].agregado()["recall@10"]
    assert semantico >= lexical


def test_abstencao_ainda_nao_separa_em_pergunta_natural(indice: Indice) -> None:
    """Limitação conhecida, travada em teste de propósito.

    No conjunto parafraseado as distribuições de relevância de perguntas
    válidas e inválidas se sobrepõem, e nenhum limiar separa as duas. Este
    teste falha no dia em que o mecanismo for corrigido — e é exatamente isso
    que se quer: que a correção seja notada, e não que o problema desapareça
    em silêncio.
    """
    parafraseado = rodar_experimento(indice, carregar_conjunto(PARAFRASEADO), k=10, limiar=0.25)
    assert parafraseado.abstencao["margem_separacao"] <= 0


spacy = pytest.importorskip("spacy", reason="extra 'vetores' não instalado")


def _indice_com_vetores() -> Indice:
    from pathlib import Path as _Path

    from parecer.corpus.carregadores import carregar_corpus
    from parecer.indice.vetorial import RecuperadorVetoresEstaticos

    indice = Indice(vetorial=RecuperadorVetoresEstaticos())
    indice.construir(carregar_corpus(_Path(__file__).resolve().parents[1] / "corpus"))
    return indice


@pytest.fixture(scope="module")
def indice_vetorial() -> Indice:
    try:
        return _indice_com_vetores()
    except RuntimeError as erro:
        pytest.skip(str(erro))


def test_braco_vetorial_funciona(indice_vetorial: Indice) -> None:
    from parecer.avaliacao.experimento import BRACOS_VETORIAIS

    conjunto = carregar_conjunto(PARAFRASEADO)
    resultado = rodar_experimento(
        indice_vetorial, conjunto, k=10, limiar=0.25, bracos=list(BRACOS_VETORIAIS)
    )
    assert set(resultado.bracos) == set(BRACOS_VETORIAIS)


def test_vetores_estaticos_nao_resolvem_o_gargalo(indice_vetorial: Indice) -> None:
    """Resultado negativo, travado em teste.

    A hipótese era que o gargalo fosse a representação semântica. Vetores de
    palavra pré-treinados são mais densos que TF-IDF e ainda assim recuperam
    pior — o que mostra que "qualquer representação mais densa ajuda" é falso.
    O que falta é um modelo de sentença, com composição e contexto.
    """
    conjunto = carregar_conjunto(PARAFRASEADO)
    resultado = rodar_experimento(
        indice_vetorial,
        conjunto,
        k=10,
        limiar=0.25,
        bracos=["semantico", "vetores"],
    )
    tfidf = resultado.bracos["semantico"].agregado()["recall@10"]
    vetores = resultado.bracos["vetores"].agregado()["recall@10"]
    assert vetores < tfidf
