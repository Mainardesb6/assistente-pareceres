"""Modelos de dominio do assistente de consulta normativa.

A unidade de recuperacao e o **dispositivo** - artigo, paragrafo, inciso,
alinea - e nao um bloco de N tokens. Texto normativo ja vem segmentado pelo
legislador; cortar a cada 512 tokens parte o inciso ao meio e destroi a
citacao, que e justamente o que torna a resposta verificavel.
"""

from __future__ import annotations

from datetime import date
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_validator


class TipoNorma(StrEnum):
    LEI = "lei"
    DECRETO = "decreto"
    RESOLUCAO = "resolucao"
    INSTRUCAO = "instrucao_normativa"
    PORTARIA = "portaria"
    ACORDAO = "acordao"
    ORIENTACAO = "orientacao"
    OUTRO = "outro"


class Situacao(StrEnum):
    VIGENTE = "vigente"
    REVOGADA = "revogada"
    ALTERADA = "alterada"


class TipoDispositivo(StrEnum):
    ARTIGO = "artigo"
    PARAGRAFO = "paragrafo"
    INCISO = "inciso"
    ALINEA = "alinea"
    CAPUT_ANEXO = "texto_livre"


class Norma(BaseModel):
    """Um ato normativo inteiro."""

    model_config = ConfigDict(frozen=True)

    id_norma: str = Field(description="Identificador estavel, ex.: lei-14133-2021")
    tipo: TipoNorma
    numero: str
    ano: int
    esfera: str = Field(default="federal", description="federal, estadual, interna")
    orgao: str | None = None
    ementa: str = ""
    situacao: Situacao = Situacao.VIGENTE
    data_publicacao: date | None = None
    arquivo: str | None = None
    ficticia: bool = Field(
        default=False,
        description="Norma de demonstracao, inventada para exercitar o pipeline",
    )

    @property
    def rotulo(self) -> str:
        nome = {
            TipoNorma.LEI: "Lei",
            TipoNorma.DECRETO: "Decreto",
            TipoNorma.RESOLUCAO: "Resolução",
            TipoNorma.INSTRUCAO: "Instrução Normativa",
            TipoNorma.PORTARIA: "Portaria",
            TipoNorma.ACORDAO: "Acórdão",
            TipoNorma.ORIENTACAO: "Orientação",
            TipoNorma.OUTRO: "Ato",
        }[self.tipo]
        return f"{nome} nº {self.numero}/{self.ano}"


class Dispositivo(BaseModel):
    """Um dispositivo isolado, com o caput do pai anexado.

    ``texto_com_contexto`` existe porque um inciso sozinho e ininteligivel:
    "II - o prazo de vigencia" so significa algo junto do caput que o rege. O
    texto indexado carrega o caput; a citacao aponta o dispositivo exato.
    """

    model_config = ConfigDict(frozen=True)

    id_dispositivo: str = Field(description="ex.: lei-14133-2021:art_65:p_2:inc_ii")
    id_norma: str
    tipo: TipoDispositivo
    caminho: str = Field(description="Caminho legivel, ex.: art. 65, § 2º, II")
    texto: str
    texto_com_contexto: str
    ordem: int
    vigencia_inicio: date | None = None
    vigencia_fim: date | None = Field(
        default=None, description="Preenchido quando a revogacao tem data conhecida"
    )
    revogado: bool = Field(
        default=False,
        description="Revogado sem data conhecida; o texto traz a marca de revogacao",
    )

    @field_validator("texto", "texto_com_contexto")
    @classmethod
    def _sem_vazio(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("dispositivo sem texto")
        return v.strip()

    def vigente_em(self, quando: date) -> bool:
        """Norma revogada recuperada como vigente e erro grave em parecer."""
        if self.revogado:
            return False
        if self.vigencia_inicio and quando < self.vigencia_inicio:
            return False
        return not (self.vigencia_fim and quando > self.vigencia_fim)


class Passagem(BaseModel):
    """Um dispositivo recuperado, com a pontuacao que o trouxe."""

    dispositivo: Dispositivo
    norma: Norma
    escore: float
    escore_lexical: float = 0.0
    escore_semantico: float = 0.0
    posicao_lexical: int | None = None
    posicao_semantica: int | None = None

    @property
    def citacao(self) -> str:
        return f"{self.norma.rotulo}, {self.dispositivo.caminho}"


class Citacao(BaseModel):
    """Citacao presente na resposta, apos verificacao contra o indice."""

    id_dispositivo: str
    texto_citado: str
    verificada: bool
    motivo: str | None = None


class Confianca(StrEnum):
    ALTA = "alta"
    MEDIA = "media"
    BAIXA = "baixa"
    ABSTENCAO = "abstencao"


class Resposta(BaseModel):
    """Resposta devolvida ao usuario.

    Sempre acompanhada das passagens que a sustentam. Quando nenhuma passagem
    passa do limiar, ``confianca`` e ``ABSTENCAO`` e ``texto`` diz isso - o
    sistema nao inventa fundamento.
    """

    pergunta: str
    texto: str
    confianca: Confianca
    passagens: list[Passagem] = Field(default_factory=list)
    citacoes: list[Citacao] = Field(default_factory=list)
    alertas: list[str] = Field(default_factory=list)
    data_referencia: date
    gerador: str = "extrativo"
    corpus_ficticio: bool = False

    @property
    def fundamentada(self) -> bool:
        return self.confianca is not Confianca.ABSTENCAO
