"""Contrato de datos del análisis acústico (versionado).

Este esquema es lo que consumen la API, la interfaz y el agente. Separa
explícitamente los niveles epistémicos:

1. medición directa      -> F0, energía, espectro por frame (``Contour``)
2. característica derivada -> cents, deriva, vibrato, estabilidad (``NoteAnalysis``, ``Event``)
3. interpretación musical -> comparación con la referencia (``target_*``, ``timing``)
4. hipótesis pedagógica   -> NUNCA se produce acá; es tarea del agente
5. causa fisiológica      -> NUNCA se afirma; no es medible con audio solo

Niveles de detalle para el LLM: ``Summary`` -> ``PhraseAnalysis`` -> ``NoteAnalysis``
-> serie temporal reducida (``NoteSeries``). El contorno completo solo lo usa la UI.
"""
from __future__ import annotations

from typing import Any, Literal, Optional

from pydantic import BaseModel, Field

SCHEMA_VERSION = "1.0"

DeviationBasis = Literal["reference", "nearest_semitone"]


class SignalQuality(BaseModel):
    """Calidad de la grabación. Condiciona la confianza de todo lo demás."""

    snr_db: Optional[float] = Field(None, description="Relación voz/ruido de fondo estimada; None si no hubo silencios para medirla")
    clipping_fraction: float = Field(description="Fracción de muestras saturadas")
    voiced_fraction: float = Field(description="Fracción de frames con voz detectada")
    mean_voicing_prob: float = Field(description="Probabilidad media de sonoridad (pYIN) en frames con voz")
    level: Literal["alta", "media", "baja"]
    warnings: list[str] = Field(default_factory=list)


class Vibrato(BaseModel):
    present: bool
    rate_hz: Optional[float] = None
    extent_cents: Optional[float] = Field(None, description="Semi-amplitud (±) de la oscilación")
    regularity: Optional[float] = Field(None, description="0..1, fracción de la variación explicada por una oscilación periódica")


class NoteEnergy(BaseModel):
    mean_db: float = Field(description="Nivel medio relativo al nivel alto de la toma (0 dB ≈ lo más fuerte)")
    slope_db_per_s: float
    end_drop_db: float = Field(description="Nivel del tramo final menos nivel del tramo central")


class NoteBrightness(BaseModel):
    """Indicadores espectrales. Describen distribución de energía, NO calidad vocal."""

    centroid_hz: float
    centroid_slope_hz_per_s: float
    hf_ratio: float = Field(description="Fracción de energía por encima de 2 kHz")


class NoteTiming(BaseModel):
    onset_dev_s: Optional[float] = Field(None, description="Inicio cantado menos inicio de referencia (+ = tarde), tras descontar la latencia global estimada")
    duration_ratio: float = Field(description="Duración con voz / duración de referencia")


class NoteAnalysis(BaseModel):
    id: str
    index: int
    phrase_id: str
    start_s: float
    end_s: float
    duration_s: float
    ref_index: Optional[int] = Field(None, description="Índice de la nota en la melodía de referencia, si existe")
    target_midi: Optional[float] = None
    target_name: Optional[str] = None
    pitch_hz: Optional[float] = None
    pitch_midi: Optional[float] = None
    pitch_name: Optional[str] = None
    deviation_basis: DeviationBasis
    core_cents: Optional[float] = Field(None, description="Desviación mediana del tramo central respecto del objetivo")
    onset_cents: Optional[float] = Field(None, description="Desviación mediana del ataque")
    end_cents: Optional[float] = Field(None, description="Desviación mediana del tramo final")
    tail_cents: Optional[float] = Field(None, description="Desviación de los últimos ~60 ms (para detectar una caída rápida justo antes del corte)")
    drift_cents_per_s: Optional[float] = Field(None, description="Pendiente lineal de la afinación tras el ataque")
    drift_total_cents: Optional[float] = Field(None, description="end_cents - core_cents")
    stability_cents: Optional[float] = Field(None, description="Desvío estándar de la variación lenta no periódica (sin vibrato ni tendencia)")
    fast_variation_cents: Optional[float] = Field(None, description="Desvío estándar de la variación rápida (incluye vibrato si lo hay)")
    settle_time_s: Optional[float] = Field(None, description="Tiempo hasta quedar a ±25 cents del valor central")
    vibrato: Optional[Vibrato] = None
    energy: Optional[NoteEnergy] = None
    brightness: Optional[NoteBrightness] = None
    timing: Optional[NoteTiming] = None
    voiced_coverage: float = Field(description="Fracción de la nota con voz detectada")
    confidence: float = Field(description="0..1; combina sonoridad, cobertura, duración y calidad de señal")
    flags: list[str] = Field(default_factory=list)


EventType = Literal[
    "pitch_deviation",
    "wrong_note",
    "end_drift",
    "onset_glide",
    "instability",
    "vibrato",
    "energy_decay",
    "timing_deviation",
    "note_missing",
    "low_confidence",
    "phrase_tendency",
    "progressive_drift",
]


class Event(BaseModel):
    """Hecho acústico localizable. Es una característica derivada, no un diagnóstico."""

    id: str
    type: EventType
    note_id: Optional[str] = None
    phrase_id: Optional[str] = None
    start_s: float
    end_s: float
    direction: Optional[Literal["flat", "sharp", "falling", "rising", "early", "late", "from_below", "from_above"]] = None
    severity: float = Field(description="0..1 según magnitud medida (no importancia pedagógica)")
    confidence: float
    possibly_expressive: bool = Field(False, description="True si el patrón suele ser un recurso expresivo legítimo (vibrato, portamento)")
    evidence: dict[str, Any] = Field(default_factory=dict)
    description: str = Field(description="Descripción factual, sin causas")


class PhraseAnalysis(BaseModel):
    id: str
    index: int
    start_s: float
    end_s: float
    note_ids: list[str]
    mean_signed_cents: Optional[float] = None
    mean_abs_cents: Optional[float] = None
    energy_start_db: Optional[float] = None
    energy_peak_db: Optional[float] = None
    energy_end_db: Optional[float] = None
    final_note_id: Optional[str] = None


class ReferenceInfo(BaseModel):
    available: bool
    source: Optional[str] = None
    n_notes: int = 0
    notes_matched: int = 0
    transposition_semitones: Optional[int] = Field(None, description="Transporte detectado entre lo cantado y la referencia (p. ej. -12 = una octava abajo)")
    time_offset_s: Optional[float] = Field(None, description="Latencia global estimada entre reproducción y grabación")
    fit: Optional[Literal["buena", "dudosa"]] = Field(None, description="Qué tan bien encajó la toma con la referencia. 'dudosa': las desviaciones contra la referencia no son confiables")
    fit_error_semitones: Optional[float] = Field(None, description="Error medio de los frames respecto de su nota de referencia, tras latencia y transporte")
    notes_outside_take: int = Field(0, description="Notas de la referencia que quedaron fuera de lo grabado (no cuentan como faltantes)")
    signature: Optional[str] = Field(None, description="Huella de la melodía de referencia usada; dos tomas solo se emparejan por nota de referencia si coincide")
    note: str = ""


class Summary(BaseModel):
    duration_s: float
    n_notes: int
    n_phrases: int
    pitch_range: Optional[list[str]] = None
    mean_signed_cents: Optional[float] = None
    mean_abs_cents: Optional[float] = None
    median_abs_cents: Optional[float] = None
    p90_abs_cents: Optional[float] = None
    pct_within_25_cents: Optional[float] = None
    pct_within_50_cents: Optional[float] = None
    onset_mean_cents: Optional[float] = Field(None, description="Tendencia de los ataques respecto del centro de cada nota")
    ending_mean_drift_cents: Optional[float] = Field(None, description="Deriva media al final de las notas largas")
    sustained_notes: int = Field(0, description="Notas de 0,6 s o más")
    sustained_stability_cents: Optional[float] = None
    onset_timing_std_s: Optional[float] = None
    tuning_offset_cents: Optional[float] = Field(None, description="Solo sin referencia: corrimiento global respecto de la escala temperada")
    reliable_notes: int = 0


class ReferenceBar(BaseModel):
    """Nota de la referencia ya ubicada en el tiempo de la toma y transportada. Solo para dibujar."""

    start_s: float
    end_s: float
    midi: float
    name: str


class Contour(BaseModel):
    """Serie temporal para la interfaz. No se envía al LLM."""

    fps: float
    t: list[float]
    midi: list[Optional[float]]
    rms_db: list[float]
    voiced_prob: list[float]


class NoteSeries(BaseModel):
    """Serie reducida de una nota, para que el agente investigue un patrón puntual."""

    note_id: str
    basis: DeviationBasis
    t_s: list[float] = Field(description="Tiempo relativo al inicio de la nota")
    cents: list[Optional[float]]
    energy_db: list[float]


class VocalAnalysis(BaseModel):
    schema_version: str = SCHEMA_VERSION
    analysis_id: str
    engine: dict[str, Any]
    quality: SignalQuality
    reference: ReferenceInfo
    summary: Summary
    phrases: list[PhraseAnalysis]
    notes: list[NoteAnalysis]
    events: list[Event]
    contour: Contour
    reference_track: list[ReferenceBar] = Field(default_factory=list, description="Referencia en tiempo de la toma, para la interfaz")

    def note(self, note_id: str) -> Optional[NoteAnalysis]:
        return next((n for n in self.notes if n.id == note_id), None)

    def llm_overview(self) -> dict[str, Any]:
        """Nivel 1 para el LLM: resumen + frases + eventos, sin series ni notas completas."""
        return {
            "schema_version": self.schema_version,
            "analysis_id": self.analysis_id,
            "quality": self.quality.model_dump(exclude_none=True),
            "reference": self.reference.model_dump(exclude_none=True),
            "summary": self.summary.model_dump(exclude_none=True),
            "phrases": [p.model_dump(exclude_none=True) for p in self.phrases],
            "events": [e.model_dump(exclude_none=True) for e in self.events],
            "note_index": [
                {
                    "id": n.id,
                    "t": [round(n.start_s, 2), round(n.end_s, 2)],
                    "target": n.target_name,
                    "sung": n.pitch_name,
                    "core_cents": n.core_cents,
                    "conf": n.confidence,
                }
                for n in self.notes
            ],
        }
