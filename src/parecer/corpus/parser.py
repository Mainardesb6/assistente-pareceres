"""Parser estrutural de texto normativo brasileiro.

Esta e a decisao tecnica que define o projeto. O padrao em RAG e fatiar o texto
a cada N tokens com sobreposicao; em norma juridica isso e destrutivo:

* corta o inciso no meio e a citacao deixa de bater com o texto;
* mistura o fim de um artigo com o inicio do seguinte, e a resposta passa a
  atribuir ao art. 65 o que estava no art. 66;
* perde a hierarquia, sem a qual "II" nao significa nada.

Texto normativo ja vem segmentado pelo legislador. O parser respeita essa
segmentacao: cada dispositivo vira uma unidade, e o caput que o rege e anexado
ao texto indexado para que o trecho isolado continue inteligivel.

Formato de entrada: arquivos .txt ou .md com um cabecalho de metadados entre
linhas de tres hifens, seguido do texto da norma.
"""

from __future__ import annotations

import logging
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date

from parecer.dominio.modelos import (
    Dispositivo,
    Norma,
    Situacao,
    TipoDispositivo,
    TipoNorma,
)

log = logging.getLogger(__name__)

# "Art. 1º", "Art. 1o", "Art. 10.", "Artigo 5º"
RE_ARTIGO = re.compile(r"^\s*Art(?:igo)?\.?\s*(\d{1,4})\s*[ºo°\.\-–]?\s*(.*)$", re.IGNORECASE)
# "§ 1º", "§ 2o", "Parágrafo único."
RE_PARAGRAFO = re.compile(r"^\s*§\s*(\d{1,3})\s*[ºo°\.\-–]?\s*(.*)$")
RE_PARAGRAFO_UNICO = re.compile(r"^\s*Par[áa]grafo\s+[úu]nico\.?\s*[-–]?\s*(.*)$", re.IGNORECASE)
# "I - texto", "XIV – texto", "II. texto"
RE_INCISO = re.compile(r"^\s*([IVXLCivxlc]{1,7})\s*[-–—\.\)]\s+(.*)$")
# "a) texto"
RE_ALINEA = re.compile(r"^\s*([a-z])\s*\)\s*(.*)$")
# Cabecalhos estruturais: contexto, nao dispositivo
RE_SECAO = re.compile(
    r"^\s*(T[ÍI]TULO|CAP[ÍI]TULO|SE[ÇC][ÃA]O|SUBSE[ÇC][ÃA]O|LIVRO|ANEXO)\b(.*)$",
    re.IGNORECASE,
)
RE_REVOGADO = re.compile(r"\(\s*revogad[oa]\b", re.IGNORECASE)
RE_REVOGADO_DATA = re.compile(r"\[\[\s*revogado\s+em\s+(\d{4}-\d{2}-\d{2})\s*\]\]", re.IGNORECASE)

ROMANOS = {
    "i": 1, "v": 5, "x": 10, "l": 50, "c": 100, "d": 500, "m": 1000,
}


def romano_para_int(texto: str) -> int | None:
    """Converte numeral romano em inteiro; devolve None se nao for romano."""
    texto = texto.lower()
    if not texto or any(c not in ROMANOS for c in texto):
        return None
    total = 0
    anterior = 0
    for caractere in reversed(texto):
        valor = ROMANOS[caractere]
        total = total - valor if valor < anterior else total + valor
        anterior = max(anterior, valor)
    return total


def _ascii(texto: str) -> str:
    decomposto = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in decomposto if not unicodedata.combining(c)).lower()


@dataclass
class _Estado:
    """Posicao corrente na hierarquia enquanto o parser percorre as linhas."""

    artigo: str | None = None
    artigo_caput: str = ""
    artigo_rotulo: str = ""
    paragrafo: str | None = None
    paragrafo_texto: str = ""
    paragrafo_rotulo: str = ""
    inciso: str | None = None
    inciso_texto: str = ""
    inciso_rotulo: str = ""
    secao: str = ""
    dispositivos: list[Dispositivo] = field(default_factory=list)
    # Posicao no documento, capturada na abertura. A emissao acontece no
    # fechamento (de dentro para fora), entao a ordem de emissao nao e a ordem
    # de leitura: sem isto, o caput sairia depois dos proprios incisos.
    cursor: int = 0
    pos_artigo: int = 0
    pos_paragrafo: int = 0
    pos_inciso: int = 0


def ler_cabecalho(texto: str) -> tuple[dict[str, str], str]:
    """Separa o cabecalho de metadados do corpo da norma."""
    linhas = texto.splitlines()
    if not linhas or linhas[0].strip() != "---":
        return {}, texto

    metadados: dict[str, str] = {}
    for posicao, linha in enumerate(linhas[1:], start=1):
        if linha.strip() == "---":
            return metadados, "\n".join(linhas[posicao + 1 :])
        if ":" in linha:
            chave, valor = linha.split(":", 1)
            metadados[chave.strip().lower()] = valor.strip()
    return metadados, texto


def montar_norma(metadados: dict[str, str], arquivo: str) -> Norma:
    def _data(valor: str | None) -> date | None:
        try:
            return date.fromisoformat(valor) if valor else None
        except ValueError:
            return None

    tipo_bruto = _ascii(metadados.get("tipo", "outro")).replace(" ", "_")
    try:
        tipo = TipoNorma(tipo_bruto)
    except ValueError:
        tipo = TipoNorma.OUTRO

    situacao_bruta = _ascii(metadados.get("situacao", "vigente"))
    try:
        situacao = Situacao(situacao_bruta)
    except ValueError:
        situacao = Situacao.VIGENTE

    numero = metadados.get("numero", "s/n")
    ano = int(metadados.get("ano", "0") or 0)
    identificador = metadados.get("id") or (
        f"{tipo.value}-{re.sub(r'[^0-9]', '', numero) or 'sn'}-{ano}"
    )

    return Norma(
        id_norma=identificador,
        tipo=tipo,
        numero=numero,
        ano=ano,
        esfera=metadados.get("esfera", "federal"),
        orgao=metadados.get("orgao") or None,
        ementa=metadados.get("ementa", ""),
        situacao=situacao,
        data_publicacao=_data(metadados.get("data_publicacao")),
        arquivo=arquivo,
        ficticia=_ascii(metadados.get("ficticia", "false")).startswith(("t", "s", "1")),
    )


class ParserNormativo:
    """Transforma o texto de uma norma em dispositivos hierarquizados."""

    def __init__(self, norma: Norma) -> None:
        self.norma = norma
        self.estado = _Estado()

    # ------------------------------------------------------------------ api
    def analisar(self, corpo: str) -> list[Dispositivo]:
        for linha in corpo.splitlines():
            if not linha.strip():
                continue
            self._linha(linha.rstrip())
        self._fechar_tudo()
        return sorted(self.estado.dispositivos, key=lambda d: d.ordem)

    # -------------------------------------------------------------- linhas
    def _linha(self, linha: str) -> None:
        if (achado := RE_SECAO.match(linha)) and len(linha) < 120:
            self.estado.secao = linha.strip()
            return

        if achado := RE_ARTIGO.match(linha):
            self._novo_artigo(achado.group(1), achado.group(2))
            return

        if achado := RE_PARAGRAFO_UNICO.match(linha):
            self._novo_paragrafo("unico", achado.group(1))
            return

        if achado := RE_PARAGRAFO.match(linha):
            self._novo_paragrafo(achado.group(1), achado.group(2))
            return

        # Alinea so existe dentro de inciso; fora disso e texto corrido.
        if (achado := RE_ALINEA.match(linha)) and self.estado.inciso is not None:
            self._nova_alinea(achado.group(1), achado.group(2))
            return

        if (achado := RE_INCISO.match(linha)) and romano_para_int(achado.group(1)) is not None:
            self._novo_inciso(achado.group(1), achado.group(2))
            return

        self._continuar(linha.strip())

    def _continuar(self, texto: str) -> None:
        """Linha de continuacao pertence ao dispositivo mais profundo aberto."""
        if self.estado.inciso is not None:
            self.estado.inciso_texto = f"{self.estado.inciso_texto} {texto}".strip()
        elif self.estado.paragrafo is not None:
            self.estado.paragrafo_texto = f"{self.estado.paragrafo_texto} {texto}".strip()
        elif self.estado.artigo is not None:
            self.estado.artigo_caput = f"{self.estado.artigo_caput} {texto}".strip()

    # ----------------------------------------------------------- aberturas
    def _novo_artigo(self, numero: str, resto: str) -> None:
        self._fechar_tudo()
        self.estado.cursor += 1
        self.estado.pos_artigo = self.estado.cursor
        self.estado.artigo = numero
        self.estado.artigo_caput = resto.strip()
        sufixo = "º" if int(numero) <= 9 else ""
        self.estado.artigo_rotulo = f"art. {numero}{sufixo}"

    def _novo_paragrafo(self, numero: str, resto: str) -> None:
        self._fechar_inciso()
        self._fechar_paragrafo()
        self.estado.cursor += 1
        self.estado.pos_paragrafo = self.estado.cursor
        self.estado.paragrafo = numero
        self.estado.paragrafo_texto = resto.strip()
        if numero == "unico":
            self.estado.paragrafo_rotulo = "parágrafo único"
        else:
            sufixo = "º" if int(numero) <= 9 else ""
            self.estado.paragrafo_rotulo = f"§ {numero}{sufixo}"

    def _novo_inciso(self, romano: str, resto: str) -> None:
        self._fechar_inciso()
        self.estado.cursor += 1
        self.estado.pos_inciso = self.estado.cursor
        self.estado.inciso = romano.upper()
        self.estado.inciso_texto = resto.strip()
        self.estado.inciso_rotulo = romano.upper()

    def _nova_alinea(self, letra: str, resto: str) -> None:
        """Alinea e emitida na hora: nao ha nivel mais profundo para acumular."""
        self.estado.cursor += 1
        inciso = (self.estado.inciso or "").lower()
        self._emitir(
            TipoDispositivo.ALINEA,
            identificador=f"{self._prefixo_inciso()}:inc_{inciso}:al_{letra.lower()}",
            caminho_partes=[*self._caminho_ate_paragrafo(), self.estado.inciso_rotulo,
                            f"{letra.lower()})"],
            texto=resto.strip(),
            pai=self._texto_pai_do_inciso(),
            posicao=self.estado.cursor,
        )

    # ------------------------------------------------------------ fechamento
    def _fechar_inciso(self) -> None:
        if self.estado.inciso is None:
            return
        self._emitir(
            TipoDispositivo.INCISO,
            identificador=f"{self._prefixo_inciso()}:inc_{self.estado.inciso.lower()}",
            caminho_partes=[*self._caminho_ate_paragrafo(), self.estado.inciso_rotulo],
            texto=self.estado.inciso_texto,
            pai=self._texto_pai_do_inciso(somente_acima=True),
            posicao=self.estado.pos_inciso,
        )
        self.estado.inciso = None
        self.estado.inciso_texto = ""
        self.estado.inciso_rotulo = ""

    def _fechar_paragrafo(self) -> None:
        if self.estado.paragrafo is None:
            return
        if self.estado.paragrafo_texto:
            self._emitir(
                TipoDispositivo.PARAGRAFO,
                identificador=f"{self._prefixo_artigo()}:p_{self.estado.paragrafo}",
                caminho_partes=[self.estado.artigo_rotulo, self.estado.paragrafo_rotulo],
                texto=self.estado.paragrafo_texto,
                pai=self.estado.artigo_caput,
                posicao=self.estado.pos_paragrafo,
            )
        self.estado.paragrafo = None
        self.estado.paragrafo_texto = ""
        self.estado.paragrafo_rotulo = ""

    def _fechar_artigo(self) -> None:
        if self.estado.artigo is None:
            return
        if self.estado.artigo_caput:
            self._emitir(
                TipoDispositivo.ARTIGO,
                identificador=self._prefixo_artigo(),
                caminho_partes=[self.estado.artigo_rotulo],
                texto=self.estado.artigo_caput,
                pai="",
                posicao=self.estado.pos_artigo,
            )
        self.estado.artigo = None
        self.estado.artigo_caput = ""
        self.estado.artigo_rotulo = ""

    def _fechar_tudo(self) -> None:
        self._fechar_inciso()
        self._fechar_paragrafo()
        self._fechar_artigo()

    # ---------------------------------------------------------------- apoio
    def _texto_pai_do_inciso(self, somente_acima: bool = False) -> str:
        """O inciso pende do paragrafo quando ha um; do caput quando nao ha."""
        if self.estado.paragrafo is not None and self.estado.paragrafo_texto:
            base = self.estado.paragrafo_texto
        else:
            base = self.estado.artigo_caput
        if somente_acima or not self.estado.inciso_texto:
            return base
        return f"{base} {self.estado.inciso_texto}".strip()

    def _prefixo_artigo(self) -> str:
        if self.estado.artigo:
            return f"{self.norma.id_norma}:art_{self.estado.artigo}"
        return f"{self.norma.id_norma}:preambulo"

    def _prefixo_inciso(self) -> str:
        """Inciso pende do paragrafo quando ha um aberto; senao, do artigo."""
        base = self._prefixo_artigo()
        if self.estado.paragrafo:
            return f"{base}:p_{self.estado.paragrafo}"
        return base

    def _caminho_ate_paragrafo(self) -> list[str]:
        return [p for p in (self.estado.artigo_rotulo, self.estado.paragrafo_rotulo) if p]

    def _emitir(
        self,
        tipo: TipoDispositivo,
        *,
        identificador: str,
        caminho_partes: list[str],
        texto: str,
        pai: str,
        posicao: int,
    ) -> None:
        texto = texto.strip()
        if not texto:
            return

        caminho = ", ".join(p for p in caminho_partes if p)

        revogado = bool(RE_REVOGADO.search(texto))
        vigencia_fim = None
        if achado := RE_REVOGADO_DATA.search(texto):
            try:
                vigencia_fim = date.fromisoformat(achado.group(1))
                revogado = False
            except ValueError:
                revogado = True
            texto = RE_REVOGADO_DATA.sub("", texto).strip()

        contexto = " ".join(p for p in (pai, texto) if p).strip()
        if self.estado.secao:
            contexto = f"[{self.estado.secao}] {contexto}"

        self.estado.dispositivos.append(
            Dispositivo(
                id_dispositivo=identificador,
                id_norma=self.norma.id_norma,
                tipo=tipo,
                caminho=caminho or "texto",
                texto=texto,
                texto_com_contexto=contexto,
                ordem=posicao,
                vigencia_inicio=self.norma.data_publicacao,
                vigencia_fim=vigencia_fim,
                revogado=revogado,
            )
        )


def analisar_norma(texto: str, arquivo: str = "") -> tuple[Norma, list[Dispositivo]]:
    """Le cabecalho e corpo e devolve a norma com seus dispositivos."""
    metadados, corpo = ler_cabecalho(texto)
    norma = montar_norma(metadados, arquivo)
    dispositivos = ParserNormativo(norma).analisar(corpo)
    log.info("%s: %s dispositivos", norma.rotulo, len(dispositivos))
    return norma, dispositivos
