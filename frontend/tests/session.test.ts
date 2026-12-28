import assert from "node:assert/strict";
import { test } from "node:test";

import { activeIntervention, feedbackFor, highlightsFor, orderMessages, takeNumber } from "../lib/session.ts";
import type { AttemptOut, Intervention, Message } from "../lib/types.ts";
import { pickSpanishVoice, splitForSpeech } from "../lib/voice.ts";

const msg = (id: number, role: string, created_at: string, attempt_id: number | null = null, highlights: unknown[] = []): Message =>
  ({ id, session_id: 1, role, content: `m${id}`, attempt_id, payload: role === "teacher" ? { reply: { highlights } } : {}, created_at }) as unknown as Message;

test("orderMessages pone la pregunta del alumno antes de la respuesta con igual marca de tiempo", () => {
  const raw = [
    msg(1, "event", "2026-11-15T23:01:28.1", 1),
    msg(2, "teacher", "2026-11-15T23:01:28.5", 1),
    msg(5, "teacher", "2026-11-15T23:02:00.0"),
    msg(6, "user", "2026-11-15T23:02:00.0"),
    msg(7, "event", "2026-11-15T23:03:00.0", 2),
  ];
  assert.deepEqual(orderMessages(raw).map((m) => m.id), [1, 2, 6, 5, 7]);
  assert.deepEqual(raw.map((m) => m.id), [1, 2, 5, 6, 7], "no modifica el arreglo original");
});

test("highlightsFor junta los resaltados de una toma sin duplicados", () => {
  const h = { attempt_id: 1, start_s: 0.8, end_s: 1.25, label: "C4" };
  const messages = [msg(1, "teacher", "a", 1, [h]), msg(2, "teacher", "b", 2, [h, { ...h, attempt_id: 2 }]), msg(3, "user", "c")];
  assert.equal(highlightsFor(messages, 1).length, 1);
  assert.equal(highlightsFor(messages, 2).length, 1);
  assert.equal(highlightsFor(messages, 3).length, 0);
});

test("feedbackFor, takeNumber y activeIntervention", () => {
  const messages = [msg(1, "event", "a", 1), msg(2, "teacher", "b", 1), msg(3, "teacher", "c", 1), msg(4, "teacher", "d")];
  assert.equal(feedbackFor(messages, 1)?.id, 3);
  assert.equal(feedbackFor(messages, 9), null);
  const attempts = [{ id: 4 }, { id: 7 }] as AttemptOut[];
  assert.equal(takeNumber(attempts, 7), 2);
  assert.equal(takeNumber(attempts, 5), 0);
  const ivs = [{ id: 1, status: "evaluated" }, { id: 2, status: "active" }, { id: 3, status: "abandoned" }] as Intervention[];
  assert.equal(activeIntervention(ivs)?.id, 2);
  assert.equal(activeIntervention([]), null);
});

test("voz: partir el texto en frases y elegir una voz en español", () => {
  assert.deepEqual(splitForSpeech("Hola. ¿Cómo estás? Bien."), ["Hola. ¿Cómo estás? Bien."]);
  const long = splitForSpeech(`${"a".repeat(150)}. ${"b".repeat(150)}. c.`);
  assert.equal(long.length, 2);
  assert.deepEqual(splitForSpeech("   "), []);
  const voices = [{ lang: "en-US" }, { lang: "es_ES" }, { lang: "es-MX" }];
  assert.equal(pickSpanishVoice(voices)?.lang, "es-MX");
  assert.equal(pickSpanishVoice([...voices, { lang: "es-AR" }])?.lang, "es-AR");
  assert.equal(pickSpanishVoice([{ lang: "en-GB" }]), null);
});
