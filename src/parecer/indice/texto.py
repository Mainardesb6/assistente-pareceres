"""Normalizacao de texto para busca em portugues juridico."""

from __future__ import annotations

import re
import unicodedata

STOPWORDS = {
    "a", "ao", "aos", "as", "da", "das", "de", "do", "dos", "e", "em", "na",
    "nas", "no", "nos", "o", "os", "ou", "para", "por", "pela", "pelo", "que",
    "se", "sem", "sob", "sobre", "um", "uma", "com", "como", "quando", "qual",
    "quais", "ser", "seu", "sua", "seus", "suas", "pode", "posso", "preciso",
    "deve", "the", "of",
}

# Sinonimos que o vocabulario administrativo usa de forma intercambiavel.
# Sem isto, "CCT" nao encontra "convencao coletiva de trabalho".
SINONIMOS: dict[str, tuple[str, ...]] = {
    "cct": ("convencao", "coletiva", "trabalho"),
    "acordao": ("acordao", "decisao"),
    "aditivo": ("aditivo", "alteracao"),
    "arp": ("ata", "registro", "precos"),
    "dedicacao": ("dedicacao", "exclusiva", "mao", "obra"),
    "terceirizado": ("terceirizado", "mao", "obra"),
    "fgts": ("fundo", "garantia"),
    "inss": ("previdenciaria", "contribuicao"),
    "reajuste": ("reajuste", "repactuacao"),
    "prorrogar": ("prorrogacao",),
    "prorrogacao": ("prorrogacao", "vigencia"),
    "glosa": ("retencao", "desconto"),
}

_NAO_ALFANUM = re.compile(r"[^a-z0-9\s]")
_ESPACOS = re.compile(r"\s+")
_SUFIXOS = ("coes", "cao", "oes", "eis", "ns", "es", "s")


def remover_acentos(texto: str) -> str:
    decomposto = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in decomposto if not unicodedata.combining(c))


def limpar(texto: str) -> str:
    base = remover_acentos(texto).lower()
    base = _NAO_ALFANUM.sub(" ", base)
    return _ESPACOS.sub(" ", base).strip()


def radicalizar(token: str) -> str:
    """Radicalizacao leve, sem dependencia externa.

    Espera o token ja normalizado por ``limpar`` - sem acento e em minusculas.

    Dobra plural e genero para que "prorrogacoes" e "prorrogacao" caiam no
    mesmo termo. Nao e um stemmer linguistico; e o suficiente para recuperacao.
    """
    if len(token) <= 3 or token.isdigit():
        return token
    for sufixo in _SUFIXOS:
        if token.endswith(sufixo) and len(token) - len(sufixo) >= 3:
            token = token[: -len(sufixo)]
            break
    if len(token) > 3 and token[-1] in "aoe":
        token = token[:-1]
    return token


def tokenizar(texto: str, *, expandir: bool = False) -> list[str]:
    """Tokens radicalizados, sem stopwords.

    ``expandir`` acrescenta sinonimos; usado na pergunta, nao no documento,
    para nao inflar o indice com termos que o legislador nao escreveu.
    """
    brutos = [t for t in limpar(texto).split() if t not in STOPWORDS and len(t) > 1]

    if expandir:
        ampliados: list[str] = []
        for token in brutos:
            ampliados.append(token)
            ampliados.extend(SINONIMOS.get(token, ()))
        brutos = ampliados

    return [radicalizar(t) for t in brutos]
