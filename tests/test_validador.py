"""Testes do validador de citacoes - a contribuicao central do projeto.

Cada teste corresponde a um modo de falha real de RAG juridico.
"""

from parecer.geracao.validador import Validador, renderizar, reprovadas
from parecer.indice.indice import Indice


def _contexto(indice: Indice):
    passagens = indice.buscar("cabe repactuação quando sai CCT nova?", top_k=5)
    return Validador(indice.dispositivos), passagens


def test_aprova_citacao_de_dispositivo_recuperado(indice: Indice) -> None:
    validador, passagens = _contexto(indice)
    alvo = passagens[0].dispositivo
    texto = f"[[cit:{alvo.id_dispositivo}]]: «{alvo.texto}»"
    assert not reprovadas(validador.validar(texto, passagens))


def test_reprova_identificador_inventado(indice: Indice) -> None:
    """O modelo inventa a norma inteira: o caso mais grave."""
    validador, passagens = _contexto(indice)
    citacoes = validador.validar("[[cit:lei-inexistente-9999:art_1]] diz que sim.", passagens)
    ruins = reprovadas(citacoes)
    assert ruins and "inexistente" in ruins[0].motivo


def test_reprova_dispositivo_real_porem_nao_recuperado(indice: Indice) -> None:
    """Dispositivo existe no corpus, mas nao estava no contexto: veio da memoria."""
    validador, passagens = _contexto(indice)
    recuperados = {p.dispositivo.id_dispositivo for p in passagens}
    externo = next(i for i in indice.dispositivos if i not in recuperados)
    ruins = reprovadas(validador.validar(f"[[cit:{externo}]] resolve a questão.", passagens))
    assert ruins and "nao estava entre os recuperados" in ruins[0].motivo


def test_reprova_trecho_atribuido_que_nao_existe(indice: Indice) -> None:
    validador, passagens = _contexto(indice)
    alvo = passagens[0].dispositivo
    texto = f"[[cit:{alvo.id_dispositivo}]]: «o prazo será de quarenta e oito horas corridas»"
    ruins = reprovadas(validador.validar(texto, passagens))
    assert ruins and "trecho atribuido" in ruins[0].motivo


def test_reprova_citacao_escrita_em_prosa(indice: Indice) -> None:
    """"Segundo o art. 65" sem marcador nao e rastreavel ate a fonte."""
    validador, passagens = _contexto(indice)
    ruins = reprovadas(
        validador.validar("Segundo o art. 65, § 2º, o prazo é de 10 anos.", passagens)
    )
    assert ruins and "texto livre" in ruins[0].motivo


def test_remissao_dentro_do_texto_transcrito_nao_e_reprovada(indice: Indice) -> None:
    """A norma remete a outros artigos o tempo todo; transcrever isso e correto."""
    validador, passagens = _contexto(indice)
    alvo = passagens[0].dispositivo
    texto = f"[[cit:{alvo.id_dispositivo}]]: «observado o disposto no § 3º do art. 11 desta Lei»"
    livres = [c for c in validador.validar(texto, passagens) if "texto livre" in (c.motivo or "")]
    assert livres == []


def test_trecho_curto_nao_gera_falso_positivo(indice: Indice) -> None:
    validador, passagens = _contexto(indice)
    alvo = passagens[0].dispositivo
    assert not reprovadas(validador.validar(f"[[cit:{alvo.id_dispositivo}]]: «sim»", passagens))


def test_renderizacao_troca_marcador_por_citacao_legivel(indice: Indice) -> None:
    _, passagens = _contexto(indice)
    alvo = passagens[0]
    rendido = renderizar(f"Ver [[cit:{alvo.dispositivo.id_dispositivo}]].", passagens)
    assert alvo.citacao in rendido
    assert "[[cit:" not in rendido


def test_renderizacao_marca_o_que_nao_foi_verificado(indice: Indice) -> None:
    _, passagens = _contexto(indice)
    rendido = renderizar("Ver [[cit:norma-fantasma:art_1]].", passagens)
    assert "citação não verificada" in rendido
