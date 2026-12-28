"""Archivos de grabaciones y análisis. Las grabaciones se pueden borrar sin perder las métricas."""
from __future__ import annotations

from pathlib import Path
from typing import Optional

from ..acoustics.schema import VocalAnalysis
from ..config import Settings


def audio_path(s: Settings, attempt_id: int) -> Path:
    return s.audio_dir / f"{attempt_id}.wav"


def analysis_path(s: Settings, attempt_id: int) -> Path:
    return s.analysis_dir / f"{attempt_id}.json"


def save_analysis(s: Settings, attempt_id: int, analysis: VocalAnalysis) -> None:
    analysis_path(s, attempt_id).write_text(analysis.model_dump_json())


def load_analysis(s: Settings, attempt_id: int) -> Optional[VocalAnalysis]:
    p = analysis_path(s, attempt_id)
    return VocalAnalysis.model_validate_json(p.read_text()) if p.exists() else None


def delete_attempt_files(s: Settings, attempt_id: int, audio_only: bool = False) -> None:
    audio_path(s, attempt_id).unlink(missing_ok=True)
    if not audio_only:
        analysis_path(s, attempt_id).unlink(missing_ok=True)
