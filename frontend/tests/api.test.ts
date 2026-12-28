import assert from "node:assert/strict";
import { test } from "node:test";

import { API_URL, api, ApiError, errorDetail } from "../lib/api.ts";

test("errorDetail lee los errores de FastAPI", () => {
  assert.equal(errorDetail({ detail: "No reconozco ese enlace de YouTube." }, "x"), "No reconozco ese enlace de YouTube.");
  assert.equal(errorDetail({ detail: [{ msg: "Field required", loc: ["body", "title"] }, { msg: "Input should be greater than 0" }] }, "x"), "Field required · Input should be greater than 0");
  assert.equal(errorDetail(null, "Error 500 del servidor."), "Error 500 del servidor.");
  assert.equal(errorDetail({ detail: [] }, "fallback"), "fallback");
});

test("URL base por defecto y URL del audio de una toma", () => {
  assert.equal(API_URL, "http://localhost:8000");
  assert.equal(api.attemptAudioUrl(7), "http://localhost:8000/api/attempts/7/audio");
});

test("el cliente arma las peticiones según el contrato", async () => {
  const calls: { url: string; init?: RequestInit }[] = [];
  const original = globalThis.fetch;
  globalThis.fetch = (async (url: string, init?: RequestInit) => {
    calls.push({ url, init });
    if (url.endsWith("/reference")) return new Response(JSON.stringify({ detail: "Este fragmento no tiene melodía de referencia." }), { status: 404 });
    if (init?.method === "DELETE") return new Response(null, { status: 204 });
    return new Response("{}", { status: 200 });
  }) as typeof fetch;
  try {
    await api.createAttempt(3, 5, new Blob([new Uint8Array(4)], { type: "audio/wav" }), -1.9412);
    const form = calls[0].init?.body as FormData;
    assert.equal(calls[0].url, "http://localhost:8000/api/sessions/3/attempts");
    assert.equal(form.get("fragment_id"), "5");
    assert.equal(form.get("playback_offset_s"), "-1.941");
    assert.ok(form.get("audio") instanceof Blob);

    await api.createAttempt(3, 5, new Blob([]), null); // a capela: sin playback_offset_s
    assert.equal((calls[1].init?.body as FormData).has("playback_offset_s"), false);

    await api.requestFeedback(3, 9);
    assert.equal(calls[2].init?.body, JSON.stringify({ attempt_id: 9 }));
    await api.sendText(3, "hola");
    assert.equal(calls[3].init?.body, JSON.stringify({ text: "hola" }));

    await api.deleteAttempt(9, true);
    assert.equal(calls[4].url, "http://localhost:8000/api/attempts/9?audio_only=true");
    await api.compare(1, 2);
    assert.equal(calls[5].url, "http://localhost:8000/api/compare?before=1&after=2");
    await api.progress(null);
    assert.equal(calls[6].url, "http://localhost:8000/api/progress");
    await api.progress(4);
    assert.equal(calls[7].url, "http://localhost:8000/api/progress?song_id=4");

    assert.equal(await api.getReference(1), null, "404 de referencia = sin referencia");
    globalThis.fetch = (async () => new Response(JSON.stringify({ detail: "No existe la sesión 99" }), { status: 404 })) as typeof fetch;
    await assert.rejects(api.getSession(99), (e: unknown) => e instanceof ApiError && e.status === 404 && e.message === "No existe la sesión 99");
    globalThis.fetch = (async () => {
      throw new TypeError("fetch failed");
    }) as typeof fetch;
    await assert.rejects(api.health(), (e: unknown) => e instanceof ApiError && e.status === 0 && e.message.includes("No pude conectar"));
  } finally {
    globalThis.fetch = original;
  }
});
