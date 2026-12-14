"""Braco semantico da busca.

Duas implementacoes atendem a mesma porta ``Recuperador``:

* ``RecuperadorTfIdf`` - TF-IDF de palavras radicalizadas, com similaridade de
  cosseno. Roda offline, sem modelo baixado, e e o padrao.
* ``RecuperadorEmbeddings`` - modelo denso multilingue, opcional. Captura
  parafrase ("posso esticar o contrato" x "prorrogacao da vigencia"), que o
  TF-IDF nao captura.

Ter os dois com a mesma interface e o que permite medir, no capitulo de
avaliacao, quanto a semantica densa acrescenta sobre o lexico.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer

from parecer.indice.texto import tokenizar


def _preparar(texto: str, *, expandir: bool = False) -> str:
    return " ".join(tokenizar(texto, expandir=expandir))


class RecuperadorTfIdf:
    """TF-IDF sobre tokens radicalizados."""

    nome = "tfidf"

    def __init__(self, *, ngramas: tuple[int, int] = (1, 2)) -> None:
        self._modelo = TfidfVectorizer(
            analyzer="word", ngram_range=ngramas, sublinear_tf=True, norm="l2"
        )
        self.ids: list[str] = []
        self._matriz: np.ndarray | None = None

    def indexar_textos(self, ids: Sequence[str], textos: Sequence[str]) -> None:
        self.ids = list(ids)
        preparados = [_preparar(t) for t in textos]
        matriz = self._modelo.fit_transform(preparados)
        self._matriz = np.asarray(matriz.todense(), dtype=np.float32)

    def buscar(self, pergunta: str, k: int) -> list[tuple[str, float]]:
        if self._matriz is None or not self.ids:
            return []
        alvo = np.asarray(
            self._modelo.transform([_preparar(pergunta, expandir=True)]).todense(),
            dtype=np.float32,
        )
        norma = np.linalg.norm(alvo)
        if norma == 0:
            return []

        escores = (self._matriz @ alvo.T).ravel() / norma
        ordenados = np.argsort(-escores)[:k]
        return [(self.ids[i], float(escores[i])) for i in ordenados if escores[i] > 0]


class RecuperadorEmbeddings:  # pragma: no cover - exige modelo baixado
    """Embeddings densos via sentence-transformers (extra ``embeddings``)."""

    nome = "embeddings"

    def __init__(self, modelo: str = "paraphrase-multilingual-MiniLM-L12-v2") -> None:
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError as erro:
            raise RuntimeError(
                'sentence-transformers nao instalado: pip install -e ".[embeddings]"'
            ) from erro
        self._modelo = SentenceTransformer(modelo)
        self.ids: list[str] = []
        self._matriz: np.ndarray | None = None

    def indexar_textos(self, ids: Sequence[str], textos: Sequence[str]) -> None:
        self.ids = list(ids)
        self._matriz = np.asarray(
            self._modelo.encode(list(textos), normalize_embeddings=True), dtype=np.float32
        )

    def buscar(self, pergunta: str, k: int) -> list[tuple[str, float]]:
        if self._matriz is None:
            return []
        alvo = np.asarray(
            self._modelo.encode([pergunta], normalize_embeddings=True), dtype=np.float32
        )
        escores = (self._matriz @ alvo.T).ravel()
        ordenados = np.argsort(-escores)[:k]
        return [(self.ids[i], float(escores[i])) for i in ordenados]


class RecuperadorVetoresEstaticos:
    """Vetores de palavra pre-treinados (spaCy), agregados por media ponderada.

    Fica entre o TF-IDF e um modelo de sentenca: as palavras trazem semantica
    de fora do corpus - "fatura" e "nota" tem vetores proximos mesmo sem nunca
    aparecerem juntas aqui -, mas a agregacao por media perde ordem, negacao e
    composicao.

    A ponderacao por IDF existe porque a media simples e dominada por palavras
    comuns: sem ela, duas frases quaisquer do mesmo dominio ficam parecidas
    entre si, e o ranking vira ruido.

    Instalar com:
        pip install spacy
        pip install https://github.com/explosion/spacy-models/releases/download/\\
pt_core_news_md-3.8.0/pt_core_news_md-3.8.0-py3-none-any.whl
    """

    nome = "vetores_estaticos"

    def __init__(self, modelo: str = "pt_core_news_md") -> None:
        try:
            import spacy
        except ImportError as erro:  # pragma: no cover
            raise RuntimeError('spacy nao instalado: pip install -e ".[vetores]"') from erro

        try:
            self._nlp = spacy.load(modelo)
        except OSError as erro:  # pragma: no cover
            raise RuntimeError(
                f"modelo {modelo} nao encontrado; veja as instrucoes no docstring"
            ) from erro

        self.ids: list[str] = []
        self._matriz: np.ndarray | None = None
        self._idf: dict[str, float] = {}
        self._idf_padrao: float = 1.0

    # ------------------------------------------------------------------ apoio
    def _tokens(self, texto: str) -> list[str]:
        from parecer.indice.texto import STOPWORDS, limpar

        return [t for t in limpar(texto).split() if t not in STOPWORDS and len(t) > 2]

    def _ajustar_idf(self, textos: Sequence[str]) -> None:
        from collections import Counter

        documentos = Counter()
        for texto in textos:
            documentos.update(set(self._tokens(texto)))

        total = len(textos) or 1
        self._idf = {
            termo: math.log(1 + (total - n + 0.5) / (n + 0.5))
            for termo, n in documentos.items()
        }
        self._idf_padrao = math.log(1 + (total - 1 + 0.5) / 1.5)

    def _vetor(self, texto: str) -> np.ndarray | None:
        vetores: list[np.ndarray] = []
        pesos: list[float] = []
        for token in self._tokens(texto):
            lexema = self._nlp.vocab[token]
            if lexema.has_vector:
                vetores.append(lexema.vector)
                pesos.append(self._idf.get(token, self._idf_padrao))

        if not vetores:
            return None

        media = np.average(np.array(vetores), axis=0, weights=np.array(pesos))
        norma = np.linalg.norm(media)
        return (media / norma).astype(np.float32) if norma else None

    # ------------------------------------------------------------------ porta
    def indexar_textos(self, ids: Sequence[str], textos: Sequence[str]) -> None:
        self.ids = list(ids)
        self._ajustar_idf(textos)

        linhas = []
        for texto in textos:
            vetor = self._vetor(texto)
            linhas.append(vetor if vetor is not None else np.zeros(300, dtype=np.float32))
        self._matriz = np.array(linhas, dtype=np.float32)

    def buscar(self, pergunta: str, k: int) -> list[tuple[str, float]]:
        if self._matriz is None or not self.ids:
            return []
        alvo = self._vetor(pergunta)
        if alvo is None:
            return []

        escores = self._matriz @ alvo
        ordenados = np.argsort(-escores)[:k]
        return [(self.ids[i], float(escores[i])) for i in ordenados if escores[i] > 0]
