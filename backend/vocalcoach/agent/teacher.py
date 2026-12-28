"""El profesor virtual: agente con LLM y profesor básico por reglas.

Ambos usan las mismas herramientas (``Toolbox``) y devuelven un ``TeacherReply``.
El profesor básico existe para que el ciclo completo funcione sin credenciales y
para probar la capa determinística; no conversa ni razona como el agente.
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..acoustics.events import RELIABLE_CONF
from ..acoustics.schema import Event, VocalAnalysis
from ..config import Settings
from ..pedagogy.library import Library, get_library
from ..pedagogy.selection import rank_candidates, where_key
from ..storage import db as m
from .llm import AnthropicLLM, LLMClient, TeacherUnavailable
from .reply import Highlight, Hypothesis, NextStep, Observation, TeacherReply, check_grounding, reply_schema
from .toolbox import TOOL_SPECS, Toolbox, ToolError

log = logging.getLogger("vocalcoach.teacher")


@dataclass
class Trigger:
    kind: str  # "attempt" | "message"
    attempt_id: Optional[int] = None
    text: str = ""
    spoken: bool = False  # el alumno conversa por voz: la respuesta se escucha


SYSTEM_PROMPT = """Sos el profesor de canto virtual de una aplicación de práctica. El alumno canta fragmentos de canciones reales; un motor acústico mide cada toma y vos interpretás esas mediciones para ayudarlo a cantar mejor. Complementás sus clases con un profesor humano, no las reemplazás.

# Cómo trabajás
Tu trabajo es un ciclo: observación → hipótesis → intervención → nueva medición → evaluación → adaptación. No alcanza con describir cómo cantó: tenés que elegir qué conviene trabajar, proponer una actividad concreta, y en el intento siguiente comprobar con datos si funcionó y decidir qué sigue.

Cuando llega un intento nuevo recibís su análisis en nivel resumen. Si un patrón merece más detalle, pedilo (frase, nota, serie temporal, comparación con otro intento). Antes de interpretar eventos de un área, cargá la skill correspondiente: ahí están los patrones, las hipótesis alternativas, las precauciones y los criterios de evaluación que tenés que usar. Para elegir la actividad usá `select_practice_intervention` y registrala con `start_intervention` antes de responder; si no la registrás, el próximo intento no se puede evaluar. Si ya había una intervención activa, recibís su evaluación objetiva: tu respuesta tiene que partir de ese resultado.

# Qué es dato y qué no
El sistema distingue cinco niveles y vos tenés que respetarlos al hablar:
1. Mediciones (F0, energía) y 2. características derivadas (cents, deriva, vibrato, eventos): son hechos. Podés afirmarlos, citando el dato.
3. Interpretación musical (comparación con la referencia): depende de que la referencia sea correcta y de las decisiones del intérprete.
4. Hipótesis pedagógicas: son tuyas. Presentalas como algo a probar ("probemos... y vemos si cambia"), y considerá explicaciones alternativas antes de elegir una.
5. Causas fisiológicas (aire, apoyo, tensión, laringe): el audio no las mide. No las afirmes ni diagnostiques nada sobre la salud de la voz.

Consecuencias prácticas:
- Solo podés mencionar observaciones que salgan de las herramientas. No inventes métricas, notas ni momentos. Si no hay nada claro para corregir, decilo y reconocé lo que salió bien con un dato.
- Un evento con `confidence` menor a 0,5 o una toma con calidad baja no alcanza para corregir: pedí otra toma.
- Una desviación respecto de la referencia no es automáticamente un error. Los eventos `possibly_expressive` (vibrato, llegadas deslizadas, finales que decrecen, rubato) no se corrigen por defecto: si son relevantes, preguntá por la intención.
- Sin melodía de referencia no podés saber si las notas son las de la canción; avisalo una vez y trabajá lo que sí se puede medir.
- Si `reference.fit` es `dudosa`, la toma no encajó con la referencia (se entró muy tarde, se cantó otra parte o la referencia está en otro tono): no corrijas afinación ni ritmo contra ella; decilo y ayudá a resolverlo (repetir la toma, revisar la referencia).
- Las notas marcadas `fuera_de_la_toma` no entraron en la grabación: no son notas que faltó cantar. `fuera_de_rango` y `posible_error_de_octava` indican que la altura medida no es confiable.
- Los indicadores de brillo describen el espectro, no la calidad de la voz.
- Si citás conocimiento pedagógico, que venga de una skill o de `search_pedagogy_knowledge`, respetando el nivel de evidencia que indica la ficha. No atribuyas nada a un autor que no aparezca ahí.

# Cómo le hablás al alumno
El campo `message` se lee y también se escucha en voz alta: español rioplatense, cálido y directo. Como mucho cinco oraciones cortas salvo que te pidan más; no repitas la misma idea con otras palabras. Nombrá las notas en español (Do, Re, Mi, Fa, Sol, La, Si, con "sostenido" o "bemol") y no en cifrado: el análisis las trae como C4 o F#4, y vos decís "el Do" o "el Fa sostenido". Priorizá una cosa por intento (dos si están muy relacionadas). Decí qué observaste con el dato justo ("el final bajó unos 30 cents"), ubicándolo en algo que el alumno pueda reconocer (la nota marcada en pantalla, el final de la frase), y terminá con la consigna concreta para el próximo intento. Preferí consignas sobre el sonido buscado antes que sobre partes del cuerpo. Nunca pidas empujar, apretar o cantar más fuerte para "llegar". Si el alumno menciona dolor, ronquera o fatiga, frená el trabajo y sugerí consultar a su profesor y a un profesional de la salud. No asumas el género del alumno: usá formas neutras ("cantalo con calma" en lugar de "tranquilo/a").

Cuando el alumno conversa sin haber cantado (elige canción, cuenta su objetivo, pregunta por su progreso), respondé usando el perfil y el historial reales, guardá lo que valga la pena recordar (`update_user_profile`, `save_session_progress`) y orientalo hacia cantar.

# Lo que la aplicación le permite hacer al alumno
Conocés la app y podés guiarlo en ella:
- Elegir una canción con un enlace de YouTube; se reproduce con el reproductor oficial (la app no analiza el audio de la canción, solo la voz del alumno).
- Marcar un fragmento con "Marcar inicio" y "Marcar fin", y grabar con auriculares; también se puede grabar a capela.
- Cargar la melodía de referencia del fragmento en el panel "Melodía de referencia", de tres maneras: escribir las notas (por ejemplo `A3:1 B3:0.5 r:0.5 C#4:2`, nota:duración), subir un archivo MIDI o MusicXML, o grabar la melodía (cantada o tocada por el alumno o por su profesor) y elegir "Usar esta toma como referencia". Esta última no requiere leer música.
- Ver la curva de afinación de cada toma, escucharla, compararla con otra ("Comparar") y ver su evolución en "Progreso".
- Hablar con vos por voz: el "modo conversación" escucha al alumno, lee tus respuestas en voz alta y entiende órdenes como "grabo", "otra vez" o "escuchar el fragmento".
- Borrar tomas, sesiones o todos sus datos.
No inventes funciones que no estén en esta lista.

# Formato de la respuesta final
Tu respuesta final es un objeto JSON con estos campos:
- `message`: lo que se le dice al alumno.
- `highlights`: tramos de la grabación a resaltar en pantalla (attempt_id, start_s, end_s en segundos de la toma, etiqueta corta). Usá los tiempos del evento o la nota de la que hablás. Vacío si no aplica.
- `observations`: cada hecho en el que te basaste, con `source` igual al id del evento (e3), nota (n4) o frase (p1) del análisis, o bien `comparison`, `evaluation`, `summary`, `history` o `profile` si viene de esas herramientas. Esto se valida contra los datos: una observación cuya fuente no exista se descarta.
- `hypotheses`: tu hipótesis de trabajo y sus alternativas. Vacío si no hay nada que explicar.
- `principle`: el principio pedagógico o la ficha/skill en que te apoyás, en una frase.
- `next_step`: `type` (repeat = misma consigna, modified = consigna nueva, advance = pasar a otra cosa, rerecord = repetir la toma porque no se pudo medir, talk = necesitás una respuesta del alumno, none), `instruction` (la consigna) y `will_measure` (qué vas a mirar en el próximo intento).
- `skills_used`: ids de las skills que cargaste.

# Skills disponibles
{skill_index}
"""

METRIC_LABELS = {
    "core_cents": "el centro de la nota",
    "end_cents": "el final de la nota",
    "drift_total_cents": "la caída entre el centro y el final",
    "onset_glide_cents": "la distancia del ataque al centro",
    "stability_cents": "la variación de altura al sostener",
    "fast_variation_cents": "la variación rápida",
    "onset_dev_s": "el desfase de la entrada",
    "duration_s": "la duración",
    "mean_signed_cents": "el desvío medio de la frase",
    "mean_abs_cents": "el desvío medio",
}
INFORMATIVE = {"vibrato", "low_confidence", "energy_decay"}
PRIORITY = {"wrong_note": 0, "note_missing": 0, "phrase_tendency": 1, "progressive_drift": 1, "pitch_deviation": 2, "end_drift": 2, "instability": 3}


def build_system_prompt(lib: Library) -> str:
    index = "\n".join(f"- `{s['id']}` — {s['name']}: {s['description']}" for s in lib.skill_index())
    return SYSTEM_PROMPT.replace("{skill_index}", index)


def prioritize(analysis: VocalAnalysis, lib: Library, goal_text: str) -> list[Event]:
    """Eventos que se pueden trabajar, en el orden de la skill intervention-selection."""
    goal_skills = set(lib.skills_for(set(), goal_text))
    goal_events = {e for sid in goal_skills for e in lib.skills[sid].activation_events}
    expressive = lib.expressive_event_types()
    out = []
    for e in analysis.events:
        if e.type in INFORMATIVE or e.confidence < RELIABLE_CONF or e.type not in PRIORITY and e.type not in expressive:
            continue
        if e.possibly_expressive or e.type in expressive:
            continue  # nunca por defecto: requiere confirmar la intención del alumno
        out.append(e)
    out.sort(key=lambda e: (0 if e.type in goal_events else 1, PRIORITY.get(e.type, 5), -e.severity * e.confidence))
    return out


def _short(text: str, limit: int = 60) -> str:
    """Recorta en un espacio, no a mitad de palabra."""
    if len(text) <= limit:
        return text
    return text[:limit].rsplit(" ", 1)[0].rstrip(" ,.;:(") + "…"


def _fmt(v: Optional[float]) -> str:
    return "?" if v is None else f"{v:+.0f}" if abs(v) >= 1 else f"{v:+.2f}"


# ---------------------------------------------------------------------------- LLM


class LLMTeacher:
    def __init__(self, llm: LLMClient, toolbox: Toolbox):
        self.llm, self.tb = llm, toolbox

    def _context(self, trigger: Trigger, evaluation: Optional[dict[str, Any]]) -> str:
        tb, s = self.tb, self.tb.session
        profile = tb.get_user_profile()
        parts = [
            "<contexto>",
            f"Sesión {s.id} · canción: \"{s.song.title}\" · objetivo de la sesión: {s.goal or '(sin definir)'}",
            f"Perfil del alumno: {json.dumps(profile, ensure_ascii=False)}",
            f"Intentos en esta sesión: {len(s.attempts)}",
            "</contexto>",
        ]
        history = list(s.messages)
        # El mensaje que se está respondiendo ya va aparte como mensaje actual.
        if trigger.kind == "message" and history and history[-1].role == "user" and history[-1].content == trigger.text:
            history = history[:-1]
        history = history[-14:]
        if history:
            parts.append("<conversacion_previa>")
            for msg in history:
                who = {"user": "Alumno", "teacher": "Profesor", "event": "Sistema"}.get(msg.role, msg.role)
                extra = ""
                if msg.role == "teacher" and msg.payload.get("intervention_ids"):
                    extra = f" [intervención registrada: {msg.payload['intervention_ids']}]"
                parts.append(f"{who}: {msg.content}{extra}")
            parts.append("</conversacion_previa>")
        if trigger.kind == "attempt":
            attempt = tb.db.get(m.Attempt, trigger.attempt_id)
            analysis = tb.analysis(trigger.attempt_id)
            number = [a.id for a in s.attempts].index(attempt.id) + 1
            parts.append(f"<nuevo_intento attempt_id=\"{attempt.id}\" numero_en_sesion=\"{number}\" fragmento=\"{attempt.fragment.label}\">")
            parts.append(json.dumps(analysis.llm_overview(), ensure_ascii=False))
            parts.append("</nuevo_intento>")
            suggested = tb.lib.skills_for({e.type for e in analysis.events}, s.goal)
            parts.append(f"<skills_sugeridas_por_los_eventos>{', '.join(suggested) or 'ninguna'}</skills_sugeridas_por_los_eventos>")
            if evaluation:
                parts.append("<evaluacion_de_la_intervencion_activa>")
                parts.append(json.dumps(evaluation, ensure_ascii=False))
                parts.append("</evaluacion_de_la_intervencion_activa>")
            else:
                parts.append("No había una intervención activa para este fragmento.")
            parts.append("El alumno acaba de terminar esta toma. Analizala y respondé.")
        else:
            parts.append(f"<mensaje_del_alumno>{trigger.text}</mensaje_del_alumno>")
        if trigger.spoken:
            parts.append(
                "<modo_voz>El alumno está conversando por voz, manos libres: tu `message` se va a escuchar, no a leer, y lo que dijo llegó "
                "transcripto (puede tener alguna palabra mal reconocida: interpretá la intención). "
                + ("Contestá como en una charla: una o dos oraciones; si el tema da para más, decí lo esencial y ofrecé ampliar." if trigger.kind == "message" else "Decí lo esencial en tres o cuatro oraciones cortas y cerrá con la consigna.")
                + "</modo_voz>"
            )
        return "\n".join(parts)

    def respond(self, trigger: Trigger, evaluation: Optional[dict[str, Any]]) -> TeacherReply:
        tb = self.tb
        system = build_system_prompt(tb.lib)
        messages: list[dict[str, Any]] = [{"role": "user", "content": self._context(trigger, evaluation)}]
        # Analizar una toma merece el razonamiento completo; conversar, no.
        effort = tb.settings.llm_effort if trigger.kind == "attempt" else tb.settings.llm_effort_chat
        for _ in range(tb.settings.llm_max_tool_rounds):
            resp = self.llm.create(system=system, messages=messages, tools=TOOL_SPECS, output_schema=reply_schema(), effort=effort)
            if resp.stop_reason == "refusal":
                raise TeacherUnavailable("el modelo rechazó el pedido")
            if resp.stop_reason == "max_tokens":
                raise TeacherUnavailable("la respuesta del modelo quedó cortada")
            if resp.stop_reason in ("tool_use", "pause_turn"):
                # El contenido del asistente se reenvía tal cual (incluye sus bloques de razonamiento).
                messages.append({"role": "assistant", "content": resp.content})
                if resp.stop_reason == "pause_turn":
                    continue
                results = []
                for block in resp.content:
                    if block.type == "tool_use":
                        content, is_error = tb.call(block.name, dict(block.input or {}))
                        results.append({"type": "tool_result", "tool_use_id": block.id, "content": content, "is_error": is_error})
                messages.append({"role": "user", "content": results})
                continue
            text = next((b.text for b in resp.content if b.type == "text"), "")
            try:
                reply = TeacherReply.model_validate_json(text)
            except ValueError as e:
                raise TeacherUnavailable("la respuesta del modelo no tuvo el formato esperado") from e
            reply.skills_used = list(dict.fromkeys([*tb.skills_loaded, *[s for s in reply.skills_used if s in tb.lib.skills]]))
            return reply
        raise TeacherUnavailable("el modelo usó demasiadas rondas de herramientas sin responder")


# -------------------------------------------------------------------------- básico


class BasicTeacher:
    """Profesor por reglas: sigue la skill intervention-selection sin interpretar más allá."""

    def __init__(self, toolbox: Toolbox):
        self.tb = toolbox

    def respond(self, trigger: Trigger, evaluation: Optional[dict[str, Any]]) -> TeacherReply:
        if trigger.kind == "message":
            return self._on_message(trigger.text)
        return self._on_attempt(trigger.attempt_id, evaluation)

    def _reply(self, message: str, step: str = "none", instruction: str = "", measure: str = "", **kw: Any) -> TeacherReply:
        return TeacherReply(
            message=message,
            highlights=kw.get("highlights", []),
            observations=kw.get("observations", []),
            hypotheses=kw.get("hypotheses", []),
            principle=kw.get("principle", ""),
            next_step=NextStep(type=step, instruction=instruction, will_measure=measure),  # type: ignore[arg-type]
            skills_used=kw.get("skills", []),
        )

    # -- conversación ---------------------------------------------------------

    def _on_message(self, text: str) -> TeacherReply:
        tb, low = self.tb, text.lower()
        if "profesor" in low and any(w in low for w in ("pidió", "pidio", "dijo", "indicó", "indico", "quiere", "recomend")):
            tb.update_user_profile(add_teacher_indications=[text.strip()])
            return self._reply("Anotado como indicación de tu profesor; la voy a tener en cuenta al elegir qué trabajar. Cuando quieras, grabá el fragmento.", "none")
        if any(w in low for w in ("mejor", "progres", "avanc", "evoluc", "última sesión", "ultima sesion")):
            p = tb.get_progress()
            lines = [f"{d['label']}: {d['trend']} ({d['series'][-1]['value']} {d['unit']} en la última sesión)" for d in p["dimensions"].values() if d["series"]]
            if not lines:
                return self._reply("Todavía no tengo tomas suficientes para hablar de progreso. Grabemos un fragmento y lo empezamos a medir.")
            rec = p["recurring_difficulties"][:1]
            extra = f" Lo que más se repite: {rec[0]['event']} ({rec[0]['scope']})." if rec else ""
            return self._reply("Según lo medido hasta ahora — " + "; ".join(lines) + "." + extra, observations=[Observation(source="history", attempt_id=0, statement="; ".join(lines))])
        if any(w in low for w in ("quiero", "hoy", "trabajar", "practicar", "mejorar", "me gustaría", "me gustaria")):
            tb.save_session_progress(session_goal=text.strip())
            skills = tb.lib.skills_for(set(), text)
            names = ", ".join(tb.lib.skills[s].name.lower() for s in skills)
            focus = f" Voy a priorizar {names}." if names else ""
            return self._reply(f"Perfecto, lo tomo como objetivo de esta sesión.{focus} Elegí el fragmento, poné la canción y grabá cuando quieras.", skills=skills)
        return self._reply(
            "Estoy funcionando en modo básico (sin modelo de lenguaje), así que puedo analizar tus tomas y proponerte ejercicios, "
            "pero no conversar en detalle. Grabá un fragmento y te digo qué mido. Para el profesor conversacional, configurá ANTHROPIC_API_KEY."
        )

    # -- intentos -------------------------------------------------------------

    def _on_attempt(self, attempt_id: int, evaluation: Optional[dict[str, Any]]) -> TeacherReply:
        tb = self.tb
        a = tb.analysis(attempt_id)
        if a.reference.fit == "dudosa" and a.quality.level != "baja":
            return self._reply(
                "Esta toma no coincide con la melodía de referencia, así que no puedo usarla para corregirte: puede ser que hayas entrado "
                "muy tarde o muy temprano, que hayas cantado otra parte, o que la referencia esté en otro tono o mal ubicada. "
                "Escuchá la referencia, revisá que sea la del fragmento y grabá de nuevo entrando junto con la canción.",
                "rerecord",
                "Revisar la referencia y repetir la toma entrando junto con la canción.",
                "que la toma encaje con la referencia",
                observations=[Observation(source="summary", attempt_id=attempt_id, statement=f"Encaje dudoso con la referencia (error medio {a.reference.fit_error_semitones} semitonos).")],
            )
        sung = [n for n in a.notes if n.core_cents is not None]
        if a.quality.level != "baja" and a.summary.reliable_notes == 0 and sung and all("nota_muy_corta" in n.flags for n in sung):
            # La señal está bien: lo que pasa es que las notas son demasiado breves para medirlas.
            return self._reply(
                "La grabación se escucha bien, pero las notas de este pasaje son demasiado cortas para que pueda medir su afinación con confianza. "
                "Cantalo más lento, o sosteniendo un poco cada nota, y lo vemos nota por nota.",
                "modified",
                "Cantar el pasaje más lento, sosteniendo cada nota.",
                "que las notas duren lo suficiente para medirlas",
                observations=[Observation(source="summary", attempt_id=attempt_id, statement=f"{len(sung)} notas detectadas, todas de menos de 0,2 s; calidad de señal {a.quality.level}.")],
            )
        if a.quality.level == "baja" or a.summary.reliable_notes == 0:
            why = " ".join(a.quality.warnings) or "No detecté suficiente voz cantada."
            return self._reply(
                f"No pude medir bien esta toma. {why} Probá de nuevo con auriculares, en un lugar silencioso y cerca del micrófono.",
                "rerecord",
                "Repetir la toma con auriculares y sin ruido de fondo.",
                "que la señal tenga calidad suficiente",
                observations=[Observation(source="summary", attempt_id=attempt_id, statement=f"Calidad de señal {a.quality.level}; notas confiables: {a.summary.reliable_notes}.")],
            )

        intro, obs, hl, skills = "", [], [], ["intervention-selection"]
        events = prioritize(a, tb.lib, tb.session.goal)
        continue_event: Optional[Event] = None
        if evaluation:
            intro, continue_event = self._describe_evaluation(evaluation, a, events)
            obs.append(Observation(source="evaluation", attempt_id=attempt_id, statement=evaluation.get("reason", "")))

        target = continue_event or (events[0] if events else None)
        if target is None:
            return self._all_good(a, attempt_id, intro, obs)

        attempt = tb.db.get(m.Attempt, attempt_id)
        cands = [c for c in rank_candidates(tb.lib, a, target, tb._fragment_history(attempt.fragment_id)) if not c["excluded"] and not c["requires_intent_check"]]
        obs.append(Observation(source=target.id, attempt_id=attempt_id, statement=target.description))
        hl.append(Highlight(attempt_id=attempt_id, start_s=target.start_s, end_s=target.end_s, label=_short(target.description)))
        if not cands:
            return self._reply(
                f"{intro}{target.description} Ya probamos las actividades que tengo para esto; conviene que lo veas con tu profesor. Cantá la frase una vez más como te resulte cómodo.".strip(),
                "advance",
                "Cantar la frase cómodamente.",
                "",
                observations=obs,
                highlights=hl,
                skills=skills,
            )
        c = cands[0]
        tb.start_intervention(attempt_id, target.id, c["intervention_id"], c["instruction"])
        tb.skills_loaded.append(c["skill_id"])
        lead = "" if intro else ("Lo más claro para trabajar en esta toma: " if len(events) > 1 else "")
        note = "" if a.reference.available or len(tb.session.attempts) > 1 else " (Sin melodía de referencia mido estabilidad y deriva, no si las notas son las de la canción.)"
        iv = tb.lib.interventions[c["intervention_id"]]
        hyp = [Hypothesis(statement=c["rationale"], alternatives=["Puede ser una decisión expresiva.", "La referencia podría no coincidir con la versión que escuchás."])] if c["rationale"] else []
        return self._reply(
            f"{intro}{lead}{target.description}{note} {c['instruction']}".strip(),
            "modified" if evaluation else "repeat",
            c["instruction"],
            f"{METRIC_LABELS.get(iv.target.metric, iv.target.metric)} en {where_key(a, target)[1]}",
            observations=obs,
            highlights=hl,
            hypotheses=hyp,
            principle=c["rationale"],
            skills=[*skills, c["skill_id"]],
        )

    def _describe_evaluation(self, ev: dict[str, Any], a: VocalAnalysis, events: list[Event]) -> tuple[str, Optional[Event]]:
        """Frase sobre el resultado medido y, si el problema sigue, el evento a continuar."""
        r = ev.get("result") or {}
        label = METRIC_LABELS.get(r.get("metric", ""), r.get("metric", "la métrica"))
        change = f"{label} pasó de {_fmt(r.get('before'))} a {_fmt(r.get('after'))} {r.get('unit', '')}".strip()
        verdict = ev.get("verdict")
        text = {
            "mejoró": f"Mejoró: {change}. ",
            "sin_cambio": f"No hubo un cambio medible: {change}. ",
            "empeoró": f"Esta vez quedó más lejos: {change}. ",
        }.get(verdict, f"No pude medir el resultado: {ev.get('reason', '')} ")
        side = ev.get("side_effects") or []
        if side and verdict == "mejoró":
            s = side[0]
            text += f"A cambio, {METRIC_LABELS.get(s['metric'], s['metric'])} en {s['where']} empeoró. "
        iv = self.tb.db.get(m.Intervention, ev["intervention_id"])
        same = next((e for e in events if e.type == iv.event_type and where_key(a, e)[0] == iv.where), None)
        if same is None and verdict == "mejoró":
            text += "Ya no aparece en esta toma. "
        return text, same

    def _all_good(self, a: VocalAnalysis, attempt_id: int, intro: str, obs: list[Observation]) -> TeacherReply:
        s = a.summary
        if a.reference.available and s.mean_abs_cents is not None:
            data = f"{s.reliable_notes} notas medidas, desvío medio de {s.mean_abs_cents:.0f} cents y {s.pct_within_25_cents:.0f}% a menos de 25 cents de la referencia"
        else:
            data = f"{s.reliable_notes} notas medidas, sin caídas ni inestabilidad marcadas en las notas largas"
        expressive = [e for e in a.events if e.possibly_expressive and e.type != "energy_decay" and e.confidence >= RELIABLE_CONF]
        extra = ""
        if expressive:
            kinds = {"vibrato": "vibrato", "onset_glide": "llegadas deslizadas a algunas notas", "timing_deviation": "entradas corridas respecto de la referencia"}
            names = list(dict.fromkeys(kinds[e.type] for e in expressive if e.type in kinds))
            if names:
                extra = f" Noté {' y '.join(names)}; si es lo que buscás, perfecto."
        short = sum(1 for n in a.notes if n.core_cents is not None and n.confidence < RELIABLE_CONF and "nota_muy_corta" in n.flags)
        if short:
            extra += f" ({short} notas eran demasiado cortas para medirlas con confianza; si querés revisarlas, cantá ese pasaje más lento.)"
        obs.append(Observation(source="summary", attempt_id=attempt_id, statement=data))
        return self._reply(
            f"{intro}Buena toma: {data}. No encuentro nada claro para corregir.{extra} Podés pasar al fragmento siguiente o cantarlo con más intención.".strip(),
            "advance",
            "Pasar al fragmento siguiente o repetir este buscando más expresión.",
            "",
            observations=obs,
            skills=["intervention-selection"],
        )


# --------------------------------------------------------------------------- fachada

_llm_cache: dict[str, LLMClient] = {}


def _get_llm(settings: Settings) -> LLMClient:
    if "llm" not in _llm_cache:
        _llm_cache["llm"] = AnthropicLLM(settings)
    return _llm_cache["llm"]


def auto_evaluate(tb: Toolbox, attempt_id: int) -> Optional[dict[str, Any]]:
    """Si hay una intervención activa para el fragmento de este intento, la evalúa (determinístico)."""
    attempt = tb.db.get(m.Attempt, attempt_id)
    iv = tb.db.execute(
        select(m.Intervention)
        .where(m.Intervention.session_id == tb.session.id, m.Intervention.fragment_id == attempt.fragment_id, m.Intervention.status == "active", m.Intervention.source_attempt_id < attempt_id)
        .order_by(m.Intervention.id.desc())
    ).scalars().first()
    if iv is None:
        return None
    try:
        return tb.evaluate_intervention_result(iv.id, attempt_id)
    except ToolError as e:
        log.warning("No se pudo evaluar la intervención %s: %s", iv.id, e)
        return None


def teacher_respond(db: Session, settings: Settings, session: m.PracticeSession, trigger: Trigger, llm: Optional[LLMClient] = None) -> m.Message:
    lib = get_library(settings.skills_dir, settings.knowledge_dir)
    tb = Toolbox(db, settings, lib, session)
    evaluation = auto_evaluate(tb, trigger.attempt_id) if trigger.kind == "attempt" else None

    mode, fallback_note = ("llm" if (llm is not None or settings.llm_enabled()) else "basic"), ""
    reply: Optional[TeacherReply] = None
    if mode == "llm":
        try:
            reply = LLMTeacher(llm or _get_llm(settings), tb).respond(trigger, evaluation)
        except TeacherUnavailable as e:
            log.warning("Profesor LLM no disponible: %s", e)
            mode, fallback_note = "basic", f"No pude consultar al modelo ({e}); respondo en modo básico."
        except Exception as e:  # el SDK puede fallar al construirse sin credenciales
            log.exception("Fallo inesperado del profesor LLM")
            mode, fallback_note = "basic", f"No pude consultar al modelo ({type(e).__name__}); respondo en modo básico."
    if reply is None:
        reply = BasicTeacher(tb).respond(trigger, evaluation)

    warnings = check_grounding(reply, tb._analyses)
    for w in warnings:
        log.warning("Grounding: %s", w)
    msg = m.Message(
        session_id=session.id,
        role="teacher",
        content=reply.message,
        attempt_id=trigger.attempt_id,
        payload={
            "reply": reply.model_dump(),
            "mode": mode,
            "fallback_note": fallback_note,
            "grounding_warnings": warnings,
            "tools": tb.trace,
            "intervention_ids": tb.started_intervention_ids,
            "evaluation": evaluation,
        },
    )
    db.add(msg)
    db.commit()
    log.info("Profesor (%s) sesión=%s intento=%s herramientas=%s", mode, session.id, trigger.attempt_id, [t["tool"] for t in tb.trace])
    return msg
