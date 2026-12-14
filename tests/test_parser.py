"""Testes do parser estrutural - a peca de que tudo depende."""

from datetime import date

import pytest

from parecer.corpus.parser import analisar_norma, ler_cabecalho, romano_para_int
from parecer.dominio.modelos import TipoDispositivo, TipoNorma
from tests.conftest import NORMA_MINIMA


@pytest.fixture
def analisada():
    return analisar_norma(NORMA_MINIMA, "teste.txt")


def test_cabecalho_separa_metadados_do_corpo() -> None:
    metadados, corpo = ler_cabecalho(NORMA_MINIMA)
    assert metadados["tipo"] == "lei"
    assert corpo.lstrip().startswith("Art. 1º")


def test_texto_sem_cabecalho_nao_quebra() -> None:
    metadados, corpo = ler_cabecalho("Art. 1º Texto solto.")
    assert metadados == {}
    assert corpo.startswith("Art.")


def test_norma_le_metadados(analisada) -> None:
    norma, _ = analisada
    assert norma.tipo is TipoNorma.LEI
    assert norma.rotulo == "Lei nº 1/2020"
    assert norma.ficticia is True


@pytest.mark.parametrize(
    ("romano", "valor"), [("I", 1), ("IV", 4), ("IX", 9), ("XIV", 14), ("XL", 40)]
)
def test_numerais_romanos(romano: str, valor: int) -> None:
    assert romano_para_int(romano) == valor


def test_romano_invalido_devolve_none() -> None:
    assert romano_para_int("texto") is None
    assert romano_para_int("") is None


def test_cada_dispositivo_vira_uma_unidade(analisada) -> None:
    _, dispositivos = analisada
    caminhos = [d.caminho for d in dispositivos]
    assert caminhos == [
        "art. 1º",
        "art. 1º, § 1º",
        "art. 1º, § 1º, I",
        "art. 1º, § 1º, II",
        "art. 2º",
    ]


def test_ordem_segue_a_leitura_nao_a_emissao(analisada) -> None:
    """O caput abre antes dos incisos mas fecha depois: a ordem precisa ser a do texto."""
    _, dispositivos = analisada
    assert [d.ordem for d in dispositivos] == sorted(d.ordem for d in dispositivos)
    assert dispositivos[0].caminho == "art. 1º"


def test_identificadores_nao_duplicam_nivel(analisada) -> None:
    _, dispositivos = analisada
    identificadores = [d.id_dispositivo for d in dispositivos]
    assert "lei-teste-1-2020:art_1:p_1" in identificadores
    assert "lei-teste-1-2020:art_1:p_1:inc_i" in identificadores
    assert len(identificadores) == len(set(identificadores))
    assert not any(":p_1:p_1" in i for i in identificadores)


def test_inciso_carrega_o_caput_que_o_rege(analisada) -> None:
    """"I - mediante justificativa escrita" isolado nao significa nada."""
    _, dispositivos = analisada
    inciso = next(d for d in dispositivos if d.caminho.endswith(", I"))
    assert inciso.texto == "mediante justificativa escrita;"
    assert "prorrogado uma única vez" in inciso.texto_com_contexto


def test_rotulo_nao_vaza_para_o_artigo_seguinte(analisada) -> None:
    _, dispositivos = analisada
    assert dispositivos[-1].caminho == "art. 2º"


def test_revogacao_sem_data(analisada) -> None:
    _, dispositivos = analisada
    revogado = next(d for d in dispositivos if d.caminho == "art. 2º")
    assert revogado.revogado is True
    assert revogado.vigente_em(date(2026, 1, 1)) is False


def test_revogacao_com_data_preserva_vigencia_anterior() -> None:
    texto = NORMA_MINIMA.replace(
        "Art. 2º (Revogado)", "Art. 2º (Revogado) [[revogado em 2023-06-30]]"
    )
    _, dispositivos = analisar_norma(texto)
    alvo = next(d for d in dispositivos if d.caminho == "art. 2º")
    assert alvo.revogado is False
    assert alvo.vigente_em(date(2022, 1, 1)) is True
    assert alvo.vigente_em(date(2026, 1, 1)) is False


def test_linha_de_continuacao_entra_no_dispositivo_aberto() -> None:
    texto = "Art. 1º Primeira linha\ne continuação da mesma frase."
    _, dispositivos = analisar_norma(texto)
    assert "continuação da mesma frase" in dispositivos[0].texto


def test_paragrafo_unico() -> None:
    texto = "Art. 5º Caput.\nParágrafo único. Regra única."
    _, dispositivos = analisar_norma(texto)
    assert dispositivos[1].caminho == "art. 5º, parágrafo único"
    assert dispositivos[1].tipo is TipoDispositivo.PARAGRAFO


def test_alinea_dentro_de_inciso() -> None:
    texto = "Art. 7º Requisitos:\nI - condições:\na) primeira;\nb) segunda;"
    _, dispositivos = analisar_norma(texto)
    caminhos = [d.caminho for d in dispositivos]
    assert "art. 7º, I, a)" in caminhos
    assert "art. 7º, I, b)" in caminhos


def test_cabecalho_estrutural_vira_contexto_nao_dispositivo() -> None:
    texto = "CAPÍTULO I\nDAS DISPOSIÇÕES\nArt. 1º Texto do artigo."
    _, dispositivos = analisar_norma(texto)
    assert len(dispositivos) == 1
    assert "CAPÍTULO I" in dispositivos[0].texto_com_contexto
