# Imagem do assistente de consulta normativa.

FROM python:3.12-slim AS build

ENV PIP_DISABLE_PIP_VERSION_CHECK=1 PIP_NO_CACHE_DIR=1
WORKDIR /app

COPY pyproject.toml README.md ./
COPY src ./src
RUN python -m venv /opt/venv \
 && /opt/venv/bin/pip install --upgrade pip \
 && /opt/venv/bin/pip install ".[pdf]"


FROM python:3.12-slim AS runtime

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PATH="/opt/venv/bin:$PATH" \
    PARECER_CORPUS_DIR=/corpus \
    PARECER_DADOS_DIR=/dados

RUN useradd --create-home --uid 10001 parecer \
 && mkdir -p /corpus /dados \
 && chown -R parecer:parecer /corpus /dados

COPY --from=build /opt/venv /opt/venv

WORKDIR /app
COPY --chown=parecer:parecer src ./src
COPY --chown=parecer:parecer scripts ./scripts
COPY --chown=parecer:parecer corpus/exemplos /exemplos
COPY --chown=parecer:parecer docker/entrypoint.sh /usr/local/bin/entrypoint.sh
RUN chmod +x /usr/local/bin/entrypoint.sh

USER parecer
EXPOSE 8000

# Corpus e indice vivem em volume: trocar as normas nao exige nova imagem.
VOLUME ["/corpus", "/dados"]

HEALTHCHECK --interval=30s --timeout=5s --start-period=40s --retries=3 \
    CMD python -c "import urllib.request,sys; \
sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/saude', timeout=4).status == 200 else 1)"

ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]
CMD ["api"]
