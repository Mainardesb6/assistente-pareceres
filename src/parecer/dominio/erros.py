"""Excecoes do dominio."""


class ErroDominio(Exception):
    """Base para erros previsiveis."""


class CorpusVazio(ErroDominio):
    """Nao ha norma indexada para consultar."""


class IndiceAusente(ErroDominio):
    """O indice ainda nao foi construido."""


class CitacaoInvalida(ErroDominio):
    """A resposta citou dispositivo que nao existe no corpus."""
