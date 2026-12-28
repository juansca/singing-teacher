"""El agente con LLM, probado con un modelo simulado (sin red).

Verifica el ciclo de herramientas, el contexto que recibe el modelo, el control de
respaldo de las observaciones y el paso al profesor básico cuando el modelo falla.
"""
from __future__ import annotations

import json
from types import SimpleNamespace as NS

from test_api_flow import setup_song, take, upload

from vocalcoach.agent.llm import TeacherUnavailable
from vocalcoach.agent.reply import reply_schema
from vocalcoach.agent.teacher import Trigger, build_system_prompt, teacher_respond
from vocalcoach.agent.toolbox import TOOL_SPECS
from vocalcoach.pedagogy.library import get_library
from vocalcoach.storage import db as m


def tool_use(id_, name, **args):
    return NS(type="tool_use", id=id_, name=name, input=args)


def final(**reply):
    base = dict(message="", highlights=[], observations=[], hypotheses=[], principle="", next_step={"type": "none", "instruction": "", "will_measure": ""}, skills_used=[])
    return NS(stop_reason="end_turn", content=[NS(type="thinking", thinking=""), NS(type="text", text=json.dumps({**base, **reply}))])


class FakeLLM:
    """Devuelve respuestas guionadas y guarda lo que el agente le envió."""

    def __init__(self, script):
        self.script, self.calls = list(script), []

    def create(self, **kw):
        self.calls.append({**kw, "messages": list(kw["messages"])})  # copia: el agente sigue agregando a su lista
        step = self.script.pop(0)
        if isinstance(step, Exception):
            raise step
        return step


def open_session(settings, session_id):
    db = m.get_sessionmaker(settings.database_url)()
    return db, db.get(m.PracticeSession, session_id)


def test_ciclo_de_herramientas_y_respaldo(client, settings):
    _, frag, sess = setup_song(client)
    attempt_id = upload(client, sess, frag, take(drift=-35))["attempt"]["id"]
    llm = FakeLLM(
        [
            NS(stop_reason="tool_use", content=[
                NS(type="thinking", thinking=""),
                tool_use("t1", "load_pedagogy_skill", skill_id="sustained-notes"),
                tool_use("t2", "select_practice_intervention", attempt_id=attempt_id, event_id="e1"),
                tool_use("t3", "get_note_detail", attempt_id=attempt_id, note_id="n99"),  # no existe: debe volver como error
            ]),
            NS(stop_reason="tool_use", content=[tool_use("t4", "start_intervention", attempt_id=attempt_id, event_id="e1", intervention_id="sostener-mas-suave", instruction="Sostenela más suave.")]),
            final(
                message="El final de la nota larga bajó unos 30 cents. Sostenela más suave.",
                highlights=[{"attempt_id": attempt_id, "start_s": 3.0, "end_s": 3.4, "label": "final"}, {"attempt_id": attempt_id, "start_s": 50, "end_s": 60, "label": "fuera de rango"}],
                observations=[
                    {"source": "e1", "attempt_id": attempt_id, "statement": "La nota bajó al final."},
                    {"source": "e42", "attempt_id": attempt_id, "statement": "Las notas agudas quedaron altas."},  # inventada
                ],
                next_step={"type": "repeat", "instruction": "Sostenela más suave.", "will_measure": "la caída"},
            ),
        ]
    )
    db, session = open_session(settings, sess["id"])
    msg = teacher_respond(db, settings, session, Trigger("attempt", attempt_id), llm=llm)

    # contexto: prompt con el índice de skills, herramientas, esquema de salida y el análisis en nivel resumen
    first = llm.calls[0]
    assert "sustained-notes" in first["system"] and first["tools"] is TOOL_SPECS and first["output_schema"] == reply_schema()
    context = first["messages"][0]["content"]
    assert f'attempt_id="{attempt_id}"' in context and '"end_drift"' in context and "contour" not in context

    # los resultados de herramientas vuelven en un solo mensaje, con ids y errores marcados
    results = llm.calls[1]["messages"][-1]["content"]
    assert [r["tool_use_id"] for r in results] == ["t1", "t2", "t3"]
    assert [r["is_error"] for r in results] == [False, False, True]
    assert "sostener-mas-suave" in results[1]["content"]
    assert llm.calls[1]["messages"][-2]["role"] == "assistant"  # el turno del asistente se reenvía tal cual

    p = msg.payload
    assert p["mode"] == "llm" and p["reply"]["skills_used"] == ["sustained-notes"]
    assert [o["source"] for o in p["reply"]["observations"]] == ["e1"]  # la inventada se descartó
    assert len(p["reply"]["highlights"]) == 1 and len(p["grounding_warnings"]) == 2
    active = [i for i in session.interventions if i.status == "active"]
    assert len(active) == 1 and active[0].target["ref_index"] == 2 and p["intervention_ids"] == [active[0].id]
    db.close()


def test_el_segundo_intento_llega_con_la_evaluacion(client, settings):
    _, frag, sess = setup_song(client)
    a1 = upload(client, sess, frag, take(drift=-35))["attempt"]["id"]
    client.post(f"/api/sessions/{sess['id']}/messages", json={"attempt_id": a1})  # el profesor básico registra la intervención
    a2 = upload(client, sess, frag, take(drift=-5))["attempt"]["id"]
    llm = FakeLLM([final(message="Mejoró.", observations=[{"source": "evaluation", "attempt_id": a2, "statement": "La caída pasó de -29 a -4."}])])
    db, session = open_session(settings, sess["id"])
    msg = teacher_respond(db, settings, session, Trigger("attempt", a2), llm=llm)
    context = llm.calls[0]["messages"][0]["content"]
    assert "<evaluacion_de_la_intervencion_activa>" in context and '"verdict": "mejoró"' in context
    assert "<conversacion_previa>" in context and "Profesor:" in context
    assert msg.payload["evaluation"]["verdict"] == "mejoró" and not msg.payload["grounding_warnings"]
    db.close()


def test_si_el_modelo_falla_responde_el_profesor_basico(client, settings):
    _, frag, sess = setup_song(client)
    attempt_id = upload(client, sess, frag, take(drift=-35))["attempt"]["id"]
    for failure in (TeacherUnavailable("sin conexión"), NS(stop_reason="refusal", content=[]), NS(stop_reason="end_turn", content=[NS(type="text", text="no es json")])):
        db, session = open_session(settings, sess["id"])
        msg = teacher_respond(db, settings, session, Trigger("attempt", attempt_id), llm=FakeLLM([failure]))
        assert msg.payload["mode"] == "basic" and "modo básico" in msg.payload["fallback_note"]
        assert "bajó" in msg.content
        db.close()


def test_limite_de_rondas(client, settings, monkeypatch):
    _, frag, sess = setup_song(client)
    attempt_id = upload(client, sess, frag, take())["attempt"]["id"]
    monkeypatch.setattr(settings, "llm_max_tool_rounds", 3)
    loop = [NS(stop_reason="tool_use", content=[tool_use(f"t{i}", "get_user_profile")]) for i in range(5)]
    db, session = open_session(settings, sess["id"])
    msg = teacher_respond(db, settings, session, Trigger("attempt", attempt_id), llm=FakeLLM(loop))
    assert msg.payload["mode"] == "basic" and "rondas" in msg.payload["fallback_note"]
    db.close()


def test_herramientas_y_prompt_son_coherentes(settings):
    lib = get_library(settings.skills_dir, settings.knowledge_dir)
    from vocalcoach.agent.toolbox import Toolbox

    for spec in TOOL_SPECS:
        assert callable(getattr(Toolbox, spec["name"])), spec["name"]
        assert spec["input_schema"]["additionalProperties"] is False
        assert spec["description"].split(".")[0] in ("DATOS", "CONOCIMIENTO", "ACCIÓN")
    prompt = build_system_prompt(lib)
    for skill_id in lib.skills:
        assert f"`{skill_id}`" in prompt


def test_evaluacion_del_profesor_basico_pasa_todos_los_escenarios():
    from evals.teacher_eval import run

    results = run("basic")
    assert len(results) >= 9
    assert not [f for r in results for f in r["failures"]]


def test_modo_voz_respuestas_cortas_y_menos_razonamiento_al_conversar(client, settings):
    _, frag, sess = setup_song(client)
    attempt_id = upload(client, sess, frag, take(drift=-35))["attempt"]["id"]
    llm = FakeLLM([final(message="Dale, grabá cuando quieras."), final(message="Bajó al final.")])
    db, session = open_session(settings, sess["id"])
    teacher_respond(db, settings, session, Trigger("message", text="hoy quiero trabajar los finales", spoken=True), llm=llm)
    teacher_respond(db, settings, session, Trigger("attempt", attempt_id), llm=llm)
    chat, analysis = llm.calls
    assert chat["effort"] == settings.llm_effort_chat == "low" and analysis["effort"] == settings.llm_effort == "high"
    assert "<modo_voz>" in chat["messages"][0]["content"] and "una o dos oraciones" in chat["messages"][0]["content"]
    assert "<modo_voz>" not in analysis["messages"][0]["content"]
    db.close()
    r = client.post(f"/api/sessions/{sess['id']}/messages", json={"text": "hola", "spoken": True})
    assert r.status_code == 200
