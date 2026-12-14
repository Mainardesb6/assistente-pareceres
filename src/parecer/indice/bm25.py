"""BM25 Okapi, implementado aqui mesmo.

Sao trinta linhas de formula e evitam uma dependencia a mais em um projeto que
precisa rodar offline. BM25 e o braco lexical da busca: encontra o dispositivo
que usa exatamente a palavra da pergunta, incluindo numeros de artigo, prazos e
termos tecnicos que modelos semanticos costumam diluir.
"""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Sequence

from parecer.indice.texto import tokenizar


class BM25:
    """Indice BM25 sobre uma lista de documentos."""

    nome = "bm25"

    def __init__(self, k1: float = 1.5, b: float = 0.75) -> None:
        self.k1 = k1
        self.b = b
        self.ids: list[str] = []
        self._frequencias: list[Counter[str]] = []
        self._tamanhos: list[int] = []
        self._df: Counter[str] = Counter()
        self._idf: dict[str, float] = {}
        self._tamanho_medio: float = 0.0

    def indexar_textos(self, ids: Sequence[str], textos: Sequence[str]) -> None:
        self.ids = list(ids)
        self._frequencias = []
        self._tamanhos = []
        self._df = Counter()

        for texto in textos:
            tokens = tokenizar(texto)
            frequencias = Counter(tokens)
            self._frequencias.append(frequencias)
            self._tamanhos.append(len(tokens))
            self._df.update(frequencias.keys())

        total = len(self._tamanhos) or 1
        self._tamanho_medio = sum(self._tamanhos) / total
        # IDF do BM25+ (sempre positivo): evita que termo muito frequente
        # receba peso negativo e empurre o documento para baixo do nada.
        self._idf = {
            termo: math.log(1 + (total - ocorrencias + 0.5) / (ocorrencias + 0.5))
            for termo, ocorrencias in self._df.items()
        }

    def cobertura(self, pergunta: str) -> float:
        """Fracao dos termos distintivos da pergunta que existem no corpus.

        O cosseno nao basta para decidir abstencao: uma pergunta tributaria
        pontua razoavelmente contra um corpus de contratacoes so por
        compartilhar palavras genericas como "servico" e "fiscal". O sinal
        confiavel e outro - se os termos **distintivos** da pergunta nao
        existem em lugar nenhum do corpus, nenhuma similaridade torna a
        resposta fundamentada.

        A ponderacao por IDF e o que separa distintivo de generico: "aliquota"
        pesa muito mais que "servico" justamente por ser raro.
        """
        tokens = tokenizar(pergunta, expandir=False)
        if not tokens or not self.ids:
            return 0.0

        # Termo ausente recebe o IDF que teria se ocorresse uma unica vez:
        # assim um termo desconhecido pesa como um termo raro, e nao zero.
        total = len(self.ids)
        idf_maximo = math.log(1 + (total - 1 + 0.5) / 1.5)

        peso_presente = 0.0
        peso_total = 0.0
        for termo in set(tokens):
            peso = self._idf.get(termo, idf_maximo)
            peso_total += peso
            if termo in self._df:
                peso_presente += peso

        return peso_presente / peso_total if peso_total else 0.0

    def buscar(self, pergunta: str, k: int) -> list[tuple[str, float]]:
        tokens = tokenizar(pergunta, expandir=True)
        if not tokens or not self.ids:
            return []

        escores: list[float] = []
        for posicao, frequencias in enumerate(self._frequencias):
            tamanho = self._tamanhos[posicao] or 1
            total = 0.0
            for termo in tokens:
                frequencia = frequencias.get(termo, 0)
                if not frequencia:
                    continue
                idf = self._idf.get(termo, 0.0)
                numerador = frequencia * (self.k1 + 1)
                denominador = frequencia + self.k1 * (
                    1 - self.b + self.b * tamanho / (self._tamanho_medio or 1)
                )
                total += idf * numerador / denominador
            escores.append(total)

        ordenados = sorted(enumerate(escores), key=lambda par: par[1], reverse=True)
        return [(self.ids[i], float(e)) for i, e in ordenados[:k] if e > 0]
