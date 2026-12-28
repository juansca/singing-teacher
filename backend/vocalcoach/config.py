"""Configuración por variables de entorno (ver .env.example)."""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]


def has_ant_profile() -> bool:
    """¿Hay una sesión iniciada con `ant auth login`? El SDK la usa sola, sin variables de entorno."""
    base = Path(os.environ.get("ANTHROPIC_CONFIG_DIR") or Path.home() / ".config" / "anthropic")
    return any((base / "credentials").glob("*.json"))


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(REPO_ROOT / ".env", ".env"), extra="ignore")

    data_dir: Path = REPO_ROOT / "data"
    skills_dir: Path = REPO_ROOT / "skills"
    knowledge_dir: Path = REPO_ROOT / "knowledge"
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    # auto: usa el LLM si hay credenciales de Anthropic (clave en el entorno o sesión de `ant auth login`);
    # si no, el profesor básico por reglas.
    teacher_mode: Literal["auto", "llm", "basic"] = "auto"
    llm_model: str = "claude-opus-5-5"
    llm_effort: Literal["low", "medium", "high", "xhigh", "max"] = "high"
    # Para los turnos de conversación (sin toma que analizar) alcanza con menos razonamiento y responde antes.
    llm_effort_chat: Literal["low", "medium", "high", "xhigh", "max"] = "low"
    llm_max_tool_rounds: int = 12
    llm_refusal_fallback: bool = True

    # Voz local (opcional): síntesis con Piper y reconocimiento con Whisper, sin salir de esta máquina.
    voice_tts_voice: str = "es_AR-daniela-high"
    voice_stt_model: str = "small"  # tiny | base | small | medium

    @property
    def database_url(self) -> str:
        return f"sqlite:///{self.data_dir / 'vocalcoach.db'}"

    @property
    def audio_dir(self) -> Path:
        return self.data_dir / "audio"

    @property
    def analysis_dir(self) -> Path:
        return self.data_dir / "analysis"

    def llm_enabled(self) -> bool:
        if self.teacher_mode == "basic":
            return False
        if self.teacher_mode == "llm":
            return True
        return bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")) or has_ant_profile()


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    # pydantic-settings lee el .env pero no lo exporta: el SDK de Anthropic necesita la clave en el entorno.
    env_file = REPO_ROOT / ".env"
    if env_file.exists():
        for line in env_file.read_text().splitlines():
            if line.startswith("ANTHROPIC_") and "=" in line:
                k, v = line.split("=", 1)
                if v.strip():
                    os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))
    for d in (s.data_dir, s.audio_dir, s.analysis_dir):
        d.mkdir(parents=True, exist_ok=True)
    return s
