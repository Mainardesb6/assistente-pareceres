#!/usr/bin/env python3
"""Roda o experimento comparativo e grava o relatorio.

Uso:
    python scripts/avaliar.py
    python scripts/avaliar.py --conjunto outro.json --k 10 --json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from parecer.avaliacao.conjunto import carregar_conjunto, validar_contra_indice  # noqa: E402
from parecer.avaliacao.experimento import BRACOS, rodar_experimento  # noqa: E402
from parecer.config import carregar_config  # noqa: E402
from parecer.indice.indice import Indice  # noqa: E402

PADRAO_CONJUNTO = Path("corpus/exemplos/conjunto_dourado.json")


def main() -> None:
    parser = argparse.ArgumentParser(description="Avaliacao da recuperacao e da abstencao")
    parser.add_argument("--conjunto", default=str(PADRAO_CONJUNTO))
    parser.add_argument("--k", type=int, default=10)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    config = carregar_config()
    indice = Indice.carregar(config.indice, k_rrf=config.k_rrf, braco=config.braco)
    conjunto = carregar_conjunto(Path(args.conjunto))

    problemas = validar_contra_indice(conjunto, set(indice.dispositivos))
    if problemas:
        raise SystemExit(
            "o conjunto dourado cita dispositivos inexistentes no índice:\n  "
            + "\n  ".join(problemas)
        )

    resultado = rodar_experimento(
        indice, conjunto, k=args.k, limiar=config.limiar_relevancia
    )

    saida = {
        "n_perguntas": resultado.n_perguntas,
        "n_negativos": resultado.n_negativos,
        "bracos": {nome: resultado.bracos[nome].agregado() for nome in BRACOS},
        "abstencao": resultado.abstencao,
        "validador_citacoes": resultado.citacoes,
    }

    destino = config.dados_dir / "avaliacao.json"
    destino.write_text(json.dumps(saida, ensure_ascii=False, indent=2), encoding="utf-8")

    if args.json:
        print(json.dumps(saida, ensure_ascii=False, indent=2))
        return

    print(f"Conjunto dourado: {resultado.n_perguntas} perguntas respondíveis, "
          f"{resultado.n_negativos} que exigem abstenção\n")
    print(resultado.tabela())
    print("\nABSTENÇÃO")
    for chave, valor in resultado.abstencao.items():
        print(f"  {chave:.<38} {valor:>8.3f}")
    print("\nVALIDADOR DE CITAÇÕES")
    for chave, valor in resultado.citacoes.items():
        print(f"  {chave:.<38} {valor:>8.3f}")
    print(f"\nRelatório salvo em {destino}")


if __name__ == "__main__":
    main()
