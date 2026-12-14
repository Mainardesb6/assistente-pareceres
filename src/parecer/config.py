"""Configuracao da aplicacao, carregada de variaveis de ambiente."""

from __future__ import annotations

from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Config(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="PARECER_", env_file=".env", extra="ignore"
    )

    corpus_dir: Path = Field(default=Path("./corpus"))
    dados_dir: Path = Field(default=Path("./dados"))

    # Recuperacao
    top_k: int = 8
    k_rrf: int = Field(default=60, description="Constante da fusao reciproca de rankings")
    limiar_relevancia: float = Field(
        default=0.25,
        description=(
            "Media geometrica entre cobertura de termos e cosseno. Abaixo "
            "disto o sistema se abstem em vez de responder"
        ),
    )
    min_dispositivos: int = 1

    gerador: str = Field(default="extrativo", description="extrativo ou llm")
    braco: str = Field(
        default="hibrido",
        description="lexical, semantico ou hibrido; ver o capitulo de avaliacao",
    )

    @property
    def indice(self) -> Path:
        return self.dados_dir / "indice"

    def preparar_diretorios(self) -> None:
        for caminho in (self.corpus_dir, self.dados_dir, self.indice):
            caminho.mkdir(parents=True, exist_ok=True)


def carregar_config() -> Config:
    cfg = Config()
    cfg.preparar_diretorios()
    return cfg
