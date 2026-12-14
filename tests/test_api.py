"""Testes da API e da interface."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from parecer.config import Config
from parecer.servico import ServicoConsulta
from tests.conftest import CORPUS


@pytest.fixture
def cliente(tmp_path, monkeypatch, indice) -> TestClient:
    config = Config(corpus_dir=CORPUS, dados_dir=tmp_path)
    config.preparar_diretorios()

    from parecer.api import main

    monkeypatch.setattr(main, "_servico", ServicoConsulta(config, indice=indice))
    return TestClient(main.app)


def test_saude(cliente: TestClient) -> None:
    corpo = cliente.get("/saude").json()
    assert corpo["status"] == "ok"
    assert corpo["corpus_ficticio"] is True
    assert corpo["resumo"]["dispositivos"] > 0


def test_consulta_devolve_passagens_e_citacoes(cliente: TestClient) -> None:
    corpo = cliente.get("/consulta", params={"pergunta": "qual o limite de acréscimo?"}).json()
    assert corpo["passagens"]
    assert corpo["citacoes"]
    assert all(c["verificada"] for c in corpo["citacoes"])


def test_consulta_se_abstem(cliente: TestClient) -> None:
    corpo = cliente.get(
        "/consulta", params={"pergunta": "qual a alíquota do imposto sobre serviços?"}
    ).json()
    assert corpo["confianca"] == "abstencao"


def test_pergunta_curta_rejeitada(cliente: TestClient) -> None:
    assert cliente.get("/consulta", params={"pergunta": "prazo"}).status_code == 422


def test_dispositivo_individual(cliente: TestClient) -> None:
    resposta = cliente.get("/dispositivo/lei-ficticia-1000-2020:art_13")
    assert resposta.status_code == 200
    assert "25%" in resposta.json()["dispositivo"]["texto"]


def test_dispositivo_inexistente(cliente: TestClient) -> None:
    assert cliente.get("/dispositivo/nao-existe:art_1").status_code == 404


def test_relatorio_tem_ressalva_e_fontes(cliente: TestClient) -> None:
    texto = cliente.get(
        "/consulta/relatorio", params={"pergunta": "qual o limite de acréscimo?"}
    ).text
    assert "## Dispositivos recuperados" in texto
    assert "## Verificação de citações" in texto
    assert "não é parecer jurídico" in texto
    assert "Corpus de demonstração" in texto


def test_relatorio_com_download(cliente: TestClient) -> None:
    resposta = cliente.get(
        "/consulta/relatorio",
        params={"pergunta": "qual o limite de acréscimo?", "download": "true"},
    )
    assert resposta.headers["content-disposition"].startswith("attachment;")


def test_pagina_inicial_e_a_interface(cliente: TestClient) -> None:
    resposta = cliente.get("/")
    assert "Assistente de consulta normativa" in resposta.text
    assert "aviso-demo" in resposta.text


def test_estaticos(cliente: TestClient) -> None:
    for caminho in ("/static/app.css", "/static/app.js"):
        assert cliente.get(caminho).status_code == 200
