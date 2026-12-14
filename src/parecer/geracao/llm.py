"""Adaptador opcional de LLM.

Atende a mesma porta do gerador extrativo, o que permite trocar um pelo outro
sem tocar no restante. Nao e dependencia do projeto: sem chave de API, o
sistema funciona inteiro no modo extrativo.

O prompt impoe tres regras, e nenhuma delas e confiada ao modelo - todas sao
conferidas depois pelo validador:

1. citar exclusivamente por marcador ``[[cit:id]]`` dos dispositivos fornecidos;
2. transcrever trecho apenas entre « », exatamente como esta no dispositivo;
3. declarar que nao sabe quando as passagens nao responderem.

Confiar na instrucao e o erro classico de RAG juridico. A instrucao reduz a
frequencia do problema; o validador e que o elimina.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Sequence
from datetime import date

from parecer.dominio.modelos import Confianca, Passagem, Resposta

log = logging.getLogger(__name__)

INSTRUCOES = """Você responde consultas sobre normas administrativas usando \
exclusivamente os dispositivos fornecidos abaixo.

Regras invioláveis:
1. Só cite dispositivos pelo marcador [[cit:ID]], usando os IDs fornecidos. \
Nunca escreva "art. X" em texto livre e nunca cite norma que não esteja na lista.
2. Transcrição literal apenas entre « », copiada exatamente do dispositivo.
3. Se os dispositivos não responderem à pergunta, diga isso em uma frase e pare. \
Não complete com conhecimento próprio.
4. Responda em português, em até 8 linhas, direto ao ponto.

Dispositivos disponíveis:
{contexto}

Pergunta: {pergunta}"""


class GeradorLLM:
    """Gera a resposta com um modelo de linguagem, sob validação posterior."""

    nome = "llm"

    def __init__(
        self,
        *,
        modelo: str = "claude-sonnet-4-5",
        max_tokens: int = 700,
        chave: str | None = None,
    ) -> None:
        try:
            import anthropic
        except ImportError as erro:  # pragma: no cover
            raise RuntimeError('anthropic nao instalado: pip install -e ".[llm]"') from erro

        chave = chave or os.environ.get("ANTHROPIC_API_KEY")
        if not chave:
            raise RuntimeError("defina ANTHROPIC_API_KEY para usar o gerador llm")

        self._cliente = anthropic.Anthropic(api_key=chave)
        self.modelo = modelo
        self.max_tokens = max_tokens

    @staticmethod
    def montar_contexto(passagens: Sequence[Passagem]) -> str:
        blocos = []
        for passagem in passagens:
            blocos.append(
                f"ID: {passagem.dispositivo.id_dispositivo}\n"
                f"Fonte: {passagem.citacao}\n"
                f"Texto: {passagem.dispositivo.texto}"
            )
        return "\n\n".join(blocos)

    def gerar(
        self,
        pergunta: str,
        passagens: Sequence[Passagem],
        data_referencia: date,
        *,
        cobertura: float = 1.0,
    ) -> Resposta:  # pragma: no cover - exige rede e chave
        if not passagens:
            return Resposta(
                pergunta=pergunta,
                texto="Não há dispositivos recuperados para fundamentar uma resposta.",
                confianca=Confianca.ABSTENCAO,
                data_referencia=data_referencia,
                gerador=self.nome,
            )

        mensagem = self._cliente.messages.create(
            model=self.modelo,
            max_tokens=self.max_tokens,
            messages=[
                {
                    "role": "user",
                    "content": INSTRUCOES.format(
                        contexto=self.montar_contexto(passagens), pergunta=pergunta
                    ),
                }
            ],
        )
        texto = "".join(bloco.text for bloco in mensagem.content if bloco.type == "text")

        return Resposta(
            pergunta=pergunta,
            texto=texto.strip(),
            confianca=Confianca.MEDIA,
            passagens=list(passagens),
            data_referencia=data_referencia,
            gerador=f"{self.nome}:{self.modelo}",
        )
