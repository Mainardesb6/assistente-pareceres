#!/usr/bin/env python3
"""Consulta pela linha de comando.

Uso:
    python scripts/perguntar.py "cabe repactuacao quando sai CCT nova?"
    python scripts/perguntar.py "prazo de vigencia" --data 2022-01-01 --k 5
"""

from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from parecer.servico import ServicoConsulta  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Consulta ao corpus normativo")
    parser.add_argument("pergunta")
    parser.add_argument("--data", default=None, help="data-base AAAA-MM-DD")
    parser.add_argument("--k", type=int, default=None)
    parser.add_argument("--incluir-revogados", action="store_true")
    args = parser.parse_args()

    servico = ServicoConsulta()
    resposta = servico.consultar(
        args.pergunta,
        data_referencia=date.fromisoformat(args.data) if args.data else None,
        top_k=args.k,
        incluir_revogados=args.incluir_revogados,
    )

    if resposta.corpus_ficticio:
        print("!! CORPUS DE DEMONSTRAÇÃO: as normas indexadas são fictícias.\n")

    print(f"Pergunta ....... {resposta.pergunta}")
    print(f"Confiança ...... {resposta.confianca.value.upper()}")
    print(f"Data-base ...... {resposta.data_referencia.strftime('%d/%m/%Y')}")
    print()
    print(resposta.texto)

    if resposta.alertas:
        print("\nRessalvas:")
        for alerta in resposta.alertas:
            print(f"  ! {alerta}")

    verificadas = [c for c in resposta.citacoes if c.verificada]
    reprovadas = [c for c in resposta.citacoes if not c.verificada]
    print(f"\nCitações verificadas: {len(verificadas)} | reprovadas: {len(reprovadas)}")
    for citacao in reprovadas:
        print(f"  x {citacao.id_dispositivo or citacao.texto_citado}: {citacao.motivo}")

    if resposta.passagens:
        print("\nDispositivos recuperados:")
        for passagem in resposta.passagens:
            print(f"  [{passagem.escore:.2f}] {passagem.citacao}")

    print(
        "\nSubsídio técnico: conferir sempre o texto integral da norma. "
        "Não substitui parecer jurídico."
    )


if __name__ == "__main__":
    main()
