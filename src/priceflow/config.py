"""Configuração por variáveis de ambiente (prefixo PRICEFLOW_) ou arquivo .env."""

from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Configuracao(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="PRICEFLOW_",
        env_file=".env",
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        extra="ignore",
    )

    ai_provider: str | None = None
    ai_model: str | None = None
    ai_api_key: SecretStr | None = None
    ai_workspace_id: str | None = None
    ai_effort: Literal["low", "medium", "high", "xhigh", "max"] = "medium"
    ai_max_tokens: int = Field(default=64_000, ge=1_000, le=128_000)
    max_custo_usd: float = Field(default=1.0, gt=0, description="Teto acumulado de gasto.")
    max_paginas: int = Field(default=100, ge=1)
    ai_timeout_s: float = Field(default=600.0, gt=0)
    ai_max_retries: int = Field(default=2, ge=0, le=5)
    ai_tentativas_validacao: int = Field(default=2, ge=1, le=5)
    estrategia_extracao: Literal["documento", "blocos"] = "documento"
    paginas_por_bloco: int = Field(default=1, ge=1)
    max_pdf_mb: int = Field(default=20, ge=1)
    outputs_dir: Path = Path("outputs")
