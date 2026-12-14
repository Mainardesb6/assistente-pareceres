"""Metricas de recuperacao.

Em consulta normativa, recall@k importa mais que precisao: quem redige o
parecer descarta rapidamente um dispositivo irrelevante que apareceu na lista,
mas nao tem como adivinhar o dispositivo que ficou de fora. O custo dos dois
erros e assimetrico, e as metricas refletem isso.
"""

from __future__ import annotations

import math
from collections.abc import Sequence


def recall_em_k(recuperados: Sequence[str], relevantes: Sequence[str], k: int) -> float:
    if not relevantes:
        return float("nan")
    topo = set(recuperados[:k])
    return len(topo & set(relevantes)) / len(set(relevantes))


def precisao_em_k(recuperados: Sequence[str], relevantes: Sequence[str], k: int) -> float:
    if not recuperados[:k]:
        return 0.0
    topo = recuperados[:k]
    return len([r for r in topo if r in set(relevantes)]) / len(topo)


def acerto_em_k(recuperados: Sequence[str], relevantes: Sequence[str], k: int) -> float:
    """1 quando ao menos um relevante aparece no topo k."""
    return 1.0 if set(recuperados[:k]) & set(relevantes) else 0.0


def rr(recuperados: Sequence[str], relevantes: Sequence[str]) -> float:
    """Reciproco da posicao do primeiro relevante."""
    alvo = set(relevantes)
    for posicao, identificador in enumerate(recuperados, start=1):
        if identificador in alvo:
            return 1.0 / posicao
    return 0.0


def ndcg_em_k(recuperados: Sequence[str], relevantes: Sequence[str], k: int) -> float:
    """nDCG com ganho binario."""
    alvo = set(relevantes)
    if not alvo:
        return float("nan")

    ganho = sum(
        1.0 / math.log2(posicao + 1)
        for posicao, identificador in enumerate(recuperados[:k], start=1)
        if identificador in alvo
    )
    ideal = sum(1.0 / math.log2(posicao + 1) for posicao in range(1, min(len(alvo), k) + 1))
    return ganho / ideal if ideal else 0.0


def resumo_recuperacao(
    recuperados: Sequence[str], relevantes: Sequence[str], ks: Sequence[int] = (1, 3, 5, 10)
) -> dict[str, float]:
    resultado: dict[str, float] = {"mrr": rr(recuperados, relevantes)}
    for k in ks:
        resultado[f"recall@{k}"] = recall_em_k(recuperados, relevantes, k)
        resultado[f"acerto@{k}"] = acerto_em_k(recuperados, relevantes, k)
    resultado["precisao@5"] = precisao_em_k(recuperados, relevantes, 5)
    resultado["ndcg@10"] = ndcg_em_k(recuperados, relevantes, 10)
    return resultado


def media(valores: Sequence[float]) -> float:
    limpos = [v for v in valores if v == v]  # descarta nan
    return sum(limpos) / len(limpos) if limpos else float("nan")
