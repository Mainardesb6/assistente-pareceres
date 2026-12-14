"""Fusao dos rankings lexical e semantico.

Reciprocal Rank Fusion (RRF): cada recuperador vota com o inverso da posicao
em que colocou o documento, e as votacoes se somam. A escolha e deliberada -
somar escores crus nao funciona, porque BM25 e cosseno vivem em escalas
diferentes e nao comparaveis. O RRF usa so a ordem, que e o que ambos produzem
de forma confiavel.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import dataclass

log = logging.getLogger(__name__)


@dataclass
class ResultadoFusao:
    id_documento: str
    escore: float
    escore_lexical: float
    escore_semantico: float
    posicao_lexical: int | None
    posicao_semantica: int | None


def fundir_rrf(
    lexical: Sequence[tuple[str, float]],
    semantico: Sequence[tuple[str, float]],
    *,
    k_rrf: int = 60,
    peso_lexical: float = 1.0,
    peso_semantico: float = 1.0,
) -> list[ResultadoFusao]:
    """Funde dois rankings pela soma dos inversos das posicoes."""
    posicoes_lexicais = {ident: i for i, (ident, _) in enumerate(lexical, start=1)}
    posicoes_semanticas = {ident: i for i, (ident, _) in enumerate(semantico, start=1)}
    escores_lexicais = dict(lexical)
    escores_semanticos = dict(semantico)

    resultados: list[ResultadoFusao] = []
    for ident in set(posicoes_lexicais) | set(posicoes_semanticas):
        pos_lex = posicoes_lexicais.get(ident)
        pos_sem = posicoes_semanticas.get(ident)
        total = 0.0
        if pos_lex is not None:
            total += peso_lexical / (k_rrf + pos_lex)
        if pos_sem is not None:
            total += peso_semantico / (k_rrf + pos_sem)

        resultados.append(
            ResultadoFusao(
                id_documento=ident,
                escore=total,
                escore_lexical=escores_lexicais.get(ident, 0.0),
                escore_semantico=escores_semanticos.get(ident, 0.0),
                posicao_lexical=pos_lex,
                posicao_semantica=pos_sem,
            )
        )

    # Desempate pelo identificador: sem isso a ordem de um empate depende da
    # iteracao de um set, e a mesma consulta devolve ordens diferentes entre
    # execucoes - o que inviabilizaria qualquer avaliacao reproduzivel.
    resultados.sort(key=lambda r: (-r.escore, r.id_documento))
    return resultados


def normalizar_escores(resultados: Sequence[ResultadoFusao]) -> list[ResultadoFusao]:
    """Leva o escore de fusao para 0..1, para o limiar de abstencao ter sentido.

    O escore cru do RRF depende de ``k_rrf`` e nao tem interpretacao absoluta.
    Normalizar pelo maximo da propria consulta permite dizer "o segundo
    resultado vale 40% do primeiro", que e o que o limiar precisa comparar.
    """
    if not resultados:
        return []
    teto = max(r.escore for r in resultados) or 1.0
    return [
        ResultadoFusao(
            id_documento=r.id_documento,
            escore=r.escore / teto,
            escore_lexical=r.escore_lexical,
            escore_semantico=r.escore_semantico,
            posicao_lexical=r.posicao_lexical,
            posicao_semantica=r.posicao_semantica,
        )
        for r in resultados
    ]
