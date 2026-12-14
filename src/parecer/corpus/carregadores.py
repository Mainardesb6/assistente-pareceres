"""Carregamento do corpus a partir do disco.

O corpus real e do usuario: ele deposita os arquivos das normas em
``corpus/`` e nada aqui vai buscar nada na internet. O repositorio traz apenas
um corpus de demonstracao, explicitamente ficticio.
"""

from __future__ import annotations

import hashlib
import logging
from dataclasses import dataclass
from pathlib import Path

from parecer.corpus.parser import analisar_norma
from parecer.dominio.modelos import Dispositivo, Norma

log = logging.getLogger(__name__)

EXTENSOES_TEXTO = {".txt", ".md", ".markdown"}
EXTENSOES_PDF = {".pdf"}


@dataclass
class CorpusCarregado:
    normas: list[Norma]
    dispositivos: list[Dispositivo]
    hashes: dict[str, str]
    ignorados: list[tuple[str, str]]

    @property
    def ficticio(self) -> bool:
        """Todo o corpus e de demonstracao.

        A interface usa isto para avisar quem consulta; servir norma inventada
        sem avisar e pior do que nao responder.
        """
        return bool(self.normas) and all(n.ficticia for n in self.normas)

    def resumo(self) -> dict[str, float]:
        if not self.dispositivos:
            return {}
        por_tipo: dict[str, int] = {}
        for d in self.dispositivos:
            por_tipo[d.tipo.value] = por_tipo.get(d.tipo.value, 0) + 1
        return {
            "normas": float(len(self.normas)),
            "dispositivos": float(len(self.dispositivos)),
            "revogados": float(sum(1 for d in self.dispositivos if d.revogado)),
            "media_dispositivos_por_norma": len(self.dispositivos) / len(self.normas),
            **{f"tipo_{k}": float(v) for k, v in sorted(por_tipo.items())},
        }


def _texto_de_pdf(caminho: Path) -> str:
    try:
        from pypdf import PdfReader
    except ImportError as erro:  # pragma: no cover
        raise RuntimeError('pypdf nao instalado: pip install -e ".[pdf]"') from erro
    leitor = PdfReader(str(caminho))
    return "\n".join((pagina.extract_text() or "") for pagina in leitor.pages)


def ler_arquivo(caminho: Path) -> str:
    if caminho.suffix.lower() in EXTENSOES_PDF:
        return _texto_de_pdf(caminho)
    return caminho.read_text(encoding="utf-8", errors="replace")


def carregar_corpus(diretorio: Path) -> CorpusCarregado:
    """Le todas as normas de um diretorio, recursivamente."""
    normas: list[Norma] = []
    dispositivos: list[Dispositivo] = []
    hashes: dict[str, str] = {}
    ignorados: list[tuple[str, str]] = []
    vistos: set[str] = set()

    extensoes = EXTENSOES_TEXTO | EXTENSOES_PDF
    arquivos = sorted(p for p in diretorio.rglob("*") if p.suffix.lower() in extensoes)

    for arquivo in arquivos:
        if arquivo.name.lower() == "readme.md":
            continue
        try:
            texto = ler_arquivo(arquivo)
        except Exception as erro:  # noqa: BLE001 - um arquivo ruim nao derruba a carga
            ignorados.append((str(arquivo), f"falha de leitura: {erro}"))
            continue

        norma, lista = analisar_norma(texto, arquivo=str(arquivo))
        if not lista:
            ignorados.append((str(arquivo), "nenhum dispositivo reconhecido"))
            continue
        if norma.id_norma in vistos:
            ignorados.append((str(arquivo), f"id de norma repetido: {norma.id_norma}"))
            continue

        vistos.add(norma.id_norma)
        normas.append(norma)
        dispositivos.extend(lista)
        # Hash do conteudo: permite reindexar so o que mudou e torna a
        # avaliacao reproduzivel, citando a versao exata do corpus.
        hashes[norma.id_norma] = hashlib.sha256(texto.encode("utf-8")).hexdigest()[:16]

    log.info("corpus: %s normas, %s dispositivos", len(normas), len(dispositivos))
    return CorpusCarregado(
        normas=normas, dispositivos=dispositivos, hashes=hashes, ignorados=ignorados
    )
