from __future__ import annotations

import os
from pathlib import Path
from typing import Literal

try:
    from pydantic_settings import BaseSettings, SettingsConfigDict
    _HAS_PYDANTIC_SETTINGS = True
except ImportError:
    from pydantic import BaseModel as BaseSettings  # type: ignore
    SettingsConfigDict = None  # type: ignore
    _HAS_PYDANTIC_SETTINGS = False


class Settings(BaseSettings):
    OFFLINE_MODE: bool = True
    SEED: int = 42
    DB_PATH: str = str(Path(__file__).resolve().parents[1] / "data" / "trustchain.db")
    NLI_MODEL_ID: str = "MoritzLaurer/DeBERTa-v3-base-mnli-fever-anli"
    NLI_BACKEND: Literal["auto", "onnx", "transformers", "heuristic"] = "auto"
    GROQ_API_KEY: str = ""
    GEMINI_API_KEY: str = ""
    ALPHA_TARGET: float = 0.10
    CONFORMAL_WINDOW: int = 200
    DOMAIN_PACKS_DIR: str = str(Path(__file__).resolve().parents[1] / "domain_packs")
    FIXTURES_DIR: str = str(Path(__file__).resolve().parents[1] / "fixtures")
    MODELS_DIR: str = str(Path(__file__).resolve().parents[1] / "models")

    if _HAS_PYDANTIC_SETTINGS:
        model_config = SettingsConfigDict(
            env_file=".env",
            env_file_encoding="utf-8",
            extra="ignore",
        )


def get_settings() -> Settings:
    if _HAS_PYDANTIC_SETTINGS:
        return Settings()
    # Env fallback when pydantic-settings is not installed
    kwargs: dict[str, object] = {}
    for field_name in Settings.model_fields:
        if field_name in os.environ:
            val = os.environ[field_name]
            if field_name == "OFFLINE_MODE":
                kwargs[field_name] = val.lower() in ("1", "true", "yes")
            elif field_name in ("SEED", "CONFORMAL_WINDOW"):
                kwargs[field_name] = int(val)
            elif field_name == "ALPHA_TARGET":
                kwargs[field_name] = float(val)
            else:
                kwargs[field_name] = val
    return Settings(**kwargs)  # type: ignore[arg-type]


settings = get_settings()
