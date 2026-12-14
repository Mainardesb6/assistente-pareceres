#!/bin/sh
# Ponto de entrada do container.
#
#   api      (padrao) indexa se necessario e sobe a API
#   indexar  reindexa o corpus e encerra
#   avaliar  roda o experimento e encerra
#
# PARECER_SEED_EXEMPLOS=1 copia o corpus ficticio para /corpus quando ele esta
# vazio, para a primeira subida responder alguma coisa. Nesse modo a interface
# exibe o aviso de corpus de demonstracao.

set -eu

CORPUS="${PARECER_CORPUS_DIR:-/corpus}"
DADOS="${PARECER_DADOS_DIR:-/dados}"
PORTA="${PORT:-8000}"
TRABALHADORES="${PARECER_WORKERS:-2}"

semear() {
    if [ "${PARECER_SEED_EXEMPLOS:-0}" = "1" ] && [ -z "$(ls -A "$CORPUS" 2>/dev/null)" ]; then
        echo "[entrypoint] corpus vazio e PARECER_SEED_EXEMPLOS=1: copiando exemplos ficticios"
        cp /exemplos/*.txt "$CORPUS"/ 2>/dev/null || true
    fi
}

case "${1:-api}" in
    api)
        semear
        if [ ! -f "$DADOS/indice/dispositivos.json" ] && [ -n "$(ls -A "$CORPUS" 2>/dev/null)" ]; then
            echo "[entrypoint] indexando o corpus"
            python scripts/indexar.py || echo "[entrypoint] indexacao falhou; a API subira sem indice" >&2
        fi
        exec uvicorn parecer.api.main:app --host 0.0.0.0 --port "$PORTA" \
            --workers "$TRABALHADORES" --proxy-headers --forwarded-allow-ips '*'
        ;;
    indexar) shift; exec python scripts/indexar.py "$@" ;;
    avaliar) shift; exec python scripts/avaliar.py "$@" ;;
    *) exec "$@" ;;
esac
