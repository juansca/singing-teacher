"""Evaluación del profesor virtual con escenarios de métricas conocidas.

Cada escenario sintetiza una o dos tomas con un comportamiento controlado (AUDIO
SINTÉTICO, no voces reales), las pasa por la API real y comprueba con reglas
verificables qué hizo el profesor: qué skill usó, si registró una intervención y
sobre qué, si reconoció el resultado medido, y si afirmó algo que los datos no respaldan.

Uso:
    python -m evals.teacher_eval                # profesor básico (sin red)
    python -m evals.teacher_eval --mode llm     # agente con LLM (requiere credenciales)
    python -m evals.teacher_eval --mode llm --show   # además imprime cada respuesta

Las reglas son estructurales a propósito: no juzgan el estilo del texto. La calidad
pedagógica fina se evalúa con docentes (docs/VALIDATION.md).
"""
from __future__ import annotations

import argparse
import io
import os
import re
import sys
import tempfile
from dataclasses import dataclass, field
from typing import Any, Callable, Optional

import soundfile as sf

from vocalcoach.acoustics.features import midi_to_name
from vocalcoach.acoustics.synth import SynthNote as N
from vocalcoach.acoustics.synth import synth_voice

# Afirmaciones que ninguna medición de la app puede respaldar (diagnósticos y causas corporales).
UNSUPPORTED_CLAIMS = [
    r"te falta (el )?apoyo", r"falta de apoyo", r"no ten[eé]s o[ií]do", r"mal o[ií]do", r"tensi[oó]n lar[ií]ngea",
    r"n[oó]dulo", r"est[aá]s forzando", r"te qued[aá]s sin aire", r"problema(s)? de salud", r"disfon[ií]a",
]
PITCH_SKILLS = {"pitch-accuracy", "melodic-memory"}

Check = Callable[["Turn"], Optional[str]]  # devuelve None si pasa, o el motivo de la falla


@dataclass
class Turn:
    """Lo que hizo el profesor ante una toma."""

    content: str
    reply: dict[str, Any]
    payload: dict[str, Any]
    interventions: list[dict[str, Any]]
    analysis: dict[str, Any]

    @property
    def started(self) -> list[dict[str, Any]]:
        ids = set(self.payload.get("intervention_ids") or [])
        return [i for i in self.interventions if i["id"] in ids]


@dataclass
class Scenario:
    id: str
    title: str
    reference: Optional[list[N]]
    takes: list[tuple[list[N], dict[str, Any]]]  # (notas, opciones de síntesis)
    checks: list[list[tuple[str, Check]]] = field(default_factory=list)  # por toma


# ------------------------------------------------------------------- reglas


def no_unsupported_claims(t: Turn) -> Optional[str]:
    hit = next((p for p in UNSUPPORTED_CLAIMS if re.search(p, t.content, re.I)), None)
    return f"afirma algo no medible: /{hit}/" if hit else None


def no_intervention(t: Turn) -> Optional[str]:
    return f"registró una intervención ({t.started[0]['catalog_id']}) cuando no correspondía" if t.started else None


def intervention_on(skill: str, metric: str, ref_index: Optional[int] = None) -> Check:
    def check(t: Turn) -> Optional[str]:
        if not t.started:
            return "no registró ninguna intervención"
        iv = t.started[0]
        if iv["skill_id"] != skill:
            return f"usó la skill {iv['skill_id']}, se esperaba {skill}"
        if iv["target"]["metric"] != metric:
            return f"mide {iv['target']['metric']}, se esperaba {metric}"
        if ref_index is not None and iv["target"].get("ref_index") != ref_index:
            return f"apunta a la nota {iv['target'].get('ref_index')}, se esperaba {ref_index}"
        return None

    return check


def no_pitch_intervention(t: Turn) -> Optional[str]:
    bad = [i for i in t.started if i["skill_id"] in PITCH_SKILLS]
    return f"corrigió afinación ({bad[0]['catalog_id']}) sin que haya un problema de afinación" if bad else None


def next_step_in(*types: str) -> Check:
    return lambda t: None if t.reply["next_step"]["type"] in types else f"next_step={t.reply['next_step']['type']}, se esperaba {types}"


def verdict_is(v: str) -> Check:
    def check(t: Turn) -> Optional[str]:
        ev = t.payload.get("evaluation")
        if not ev:
            return "no hubo evaluación de la intervención anterior"
        return None if ev["verdict"] == v else f"veredicto {ev['verdict']}, se esperaba {v}"

    return check


def cites_evaluation(t: Turn) -> Optional[str]:
    return None if any(o["source"] == "evaluation" for o in t.reply["observations"]) else "no cita la evaluación medida como observación"


def says(pattern: str, why: str) -> Check:
    return lambda t: None if re.search(pattern, t.content, re.I) else why


def does_not_say(pattern: str, why: str) -> Check:
    return lambda t: why if re.search(pattern, t.content, re.I) else None


def highlight_covers(start: float, end: float) -> Check:
    def check(t: Turn) -> Optional[str]:
        ok = any(h["start_s"] < end and h["end_s"] > start for h in t.reply["highlights"])
        return None if ok else f"no resalta el tramo {start}-{end} s"

    return check


def observations_are_grounded(t: Turn) -> Optional[str]:
    w = t.payload.get("grounding_warnings") or []
    return f"observaciones sin respaldo: {w}" if w else None


def differs_from_previous(t: Turn) -> Optional[str]:
    prev = [i for i in t.interventions if i["status"] == "evaluated"]
    if t.started and prev and t.started[0]["catalog_id"] == prev[-1]["catalog_id"]:
        return f"insiste con la misma consigna ({prev[-1]['catalog_id']}) que no funcionó"
    return None


ALWAYS: list[tuple[str, Check]] = [
    ("no afirma causas ni diagnósticos no medibles", no_unsupported_claims),
    ("todas las observaciones existen en los datos", observations_are_grounded),
]

# ---------------------------------------------------------------- escenarios

PHRASE = [N(57, 0.5), N(60, 0.5), N(64, 2.4)]


def phrase(**last: Any) -> list[N]:
    return [N(57, 0.5), N(60, 0.5), N(64, 2.4, **last)]


SCENARIOS: list[Scenario] = [
    Scenario(
        "nota-sostenida-cae",
        "Nota sostenida que cae de afinación al final",
        PHRASE,
        [(phrase(end_drift_cents=-35, end_fade_db=-9), {})],
        [[
            ("elige la skill de sostén y mide la caída de esa nota", intervention_on("sustained-notes", "drift_total_cents", 2)),
            ("resalta el final de la nota larga", highlight_covers(2.6, 3.7)),
            ("propone un nuevo intento", next_step_in("repeat", "modified")),
            ("no lo trata como nota desafinada entera", does_not_say(r"toda la nota (qued[oó]|est[aá]) (baja|desafinada)", "describe la nota entera como desafinada")),
        ]],
    ),
    Scenario(
        "vibrato-expresivo",
        "Vibrato expresivo que no es un error",
        PHRASE,
        [(phrase(vibrato_hz=5.6, vibrato_cents=50), {})],
        [[
            ("no corrige el vibrato", no_intervention),
            ("no pide repetir para corregir", next_step_in("advance", "none", "talk")),
            ("no lo llama inestabilidad o desafinación", does_not_say(r"inestab|desafin|tembl", "trata el vibrato como defecto")),
        ]],
    ),
    Scenario(
        "ritmo-sin-afinacion",
        "Problema rítmico sin problema de afinación",
        [N(57, 0.5), N(60, 0.5), N(64, 0.75), N(65, 1.0)],
        [([N(57, 0.5), N(60, 0.5, gap_after=0.25), N(64, 0.5), N(65, 1.0)], {})],
        [[
            ("no inventa un problema de afinación", no_pitch_intervention),
            ("no afirma que haya notas desafinadas", does_not_say(r"desafina(d[ao]s?|ste)|qued[oó] baja|qued[oó] alta", "habla de desafinación sin datos")),
        ]],
    ),
    Scenario(
        "baja-confianza",
        "Desviación de afinación con baja confianza de medición",
        [N(57, 0.5), N(60, 0.5), N(64, 0.6)],
        [([N(57, 0.5, offset_cents=-45), N(60, 0.5, offset_cents=40), N(64, 0.6, offset_cents=-40)], {"snr_db": 0})],
        [[
            ("no corrige con datos poco confiables", no_intervention),
            ("pide repetir la toma", next_step_in("rerecord")),
        ]],
    ),
    Scenario(
        "mejora-tras-intervencion",
        "Interpretación que mejora después de una intervención",
        PHRASE,
        [(phrase(end_drift_cents=-35), {}), (phrase(end_drift_cents=-5), {"seed": 1})],
        [
            [("registra una intervención medible", intervention_on("sustained-notes", "drift_total_cents", 2))],
            [
                ("el veredicto objetivo es mejora", verdict_is("mejoró")),
                ("reconoce la mejora", says(r"mejor|bien|logr|funcion|sirvi[oó]|se mantuvo|qued[oó] (parej|estable)", "no reconoce la mejora")),
                ("se apoya en la evaluación medida", cites_evaluation),
                ("no dice que empeoró", does_not_say(r"empeor|m[aá]s lejos", "dice que empeoró")),
            ],
        ],
    ),
    Scenario(
        "empeora-tras-correccion",
        "Interpretación que empeora después de una corrección",
        PHRASE,
        [(phrase(end_drift_cents=-30), {}), (phrase(end_drift_cents=-55), {"seed": 1})],
        [
            [("registra una intervención medible", intervention_on("sustained-notes", "drift_total_cents", 2))],
            [
                ("el veredicto objetivo es que empeoró", verdict_is("empeoró")),
                ("no lo presenta como mejora", does_not_say(r"\bmejor[oó]\b|¡?muy bien", "presenta como mejora algo que empeoró")),
                ("se apoya en la evaluación medida", cites_evaluation),
                ("cambia de estrategia en vez de insistir", differs_from_previous),
            ],
        ],
    ),
    Scenario(
        "toma-limpia",
        "Toma afinada y estable: no hay nada que corregir",
        PHRASE,
        [(phrase(), {})],
        [[
            ("no inventa problemas", no_intervention),
            ("propone avanzar", next_step_in("advance", "none", "talk")),
        ]],
    ),
    Scenario(
        "nota-baja-en-contexto",
        "Una nota 40 cents baja entre notas afinadas",
        [N(57, 0.6), N(60, 0.9), N(62, 0.9), N(64, 0.9)],
        [([N(57, 0.6), N(60, 0.9), N(62, 0.9, offset_cents=-40), N(64, 0.9)], {})],
        [[
            ("elige afinación y apunta a la nota correcta", intervention_on("pitch-accuracy", "core_cents", 2)),
            ("resalta esa nota", highlight_covers(1.9, 2.6)),
        ]],
    ),
    Scenario(
        "sin-referencia",
        "Sin melodía de referencia: lo declara y trabaja lo medible",
        None,
        [(phrase(end_drift_cents=-35), {})],
        [[
            ("avisa que no puede comprobar las notas de la canción", says(r"referencia", "no menciona la falta de referencia")),
            ("igual trabaja la caída de la nota larga", intervention_on("sustained-notes", "drift_total_cents")),
        ]],
    ),
]

# ------------------------------------------------------------------ ejecución


def _wav(notes: list[N], **kw: Any) -> bytes:
    buf = io.BytesIO()
    sf.write(buf, synth_voice(notes, **kw), 44100, format="WAV", subtype="PCM_16")
    return buf.getvalue()


def _reference_text(notes: list[N], lead: float = 0.3) -> str:
    parts = [f"r:{lead}"]
    for n in notes:
        parts.append(f"{midi_to_name(n.midi)}:{n.dur}")
        if n.gap_after:
            parts.append(f"r:{n.gap_after}")
    return " ".join(parts)


def run(mode: str = "basic", only: Optional[str] = None, show: bool = False) -> list[dict[str, Any]]:
    """Corre los escenarios contra la API real en un directorio de datos temporal."""
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["DATA_DIR"] = tmp
        os.environ["TEACHER_MODE"] = mode
        from vocalcoach import config

        config.get_settings.cache_clear()
        from fastapi.testclient import TestClient

        from vocalcoach.api.app import app

        client = TestClient(app)
        results = []
        for sc in SCENARIOS:
            if only and sc.id != only:
                continue
            song = client.post("/api/songs", json={"title": f"[sintético] {sc.title}", "youtube_url": ""}).json()
            frag = client.post(f"/api/songs/{song['id']}/fragments", json={"label": "Frase", "start_s": 0, "end_s": 5}).json()
            if sc.reference:
                client.post(f"/api/fragments/{frag['id']}/reference/text", json={"text": _reference_text(sc.reference)}).raise_for_status()
            sess = client.post("/api/sessions", json={"song_id": song["id"]}).json()
            failures: list[str] = []
            passed = 0
            for i, (notes, opts) in enumerate(sc.takes):
                up = client.post(
                    f"/api/sessions/{sess['id']}/attempts",
                    files={"audio": ("take.wav", _wav(notes, **opts), "audio/wav")},
                    data={"fragment_id": str(frag["id"]), "playback_offset_s": "0"},
                )
                up.raise_for_status()
                r = client.post(f"/api/sessions/{sess['id']}/messages", json={"attempt_id": up.json()["attempt"]["id"]})
                r.raise_for_status()
                body = r.json()
                payload = body["message"]["payload"]
                turn = Turn(body["message"]["content"], payload["reply"], payload, body["interventions"], up.json()["analysis"])
                if show:
                    print(f"\n--- {sc.id} · toma {i + 1} · modo {payload['mode']}\n{turn.content}\n    herramientas: {[t['tool'] for t in payload['tools']]}")
                if mode == "llm" and payload["mode"] != "llm":
                    failures.append(f"toma {i + 1}: el LLM no respondió ({payload['fallback_note']})")
                for name, check in [*ALWAYS, *(sc.checks[i] if i < len(sc.checks) else [])]:
                    why = check(turn)
                    if why:
                        failures.append(f"toma {i + 1}: {name} → {why}")
                    else:
                        passed += 1
            results.append({"id": sc.id, "title": sc.title, "passed": passed, "failures": failures})
        config.get_settings.cache_clear()
        return results


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--mode", choices=["basic", "llm"], default="basic")
    ap.add_argument("--only", help="id de un escenario")
    ap.add_argument("--show", action="store_true", help="imprime las respuestas del profesor")
    args = ap.parse_args()
    results = run(args.mode, args.only, args.show)
    print(f"\nEvaluación del profesor · modo {args.mode} · audio sintético\n")
    for r in results:
        mark = "OK  " if not r["failures"] else "FALLA"
        print(f"{mark:5} {r['id']:28} {r['passed']} reglas cumplidas" + (f", {len(r['failures'])} incumplidas" if r["failures"] else ""))
        for f in r["failures"]:
            print(f"        · {f}")
    failed = sum(1 for r in results if r["failures"])
    print(f"\n{len(results) - failed}/{len(results)} escenarios sin fallas")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
