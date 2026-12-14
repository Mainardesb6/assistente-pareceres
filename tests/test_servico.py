"""Testes do servico: consulta, abstencao e bloqueio de resposta."""

from datetime import date

import pytest

from parecer.dominio.erros import IndiceAusente
from parecer.dominio.modelos import Confianca, Passagem, Resposta
from parecer.servico import ServicoConsulta


def test_consulta_fundamentada(servico: ServicoConsulta) -> None:
    resposta = servico.consultar("cabe repactuação quando sai uma CCT nova?")
    assert resposta.fundamentada
    assert resposta.passagens
    assert all(c.verificada for c in resposta.citacoes)
    assert "art. 11" in resposta.texto


def test_abstencao_em_pergunta_fora_do_corpus(servico: ServicoConsulta) -> None:
    """Sem fundamento no corpus, calar é a resposta certa."""
    resposta = servico.consultar("qual a alíquota do imposto sobre serviços na nota fiscal?")
    assert resposta.confianca is Confianca.ABSTENCAO
    assert not resposta.fundamentada
    assert any("limiar" in a for a in resposta.alertas)


def test_resposta_sinaliza_corpus_ficticio(servico: ServicoConsulta) -> None:
    assert servico.consultar("qual o limite de acréscimo?").corpus_ficticio is True


def test_data_base_antiga_recupera_dispositivo_depois_revogado(
    servico: ServicoConsulta,
) -> None:
    antiga = servico.consultar("repactuação", data_referencia=date(2022, 1, 1), top_k=30)
    atual = servico.consultar("repactuação", data_referencia=date(2026, 1, 1), top_k=30)
    ids_antiga = {p.dispositivo.id_dispositivo for p in antiga.passagens}
    ids_atual = {p.dispositivo.id_dispositivo for p in atual.passagens}
    assert "lei-ficticia-1000-2020:art_11:p_4" in ids_antiga
    assert "lei-ficticia-1000-2020:art_11:p_4" not in ids_atual


def test_resposta_com_citacao_invalida_e_bloqueada(servico: ServicoConsulta) -> None:
    """O bloqueio nao depende do gerador se comportar: e verificado depois."""

    class GeradorMentiroso:
        nome = "mentiroso"

        def gerar(self, pergunta, passagens, data_referencia, **_):
            return Resposta(
                pergunta=pergunta,
                texto="[[cit:lei-inexistente-9999:art_1]] resolve a questão.",
                confianca=Confianca.ALTA,
                passagens=list(passagens),
                data_referencia=data_referencia,
                gerador=self.nome,
            )

    servico._gerador = GeradorMentiroso()
    resposta = servico.consultar("qual o limite de acréscimo no contrato?")
    assert resposta.confianca is Confianca.BAIXA
    assert "bloqueada pelo validador" in resposta.texto
    assert any("reprovada" in a for a in resposta.alertas)


def test_relevancia_e_maior_dentro_do_corpus(servico: ServicoConsulta) -> None:
    dentro = servico.relevancia_da_consulta("qual o limite de acréscimo no contrato?")
    fora = servico.relevancia_da_consulta("alíquota do imposto sobre serviços")
    assert dentro > fora


def test_indexacao_grava_e_recarrega(tmp_path, servico: ServicoConsulta) -> None:
    resumo = servico.indexar()
    assert resumo["dispositivos"] > 0
    assert (servico.config.indice / "dispositivos.json").exists()


def test_indice_ausente_e_erro_de_dominio(tmp_path) -> None:
    from parecer.config import Config

    config = Config(corpus_dir=tmp_path / "vazio", dados_dir=tmp_path)
    config.preparar_diretorios()
    servico = ServicoConsulta(config)
    assert servico.pronto is False
    with pytest.raises(IndiceAusente):
        servico.consultar("qualquer pergunta sobre contratos")


def test_passagem_monta_a_citacao(indice) -> None:
    passagem: Passagem = indice.buscar("limite de acréscimo", top_k=1)[0]
    assert passagem.citacao.startswith("Lei nº")
    assert "art." in passagem.citacao
