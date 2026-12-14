"""Testes da recuperacao: BM25, TF-IDF, fusao e filtro de vigencia."""

from datetime import date

import pytest

from parecer.indice.bm25 import BM25
from parecer.indice.hibrido import fundir_rrf, normalizar_escores
from parecer.indice.indice import Indice
from parecer.indice.texto import radicalizar, tokenizar

DOCS = {
    "a": "A vigência dos contratos de serviço continuado será de até 12 meses.",
    "b": "O contratado poderá requerer repactuação quando houver nova convenção coletiva.",
    "c": "A Administração poderá promover acréscimos até o limite de 25% do valor.",
}


@pytest.fixture
def bm25() -> BM25:
    modelo = BM25()
    modelo.indexar_textos(list(DOCS), list(DOCS.values()))
    return modelo


def test_tokenizacao_remove_stopwords_e_radicaliza() -> None:
    tokens = tokenizar("a prorrogação dos contratos")
    assert "prorrog" in tokens
    assert "dos" not in tokens


def test_sinonimos_so_expandem_na_pergunta() -> None:
    assert "conven" in tokenizar("CCT nova", expandir=True)
    assert "conven" not in tokenizar("CCT nova", expandir=False)


@pytest.mark.parametrize(
    ("palavra", "radical"), [("prorrogacoes", "prorrog"), ("prorrogacao", "prorrog")]
)
def test_radicalizacao(palavra: str, radical: str) -> None:
    """Recebe token ja limpo: a remocao de acento acontece antes, em limpar()."""
    assert radicalizar(palavra) == radical


def test_singular_e_plural_acentuados_caem_no_mesmo_radical() -> None:
    assert tokenizar("prorrogações") == tokenizar("prorrogação")


def test_bm25_encontra_pelo_termo_exato(bm25: BM25) -> None:
    assert bm25.buscar("limite de acréscimo", 3)[0][0] == "c"


def test_bm25_usa_sinonimo_da_pergunta(bm25: BM25) -> None:
    """"CCT" precisa alcançar "convenção coletiva": é como as pessoas escrevem."""
    assert bm25.buscar("cabe repactuação com CCT nova?", 3)[0][0] == "b"


def test_bm25_sem_resultado_para_termo_ausente(bm25: BM25) -> None:
    assert bm25.buscar("zxqw", 3) == []


def test_cobertura_separa_pergunta_de_dominio_alheio(bm25: BM25) -> None:
    dentro = bm25.cobertura("qual o limite de acréscimo?")
    fora = bm25.cobertura("alíquota do imposto predial urbano")
    assert dentro > fora


def test_fusao_premia_quem_vai_bem_nos_dois_rankings() -> None:
    """"b" é 2º e 1º; "a" é 1º e 3º; "d" só aparece em um ranking."""
    lexical = [("a", 9.0), ("b", 4.0), ("c", 1.0)]
    semantico = [("b", 0.8), ("d", 0.6), ("a", 0.3)]
    resultado = fundir_rrf(lexical, semantico, k_rrf=10)
    assert resultado[0].id_documento == "b"
    assert resultado[1].id_documento == "a"


def test_ordem_do_empate_e_estavel() -> None:
    """Empate resolvido por sorteio tornaria a avaliação irreproduzível."""
    lexical = [("a", 1.0), ("b", 1.0)]
    semantico = [("b", 1.0), ("a", 1.0)]
    ordens = {
        tuple(r.id_documento for r in fundir_rrf(lexical, semantico, k_rrf=10))
        for _ in range(5)
    }
    assert len(ordens) == 1


def test_normalizacao_leva_o_topo_a_um() -> None:
    resultado = normalizar_escores(fundir_rrf([("a", 1.0)], [("a", 1.0)], k_rrf=10))
    assert resultado[0].escore == pytest.approx(1.0)


def test_fusao_vazia_nao_quebra() -> None:
    assert normalizar_escores(fundir_rrf([], [], k_rrf=10)) == []


def test_indice_recupera_dispositivo_certo(indice: Indice) -> None:
    passagens = indice.buscar("qual o limite de acréscimo no contrato?", top_k=3)
    ids = [p.dispositivo.id_dispositivo for p in passagens]
    assert any("art_13" in i for i in ids)


def test_filtro_de_vigencia_exclui_revogado(indice: Indice) -> None:
    """Dispositivo revogado recuperado como vigente é erro grave em parecer."""
    passagens = indice.buscar("artigo revogado", top_k=40, data_referencia=date(2026, 1, 1))
    assert all(not p.dispositivo.revogado for p in passagens)


def test_incluir_revogados_permite_analise_de_fato_preterito(indice: Indice) -> None:
    com = indice.buscar("repactuação", top_k=40, incluir_revogados=True)
    sem = indice.buscar("repactuação", top_k=40, incluir_revogados=False)
    assert len(com) >= len(sem)


def test_bracos_isolados_funcionam(indice: Indice) -> None:
    for braco in ("lexical", "semantico", "hibrido"):
        indice.braco = braco
        assert indice.buscar("prazo de vigência", top_k=3)
    indice.braco = "hibrido"


def test_persistencia_preserva_corpus(tmp_path, indice: Indice) -> None:
    indice.salvar(tmp_path)
    recarregado = Indice.carregar(tmp_path)
    assert len(recarregado.dispositivos) == len(indice.dispositivos)
    assert recarregado.corpus_ficticio is True
    assert recarregado.buscar("limite de acréscimo", top_k=1)
