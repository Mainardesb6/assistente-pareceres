#!/usr/bin/env python3
"""Compara os bracos de recuperacao em dois conjuntos de perguntas.

O conjunto original foi escrito lendo as normas, entao reusa o vocabulario
delas - condicao que favorece a busca lexical por construcao. O parafraseado
usa a linguagem de quem tem a duvida e nao leu o texto legal. Rodar os dois e
o que permite dizer alguma coisa sobre os metodos, e nao sobre quem redigiu as
perguntas.

Uso:
    python scripts/comparar_conjuntos.py
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from parecer.avaliacao.conjunto import carregar_conjunto, validar_contra_indice  # noqa: E402
from parecer.avaliacao.experimento import (  # noqa: E402
    BRACOS,
    BRACOS_VETORIAIS,
    rodar_experimento,
)
from parecer.config import carregar_config  # noqa: E402
from parecer.corpus.carregadores import carregar_corpus  # noqa: E402
from parecer.indice.indice import Indice  # noqa: E402

PADROES = {
    "original": Path("corpus/exemplos/conjunto_dourado.json"),
    "parafraseado": Path("corpus/exemplos/conjunto_parafraseado.json"),
}

METRICAS = ("recall@1", "recall@5", "recall@10", "mrr", "ndcg@10")


def main() -> None:
    parser = argparse.ArgumentParser(description="Comparacao entre conjuntos de perguntas")
    parser.add_argument("--k", type=int, default=10)
    parser.add_argument("--json", action="store_true")
    parser.add_argument(
        "--com-vetores",
        action="store_true",
        help='inclui os braços de vetores pré-treinados (exige o extra "vetores")',
    )
    args = parser.parse_args()

    config = carregar_config()
    bracos = list(BRACOS)

    if args.com_vetores:
        from parecer.indice.vetorial import RecuperadorVetoresEstaticos

        # Reindexa em memória: o índice salvo não guarda os vetores.
        indice = Indice(
            k_rrf=config.k_rrf, braco=config.braco, vetorial=RecuperadorVetoresEstaticos()
        )
        indice.construir(carregar_corpus(config.corpus_dir))
        bracos += list(BRACOS_VETORIAIS)
    else:
        indice = Indice.carregar(config.indice, k_rrf=config.k_rrf, braco=config.braco)

    resultados = {}
    for nome, caminho in PADROES.items():
        conjunto = carregar_conjunto(caminho)
        problemas = validar_contra_indice(conjunto, set(indice.dispositivos))
        if problemas:
            raise SystemExit(f"{nome}: dispositivos inexistentes -> {problemas}")
        resultados[nome] = rodar_experimento(
            indice, conjunto, k=args.k, limiar=config.limiar_relevancia, bracos=bracos
        )

    if args.json:
        print(json.dumps(
            {
                nome: {
                    "n_perguntas": r.n_perguntas,
                    "n_negativos": r.n_negativos,
                    "sobreposicao": r.sobreposicao,
                    "bracos": {b: r.bracos[b].agregado() for b in bracos},
                    "abstencao": r.abstencao,
                }
                for nome, r in resultados.items()
            },
            ensure_ascii=False,
            indent=2,
        ))
        return

    print("VIÉS DOS CONJUNTOS")
    print("Fração do vocabulário da pergunta que já está no dispositivo-alvo.\n")
    print(f"{'conjunto':<16}{'perguntas':>11}{'sobreposição média':>21}{'mín':>8}{'máx':>8}")
    print("-" * 64)
    for nome, r in resultados.items():
        s = r.sobreposicao
        print(f"{nome:<16}{r.n_perguntas:>11}{s['sobreposicao_media']:>21.3f}"
              f"{s['sobreposicao_minima']:>8.3f}{s['sobreposicao_maxima']:>8.3f}")

    for metrica in METRICAS:
        print(f"\n{metrica.upper()}")
        print(f"{'braço':<18}{'original':>12}{'parafraseado':>16}{'variação':>12}")
        print("-" * 58)
        for braco in bracos:
            a = resultados["original"].bracos[braco].agregado()[metrica]
            b = resultados["parafraseado"].bracos[braco].agregado()[metrica]
            print(f"{braco:<18}{a:>12.3f}{b:>16.3f}{b - a:>+12.3f}")

    print("\nABSTENÇÃO")
    print(f"{'conjunto':<16}{'falsas':>10}{'corretas':>10}{'margem':>10}")
    print("-" * 46)
    for nome, r in resultados.items():
        a = r.abstencao
        print(f"{nome:<16}{a['falsas_abstencoes']:>10.0f}"
              f"{a['abstencoes_corretas']:>10.0f}{a['margem_separacao']:>10.3f}")

    destino = config.dados_dir / "comparacao_conjuntos.json"
    destino.write_text(
        json.dumps(
            {
                nome: {
                    "sobreposicao": r.sobreposicao,
                    "bracos": {b: r.bracos[b].agregado() for b in bracos},
                    "abstencao": r.abstencao,
                }
                for nome, r in resultados.items()
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"\nResultado salvo em {destino}")


if __name__ == "__main__":
    main()
