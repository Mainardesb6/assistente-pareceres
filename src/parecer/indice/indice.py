"""Indice de consulta: corpus carregado, recuperadores e busca com vigencia."""

from __future__ import annotations

import json
import logging
from collections.abc import Sequence
from datetime import date
from pathlib import Path

from parecer.corpus.carregadores import CorpusCarregado, carregar_corpus
from parecer.dominio.erros import CorpusVazio, IndiceAusente
from parecer.dominio.modelos import Dispositivo, Norma, Passagem
from parecer.indice.bm25 import BM25
from parecer.indice.hibrido import fundir_rrf, normalizar_escores
from parecer.indice.vetorial import RecuperadorTfIdf

log = logging.getLogger(__name__)

ARQUIVO_NORMAS = "normas.json"
ARQUIVO_DISPOSITIVOS = "dispositivos.json"
ARQUIVO_META = "meta.json"


class Indice:
    """Mantem o corpus indexado e responde consultas.

    Os vetores nao sao persistidos: para um corpus normativo - dezenas de
    milhares de dispositivos no maximo - reconstrui-los na carga custa menos de
    um segundo e evita guardar artefato binario versionado, que envelhece mal.
    """

    def __init__(
        self,
        *,
        lexical: BM25 | None = None,
        semantico: RecuperadorTfIdf | None = None,
        k_rrf: int = 60,
        braco: str = "hibrido",
        vetorial: object | None = None,
    ) -> None:
        self.lexical = lexical or BM25()
        self.semantico = semantico or RecuperadorTfIdf()
        # Terceiro recuperador, opcional: vetores de palavra pre-treinados.
        # Fica fora do caminho padrao porque exige modelo baixado.
        self.vetorial = vetorial
        self.k_rrf = k_rrf
        self.braco = braco
        self.normas: dict[str, Norma] = {}
        self.dispositivos: dict[str, Dispositivo] = {}
        self.corpus_ficticio = False
        self.hashes: dict[str, str] = {}

    # --------------------------------------------------------------- montagem
    def construir(self, corpus: CorpusCarregado) -> None:
        if not corpus.dispositivos:
            raise CorpusVazio("nenhum dispositivo reconhecido no corpus")

        self.normas = {n.id_norma: n for n in corpus.normas}
        self.dispositivos = {d.id_dispositivo: d for d in corpus.dispositivos}
        self.corpus_ficticio = corpus.ficticio
        self.hashes = corpus.hashes

        ids = list(self.dispositivos)
        # O texto indexado carrega o caput do pai: o inciso isolado nao e
        # recuperavel por conta propria, mas a citacao aponta so o inciso.
        textos = [self.dispositivos[i].texto_com_contexto for i in ids]
        self.lexical.indexar_textos(ids, textos)
        self.semantico.indexar_textos(ids, textos)
        if self.vetorial is not None:
            self.vetorial.indexar_textos(ids, textos)  # type: ignore[attr-defined]
        log.info("indice construido: %s dispositivos", len(ids))

    @classmethod
    def a_partir_do_corpus(cls, diretorio: Path, **kwargs: object) -> Indice:
        indice = cls(**kwargs)  # type: ignore[arg-type]
        indice.construir(carregar_corpus(diretorio))
        return indice

    # ------------------------------------------------------------ persistencia
    def salvar(self, diretorio: Path) -> None:
        diretorio.mkdir(parents=True, exist_ok=True)
        (diretorio / ARQUIVO_NORMAS).write_text(
            json.dumps([n.model_dump(mode="json") for n in self.normas.values()],
                       ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        (diretorio / ARQUIVO_DISPOSITIVOS).write_text(
            json.dumps([d.model_dump(mode="json") for d in self.dispositivos.values()],
                       ensure_ascii=False),
            encoding="utf-8",
        )
        (diretorio / ARQUIVO_META).write_text(
            json.dumps(
                {
                    "corpus_ficticio": self.corpus_ficticio,
                    "hashes": self.hashes,
                    "normas": len(self.normas),
                    "dispositivos": len(self.dispositivos),
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        log.info("indice salvo em %s", diretorio)

    @classmethod
    def carregar(cls, diretorio: Path, **kwargs: object) -> Indice:
        caminho = diretorio / ARQUIVO_DISPOSITIVOS
        if not caminho.exists():
            raise IndiceAusente(f"indice nao encontrado em {diretorio}; rode a indexacao")

        indice = cls(**kwargs)  # type: ignore[arg-type]
        normas = json.loads((diretorio / ARQUIVO_NORMAS).read_text(encoding="utf-8"))
        dispositivos = json.loads(caminho.read_text(encoding="utf-8"))
        meta = json.loads((diretorio / ARQUIVO_META).read_text(encoding="utf-8"))

        indice.normas = {n["id_norma"]: Norma(**n) for n in normas}
        indice.dispositivos = {d["id_dispositivo"]: Dispositivo(**d) for d in dispositivos}
        indice.corpus_ficticio = bool(meta.get("corpus_ficticio", False))
        indice.hashes = meta.get("hashes", {})

        ids = list(indice.dispositivos)
        textos = [indice.dispositivos[i].texto_com_contexto for i in ids]
        indice.lexical.indexar_textos(ids, textos)
        indice.semantico.indexar_textos(ids, textos)
        if indice.vetorial is not None:
            indice.vetorial.indexar_textos(ids, textos)  # type: ignore[attr-defined]
        return indice

    # ----------------------------------------------------------------- consulta
    @property
    def vazio(self) -> bool:
        return not self.dispositivos

    def buscar(
        self,
        pergunta: str,
        *,
        top_k: int = 8,
        data_referencia: date | None = None,
        incluir_revogados: bool = False,
    ) -> list[Passagem]:
        """Busca hibrida com filtro de vigencia.

        O filtro acontece **na recuperacao**, nunca na geracao: um dispositivo
        revogado que chega ao gerador vai acabar citado. Por isso buscamos uma
        margem maior e descartamos antes de cortar em ``top_k``.
        """
        if self.vazio:
            return []

        referencia = data_referencia or date.today()
        margem = max(top_k * 4, 40)

        # O braco e configuravel porque a medicao nao foi unanime: ver o
        # capitulo de avaliacao no README.
        lexical = self.lexical.buscar(pergunta, margem) if self.braco != "semantico" else []
        semantico = self.semantico.buscar(pergunta, margem) if self.braco != "lexical" else []
        fundidos = normalizar_escores(fundir_rrf(lexical, semantico, k_rrf=self.k_rrf))

        passagens: list[Passagem] = []
        for resultado in fundidos:
            dispositivo = self.dispositivos.get(resultado.id_documento)
            if dispositivo is None:
                continue
            if not incluir_revogados and not dispositivo.vigente_em(referencia):
                continue
            norma = self.normas.get(dispositivo.id_norma)
            if norma is None:
                continue

            passagens.append(
                Passagem(
                    dispositivo=dispositivo,
                    norma=norma,
                    escore=resultado.escore,
                    escore_lexical=resultado.escore_lexical,
                    escore_semantico=resultado.escore_semantico,
                    posicao_lexical=resultado.posicao_lexical,
                    posicao_semantica=resultado.posicao_semantica,
                )
            )
            if len(passagens) >= top_k:
                break

        return passagens

    def resumo(self) -> dict[str, float | bool]:
        revogados = sum(1 for d in self.dispositivos.values() if d.revogado)
        return {
            "normas": len(self.normas),
            "dispositivos": len(self.dispositivos),
            "revogados": revogados,
            "corpus_ficticio": self.corpus_ficticio,
            "braco": self.braco,
        }


def buscar_somente(
    recuperador: BM25 | RecuperadorTfIdf, pergunta: str, k: int
) -> list[tuple[str, float]]:
    """Atalho usado pela avaliacao para medir cada braco isoladamente."""
    return recuperador.buscar(pergunta, k)


def ids_de(passagens: Sequence[Passagem]) -> list[str]:
    return [p.dispositivo.id_dispositivo for p in passagens]
