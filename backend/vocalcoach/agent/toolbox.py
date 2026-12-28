"""Herramientas del profesor virtual.

Tres familias, separadas a propósito:
- DATOS OBJETIVOS  (mediciones y registros; el agente los consulta, no los inventa)
- CONOCIMIENTO     (skills y fichas pedagógicas)
- ACCIONES         (registrar una intervención, guardar memoria)

La interpretación (hipótesis, prioridades, consigna) la hace el agente con esto.
"""
from __future__ import annotations

import json
from typing import Any, Callable, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..acoustics.compare import Target, compare_attempts, evaluate_target
from ..acoustics.pipeline import note_series
from ..acoustics.schema import VocalAnalysis
from ..config import Settings
from ..pedagogy.library import Library
from ..pedagogy.selection import build_target, rank_candidates, where_key
from ..progress.skill_model import compute_progress
from ..storage import db as m
from ..storage.files import load_analysis


class ToolError(Exception):
    """Error que se le devuelve al agente como resultado de la herramienta."""


def _schema(props: dict[str, Any], required: Optional[list[str]] = None) -> dict[str, Any]:
    return {"type": "object", "properties": props, "required": required if required is not None else list(props), "additionalProperties": False}


_INT = {"type": "integer"}
_STR = {"type": "string"}

TOOL_SPECS: list[dict[str, Any]] = [
    # --- datos objetivos ---
    {"name": "get_user_profile", "description": "DATOS. Perfil del alumno: objetivos personales, indicaciones de su profesor humano y preferencias guardadas.", "input_schema": _schema({})},
    {"name": "get_song_context", "description": "DATOS. Canción y fragmentos de la sesión actual, objetivo de la sesión y si hay melodía de referencia para cada fragmento.", "input_schema": _schema({})},
    {
        "name": "get_session_history",
        "description": "DATOS. Intentos e intervenciones anteriores con sus resultados medidos. scope: 'session' (esta sesión), 'song' (todas las sesiones de esta canción) o 'all'.",
        "input_schema": _schema({"scope": {"type": "string", "enum": ["session", "song", "all"]}, "limit": _INT}, ["scope"]),
    },
    {
        "name": "get_audio_analysis",
        "description": "DATOS. Análisis acústico de un intento en nivel resumen: calidad de señal, referencia, métricas globales, frases, eventos e índice de notas. Los eventos son hechos medidos, no diagnósticos.",
        "input_schema": _schema({"attempt_id": _INT}),
    },
    {
        "name": "get_phrase_analysis",
        "description": "DATOS. Todas las notas de una frase con sus métricas completas (ataque/centro/final en cents, deriva, estabilidad, vibrato, energía, timing, confianza).",
        "input_schema": _schema({"attempt_id": _INT, "phrase_id": _STR}),
    },
    {
        "name": "get_note_detail",
        "description": "DATOS. Una nota en máximo detalle: métricas más la serie temporal reducida (cents y energía a lo largo de la nota). Usar para investigar un patrón puntual.",
        "input_schema": _schema({"attempt_id": _INT, "note_id": _STR}),
    },
    {
        "name": "compare_attempts",
        "description": "DATOS. Comparación numérica entre dos intentos del mismo fragmento: cambios por métrica con veredicto (mejoró / sin_cambio / empeoró según el ruido de medición) y eventos resueltos, persistentes y nuevos.",
        "input_schema": _schema({"before_attempt_id": _INT, "after_attempt_id": _INT}),
    },
    {
        "name": "evaluate_intervention_result",
        "description": "DATOS. Veredicto objetivo de una intervención: compara la métrica objetivo entre el intento de origen y el nuevo, e informa efectos colaterales. No lo estimes vos: consultalo.",
        "input_schema": _schema({"intervention_id": _INT, "attempt_id": _INT}),
    },
    {
        "name": "get_progress",
        "description": "DATOS. Evolución entre sesiones: tendencia por dimensión, dificultades recurrentes (generales o de una canción) y qué intervenciones funcionaron.",
        "input_schema": _schema({"this_song_only": {"type": "boolean"}}),
    },
    # --- conocimiento ---
    {
        "name": "load_pedagogy_skill",
        "description": "CONOCIMIENTO. Carga una skill pedagógica completa: patrones reconocibles, hipótesis alternativas, técnicas, precauciones y criterios de evaluación. Cargala antes de interpretar eventos de su área.",
        "input_schema": _schema({"skill_id": _STR}),
    },
    {
        "name": "search_pedagogy_knowledge",
        "description": "CONOCIMIENTO. Busca fichas de la base pedagógica. Cada ficha indica su nivel de evidencia y el estado de verificación de sus fuentes.",
        "input_schema": _schema({"query": _STR}),
    },
    {
        "name": "select_practice_intervention",
        "description": "CONOCIMIENTO. Intervenciones del catálogo que aplican a un evento, ordenadas según el historial en este fragmento, con el motivo del orden.",
        "input_schema": _schema({"attempt_id": _INT, "event_id": _STR}),
    },
    # --- acciones ---
    {
        "name": "start_intervention",
        "description": "ACCIÓN. Registra la intervención elegida para que el próximo intento se evalúe contra su métrica objetivo. 'instruction' es la consigna tal como se la vas a decir al alumno (podés adaptar la del catálogo). Para confirmar una mejora cuando el evento ya no aparece en la toma nueva, registrala otra vez sobre el intento y el evento de origen.",
        "input_schema": _schema({"attempt_id": _INT, "event_id": _STR, "intervention_id": _STR, "instruction": _STR}),
    },
    {
        "name": "update_user_profile",
        "description": "ACCIÓN. Guarda memoria duradera del alumno: objetivos, indicaciones de su profesor humano, o preferencias (p. ej. que un recurso expresivo es intencional).",
        "input_schema": _schema(
            {
                "add_goals": {"type": "array", "items": _STR},
                "add_teacher_indications": {"type": "array", "items": _STR},
                "add_preferences": {"type": "array", "items": _STR},
            },
            [],
        ),
    },
    {
        "name": "save_session_progress",
        "description": "ACCIÓN. Guarda el objetivo de la sesión y/o una nota breve sobre lo trabajado y lo que conviene retomar.",
        "input_schema": _schema({"session_goal": _STR, "note": _STR}, []),
    },
]


class Toolbox:
    def __init__(self, db: Session, settings: Settings, lib: Library, session: m.PracticeSession):
        self.db, self.settings, self.lib, self.session = db, settings, lib, session
        self.trace: list[dict[str, Any]] = []
        self.skills_loaded: list[str] = []
        self.started_intervention_ids: list[int] = []
        self._analyses: dict[int, VocalAnalysis] = {}

    # ------------------------------------------------------------------ util

    def analysis(self, attempt_id: int) -> VocalAnalysis:
        if attempt_id not in self._analyses:
            a = load_analysis(self.settings, attempt_id) if self.db.get(m.Attempt, attempt_id) else None
            if a is None:
                raise ToolError(f"No existe un análisis para el intento {attempt_id}.")
            self._analyses[attempt_id] = a
        return self._analyses[attempt_id]

    def call(self, name: str, args: dict[str, Any]) -> tuple[str, bool]:
        """Ejecuta una herramienta por nombre. Devuelve (resultado JSON, es_error)."""
        fn: Optional[Callable[..., Any]] = getattr(self, name, None) if name in {t["name"] for t in TOOL_SPECS} else None
        try:
            if fn is None:
                raise ToolError(f"Herramienta desconocida: {name}")
            result, is_error = fn(**(args or {})), False
        except ToolError as e:
            result, is_error = {"error": str(e)}, True
        except TypeError as e:
            result, is_error = {"error": f"Argumentos inválidos para {name}: {e}"}, True
        self.trace.append({"tool": name, "args": args, "error": is_error})
        return json.dumps(result, ensure_ascii=False, default=str), is_error

    def _fragment_history(self, fragment_id: int) -> list[m.Intervention]:
        return list(self.db.execute(select(m.Intervention).where(m.Intervention.fragment_id == fragment_id).order_by(m.Intervention.id)).scalars())

    # ------------------------------------------------------- datos objetivos

    def get_user_profile(self) -> dict[str, Any]:
        p = m.get_profile(self.db)
        return {"name": p.name, "goals": p.goals, "teacher_indications": p.teacher_indications, "preferences": p.preferences.get("notes", [])}

    def get_song_context(self) -> dict[str, Any]:
        s = self.session
        return {
            "song": {"id": s.song.id, "title": s.song.title, "has_youtube": bool(s.song.video_id)},
            "session_goal": s.goal,
            "session_notes": s.notes,
            "fragments": [
                {
                    "id": f.id,
                    "label": f.label,
                    "start_s": f.start_s,
                    "end_s": f.end_s,
                    "reference": {"available": True, "source": f.reference.source, "notes": len(f.reference.notes)} if f.reference else {"available": False},
                }
                for f in s.song.fragments
            ],
            "note": "Sin referencia no se puede comprobar la afinación respecto de la composición; sí estabilidad, deriva y consistencia entre intentos.",
        }

    def get_session_history(self, scope: str = "session", limit: int = 12) -> dict[str, Any]:
        q = select(m.Attempt).join(m.PracticeSession, m.Attempt.session_id == m.PracticeSession.id).order_by(m.Attempt.id.desc())
        iq = select(m.Intervention).join(m.PracticeSession, m.Intervention.session_id == m.PracticeSession.id).order_by(m.Intervention.id.desc())
        if scope == "session":
            q, iq = q.where(m.Attempt.session_id == self.session.id), iq.where(m.Intervention.session_id == self.session.id)
        elif scope == "song":
            q, iq = q.where(m.PracticeSession.song_id == self.session.song_id), iq.where(m.PracticeSession.song_id == self.session.song_id)
        keys = ["mean_abs_cents", "mean_signed_cents", "pct_within_25_cents", "ending_mean_drift_cents", "sustained_stability_cents", "n_notes"]
        attempts = [
            {
                "attempt_id": a.id,
                "session_id": a.session_id,
                "date": a.created_at.isoformat(timespec="minutes"),
                "fragment": a.fragment.label,
                "quality": a.quality,
                "has_reference": a.has_reference,
                "summary": {k: a.summary.get(k) for k in keys if a.summary.get(k) is not None},
                "events": a.event_counts,
            }
            for a in self.db.execute(q.limit(limit)).scalars()
        ]
        interventions = [
            {
                "intervention_id": i.id,
                "session_id": i.session_id,
                "catalog_id": i.catalog_id,
                "skill": i.skill_id,
                "event": i.event_type,
                "where": i.where,
                "instruction": i.instruction,
                "status": i.status,
                "verdict": i.verdict,
                "result": (i.result or {}).get("reason", ""),
                "source_attempt_id": i.source_attempt_id,
                "evaluated_attempt_id": i.evaluated_attempt_id,
            }
            for i in self.db.execute(iq.limit(limit)).scalars()
        ]
        return {"scope": scope, "attempts_newest_first": attempts, "interventions_newest_first": interventions}

    def get_audio_analysis(self, attempt_id: int) -> dict[str, Any]:
        return self.analysis(attempt_id).llm_overview()

    def get_phrase_analysis(self, attempt_id: int, phrase_id: str) -> dict[str, Any]:
        a = self.analysis(attempt_id)
        p = next((p for p in a.phrases if p.id == phrase_id), None)
        if p is None:
            raise ToolError(f"La frase {phrase_id} no existe. Frases: {[x.id for x in a.phrases]}")
        notes = [a.note(i).model_dump(exclude_none=True, exclude={"phrase_id", "index"}) for i in p.note_ids]
        return {"phrase": p.model_dump(exclude_none=True), "notes": notes}

    def get_note_detail(self, attempt_id: int, note_id: str) -> dict[str, Any]:
        a = self.analysis(attempt_id)
        n = a.note(note_id)
        if n is None:
            raise ToolError(f"La nota {note_id} no existe en el intento {attempt_id}.")
        series = note_series(a, note_id)
        return {
            "note": n.model_dump(exclude_none=True),
            "series": series.model_dump() if series else None,
            "events": [e.model_dump(exclude_none=True) for e in a.events if e.note_id == note_id],
        }

    def compare_attempts(self, before_attempt_id: int, after_attempt_id: int) -> dict[str, Any]:
        a, b = self.db.get(m.Attempt, before_attempt_id), self.db.get(m.Attempt, after_attempt_id)
        if a is None or b is None:
            raise ToolError("Alguno de los intentos no existe.")
        if a.fragment_id != b.fragment_id:
            raise ToolError("Los intentos son de fragmentos distintos: no son comparables nota a nota.")
        return compare_attempts(self.analysis(before_attempt_id), self.analysis(after_attempt_id)).model_dump(exclude_none=True)

    def evaluate_intervention_result(self, intervention_id: int, attempt_id: int) -> dict[str, Any]:
        iv = self.db.get(m.Intervention, intervention_id)
        if iv is None:
            raise ToolError(f"No existe la intervención {intervention_id}.")
        if iv.status == "evaluated" and iv.evaluated_attempt_id == attempt_id:
            return iv.result
        attempt = self.db.get(m.Attempt, attempt_id)
        if attempt is None or attempt.fragment_id != iv.fragment_id:
            raise ToolError("El intento no corresponde al fragmento de la intervención.")
        if attempt_id <= iv.source_attempt_id:
            raise ToolError("El intento a evaluar debe ser posterior al intento de origen de la intervención.")
        ev = evaluate_target(Target(**iv.target), self.analysis(iv.source_attempt_id), self.analysis(attempt_id))
        result = ev.model_dump(exclude_none=True)
        result.update(intervention_id=iv.id, catalog_id=iv.catalog_id, instruction=iv.instruction, before_attempt_id=iv.source_attempt_id, after_attempt_id=attempt_id)
        iv.status, iv.verdict, iv.result, iv.evaluated_attempt_id = "evaluated", ev.verdict, result, attempt_id
        self.db.commit()
        return result

    def get_progress(self, this_song_only: bool = False) -> dict[str, Any]:
        return compute_progress(self.db, self.session.song_id if this_song_only else None, self.lib)

    # ---------------------------------------------------------- conocimiento

    def load_pedagogy_skill(self, skill_id: str) -> dict[str, Any]:
        s = self.lib.skills.get(skill_id)
        if s is None:
            raise ToolError(f"No existe la skill '{skill_id}'. Disponibles: {list(self.lib.skills)}")
        if skill_id not in self.skills_loaded:
            self.skills_loaded.append(skill_id)
        return {
            "id": s.id,
            "name": s.name,
            "required_metrics": s.required_metrics,
            "content": s.body,
            "interventions": [{"id": i.id, "title": i.title, "addresses": i.addresses, "measures": i.target.metric} for i in s.interventions],
        }

    def search_pedagogy_knowledge(self, query: str) -> dict[str, Any]:
        results = self.lib.search(query)
        return {"results": results} if results else {"results": [], "note": "No hay fichas sobre eso. No inventes una fuente: decí que es criterio general o que no hay respaldo cargado."}

    def select_practice_intervention(self, attempt_id: int, event_id: str) -> dict[str, Any]:
        a = self.analysis(attempt_id)
        ev = next((e for e in a.events if e.id == event_id), None)
        if ev is None:
            raise ToolError(f"El evento {event_id} no existe en el intento {attempt_id}.")
        attempt = self.db.get(m.Attempt, attempt_id)
        cands = rank_candidates(self.lib, a, ev, self._fragment_history(attempt.fragment_id))
        out: dict[str, Any] = {"event": ev.model_dump(exclude_none=True), "candidates": cands}
        if not cands:
            out["note"] = "El catálogo no tiene intervenciones para este tipo de evento. Podés conversar sobre la observación sin registrar una intervención."
        if ev.possibly_expressive:
            out["warning"] = "Este patrón puede ser un recurso expresivo: confirmá la intención del alumno antes de intervenir."
        if ev.confidence < 0.5:
            out["warning"] = "Evento de baja confianza: no debería usarse para corregir."
        return out

    # --------------------------------------------------------------- acciones

    def start_intervention(self, attempt_id: int, event_id: str, intervention_id: str, instruction: str) -> dict[str, Any]:
        a = self.analysis(attempt_id)
        ev = next((e for e in a.events if e.id == event_id), None)
        iv = self.lib.interventions.get(intervention_id)
        if ev is None or iv is None:
            raise ToolError("Evento o intervención inexistente. Usá select_practice_intervention para ver las opciones válidas.")
        if ev.type not in iv.addresses:
            raise ToolError(f"'{intervention_id}' no aplica a eventos de tipo {ev.type}.")
        target = build_target(iv, a, ev)
        if target is None:
            raise ToolError("No se pudo ligar el objetivo de medición a una nota o frase de este intento.")
        attempt = self.db.get(m.Attempt, attempt_id)
        for old in self.db.execute(select(m.Intervention).where(m.Intervention.session_id == self.session.id, m.Intervention.status == "active")).scalars():
            old.status = "abandoned"
        key, label = where_key(a, ev)
        row = m.Intervention(
            session_id=self.session.id,
            fragment_id=attempt.fragment_id,
            source_attempt_id=attempt_id,
            skill_id=iv.skill_id,
            catalog_id=iv.id,
            event_type=ev.type,
            where=key,
            instruction=instruction.strip() or iv.instruction.format(where=label),
            target=target.model_dump(),
        )
        self.db.add(row)
        self.db.commit()
        self.started_intervention_ids.append(row.id)
        return {
            "intervention_id": row.id,
            "registered": True,
            "will_measure": {"metric": target.metric, "where": label, "goal": target.goal or "según la métrica"},
            "highlight": {"start_s": ev.start_s, "end_s": ev.end_s},
        }

    def update_user_profile(self, add_goals: Optional[list[str]] = None, add_teacher_indications: Optional[list[str]] = None, add_preferences: Optional[list[str]] = None) -> dict[str, Any]:
        p = m.get_profile(self.db)
        p.goals = list(dict.fromkeys([*p.goals, *(add_goals or [])]))
        p.teacher_indications = list(dict.fromkeys([*p.teacher_indications, *(add_teacher_indications or [])]))
        p.preferences = {**p.preferences, "notes": list(dict.fromkeys([*p.preferences.get("notes", []), *(add_preferences or [])]))}
        self.db.commit()
        return {"saved": True, **self.get_user_profile()}

    def save_session_progress(self, session_goal: str = "", note: str = "") -> dict[str, Any]:
        if session_goal:
            self.session.goal = session_goal
        if note:
            self.session.notes = (self.session.notes + "\n" + note).strip()
        self.db.commit()
        return {"saved": True, "session_goal": self.session.goal}
