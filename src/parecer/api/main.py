"""API HTTP do assistente de consulta normativa.

A API nao decide nada: traduz HTTP para o servico de aplicacao e de volta.
Toda regra vive em ``parecer.servico`` e ``parecer.geracao``.

Executar:
    uvicorn parecer.api.main:app --reload --port 8000
"""

from __future__ import annotations

import unicodedata
from datetime import date
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles

from parecer.dominio.erros import IndiceAusente
from parecer.dominio.modelos import Resposta
from parecer.servico import ServicoConsulta

app = FastAPI(
    title="Assistente de consulta normativa",
    description=(
        "Localiza dispositivos aplicáveis a uma consulta e responde com citação "
        "verificada contra o corpus indexado. Subsídio técnico: não substitui "
        "parecer jurídico nem decisão da autoridade competente."
    ),
    version="0.1.0",
)

ESTATICOS = Path(__file__).parent / "static"
_servico = ServicoConsulta()


@app.get("/", include_in_schema=False)
def pagina_inicial() -> FileResponse:
    return FileResponse(ESTATICOS / "index.html")


@app.get("/saude", tags=["infra"])
def saude() -> dict:
    """Disponibilidade, tamanho do corpus e se ele é fictício."""
    try:
        pronto = _servico.pronto
        resumo = _servico.indice.resumo() if pronto else {}
    except IndiceAusente:
        return {"status": "sem_indice", "corpus_ficticio": False, "resumo": {}}
    return {
        "status": "ok" if pronto else "corpus_vazio",
        "corpus_ficticio": bool(resumo.get("corpus_ficticio", False)),
        "resumo": resumo,
    }


@app.get("/consulta", response_model=Resposta, tags=["consulta"])
def consulta(
    pergunta: str = Query(..., min_length=8, description="A dúvida, em linguagem natural"),
    data_referencia: date | None = Query(
        None, description="Data-base da vigência; padrão é hoje"
    ),
    k: int = Query(8, ge=1, le=30, description="Quantos dispositivos recuperar"),
    incluir_revogados: bool = Query(
        False, description="Inclui dispositivos revogados, para análise de fato pretérito"
    ),
) -> Resposta:
    try:
        return _servico.consultar(
            pergunta,
            data_referencia=data_referencia,
            top_k=k,
            incluir_revogados=incluir_revogados,
        )
    except IndiceAusente as erro:
        raise HTTPException(status_code=503, detail=str(erro)) from erro


@app.get("/dispositivo/{id_dispositivo:path}", tags=["consulta"])
def dispositivo(id_dispositivo: str) -> dict:
    """Texto integral de um dispositivo, para conferência da citação."""
    try:
        indice = _servico.indice
    except IndiceAusente as erro:
        raise HTTPException(status_code=503, detail=str(erro)) from erro

    alvo = indice.dispositivos.get(id_dispositivo)
    if alvo is None:
        raise HTTPException(status_code=404, detail="dispositivo não encontrado")

    norma = indice.normas.get(alvo.id_norma)
    return {
        "dispositivo": alvo.model_dump(mode="json"),
        "norma": norma.model_dump(mode="json") if norma else None,
        "citacao": f"{norma.rotulo}, {alvo.caminho}" if norma else alvo.caminho,
    }


@app.get("/consulta/relatorio", response_class=PlainTextResponse, tags=["consulta"])
def relatorio(
    pergunta: str = Query(..., min_length=8),
    data_referencia: date | None = Query(None),
    download: bool = Query(False),
) -> PlainTextResponse:
    """Relatório em Markdown, para juntar à instrução do processo."""
    try:
        resposta = _servico.consultar(pergunta, data_referencia=data_referencia)
    except IndiceAusente as erro:
        raise HTTPException(status_code=503, detail=str(erro)) from erro

    texto = montar_relatorio(resposta)
    cabecalhos = {}
    if download:
        cabecalhos["Content-Disposition"] = (
            f'attachment; filename="consulta-{_nome_de_arquivo(pergunta)}.md"'
        )
    return PlainTextResponse(
        texto, media_type="text/markdown; charset=utf-8", headers=cabecalhos
    )


def _nome_de_arquivo(texto: str, limite: int = 60) -> str:
    """Nome seguro para o cabecalho HTTP.

    Cabecalho HTTP e latin-1: "acréscimo" no filename derruba a resposta com
    UnicodeDecodeError. Normalizamos para ASCII antes de montar o cabecalho.
    """
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    limpo = "".join(c if c.isalnum() or c in " -_" else "" for c in sem_acento)
    return "-".join(limpo.split())[:limite] or "normativa"


def montar_relatorio(resposta: Resposta) -> str:
    linhas = [
        "# Consulta normativa",
        "",
        f"**Pergunta:** {resposta.pergunta}",
        f"**Data-base da vigência:** {resposta.data_referencia.strftime('%d/%m/%Y')}",
        f"**Confiança:** {resposta.confianca.value.upper()}",
        "",
    ]

    if resposta.corpus_ficticio:
        linhas += [
            "> **Corpus de demonstração.** As normas indexadas são fictícias e não",
            "> têm valor jurídico. Este relatório não serve para instruir processo.",
            "",
        ]

    linhas += ["## Resposta", "", resposta.texto, ""]

    if resposta.alertas:
        linhas += ["## Ressalvas", ""] + [f"- {a}" for a in resposta.alertas] + [""]

    if resposta.passagens:
        linhas += ["## Dispositivos recuperados", ""]
        for passagem in resposta.passagens:
            linhas += [
                f"### {passagem.citacao}",
                "",
                f"> {passagem.dispositivo.texto}",
                "",
                f"`{passagem.dispositivo.id_dispositivo}` · relevância {passagem.escore:.2f}",
                "",
            ]

    verificadas = sum(1 for c in resposta.citacoes if c.verificada)
    reprovadas = [c for c in resposta.citacoes if not c.verificada]
    linhas += [
        "## Verificação de citações",
        "",
        f"Citações verificadas contra o corpus: **{verificadas}**. "
        f"Reprovadas: **{len(reprovadas)}**.",
        "",
    ]
    for citacao in reprovadas:
        linhas.append(f"- {citacao.id_dispositivo or citacao.texto_citado}: {citacao.motivo}")

    linhas += [
        "",
        "---",
        "",
        "Resultado produzido automaticamente por busca no corpus normativo "
        "indexado. **Constitui subsídio técnico: não é parecer jurídico, não "
        "vincula a Administração e não dispensa a leitura integral das normas "
        "citadas nem a manifestação da assessoria competente.**",
    ]
    return "\n".join(linhas)


app.mount("/static", StaticFiles(directory=ESTATICOS), name="static")
