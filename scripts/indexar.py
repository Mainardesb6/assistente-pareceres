#!/usr/bin/env python3
"""Indexa o corpus: corpus/ -> dados/indice/.

Uso:
    python scripts/indexar.py
    python scripts/indexar.py --corpus /caminho/para/normas --json
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from parecer.config import carregar_config  # noqa: E402
from parecer.corpus.carregadores import carregar_corpus  # noqa: E402
from parecer.indice.indice import Indice  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Indexacao do corpus normativo")
    parser.add_argument("--corpus", default=None)
    parser.add_argument("--braco", default=None, choices=["lexical", "semantico", "hibrido"])
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--verboso", action="store_true")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO if args.verboso else logging.WARNING)

    config = carregar_config()
    diretorio = Path(args.corpus) if args.corpus else config.corpus_dir
    corpus = carregar_corpus(diretorio)

    if not corpus.dispositivos:
        raise SystemExit(
            f"nenhum dispositivo reconhecido em {diretorio}. "
            "Confira o formato descrito em corpus/README.md."
        )

    indice = Indice(k_rrf=config.k_rrf, braco=args.braco or config.braco)
    indice.construir(corpus)
    indice.salvar(config.indice)

    if args.json:
        print(json.dumps({**corpus.resumo(), **indice.resumo()}, ensure_ascii=False, indent=2))
        return

    print("INDEXACAO CONCLUIDA")
    print("-" * 52)
    for chave, valor in corpus.resumo().items():
        print(f"  {chave:.<34} {valor:>10.0f}")
    print(f"  {'braço de recuperação':.<34} {indice.braco:>10}")
    print(f"  {'corpus fictício':.<34} {str(corpus.ficticio):>10}")
    if corpus.ignorados:
        print("\nArquivos ignorados:")
        for arquivo, motivo in corpus.ignorados:
            print(f"  {arquivo}: {motivo}")
    print(f"\nÍndice salvo em {config.indice}")


if __name__ == "__main__":
    main()
