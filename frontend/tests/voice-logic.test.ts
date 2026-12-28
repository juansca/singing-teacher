import assert from "node:assert/strict";
import { test } from "node:test";

import { listeningHint, matchCommand, normalizeUtterance } from "../lib/commands.ts";
import { convertNoteTokens, noteName, toLetterNotation } from "../lib/notation.ts";
import { playSentenceQueue } from "../lib/speechQueue.ts";
import { BARGE_IN_VAD, Endpointer, LISTEN_VAD, rmsToDb } from "../lib/vad.ts";

// ------------------------------------------------------------------ comandos

test("normalizeUtterance quita acentos, mayúsculas y puntuación", () => {
  assert.equal(normalizeUtterance("  ¡Pará, por favor!  "), "para por favor");
  assert.equal(normalizeUtterance("Poné la canción."), "pone la cancion");
});

test("comandos: se reconocen con muletillas y errores chicos de reconocimiento", () => {
  const cases: [string, string][] = [
    ["Grabo.", "record"],
    ["grabar", "record"],
    ["Dale, grabemos.", "record"],
    ["Bueno, vamos de nuevo", "record"],
    ["Otra vez.", "record"],
    ["De nuevo, por favor", "record"],
    ["Gravar", "record"],
    ["Quiero grabar ahora", "record"],
    ["Escuchar el fragmento", "play_fragment"],
    ["Poné la canción", "play_fragment"],
    ["A ver, quiero escuchar el fragmento", "play_fragment"],
    ["Escuchar mi toma", "play_take"],
    ["Quiero escuchar mi toma, profe", "play_take"],
    ["Pausa.", "pause"],
    ["Esperá un poco", "pause"],
    ["Silencio", "pause"],
    ["Basta.", "stop_talking"],
    ["Pará", "stop_talking"],
    ["Bueno, basta ya", "stop_talking"],
    ["Con la canción.", "play_fragment"], // «poné la canción» con la primera sílaba perdida
    ["El fragmento", "play_fragment"],
    ["Mi toma", "play_take"],
    ["Gasta.", "stop_talking"], // así transcribe a veces el reconocedor un «basta» suelto
    ["Gravo", "record"],
  ];
  for (const [said, expected] of cases) assert.equal(matchCommand(said), expected, said);
});

test("comandos: frases para el profesor que NO deben dispararlos", () => {
  const notCommands = [
    "Otra vez me fui de tono en el final",
    "De nuevo me pasó lo mismo con la nota larga",
    "No quiero grabar todavía",
    "¿Para qué sirve el vibrato?",
    "Para mí la segunda toma salió mejor",
    "Quiero trabajar las pausas de respiración",
    "Esperaba que saliera mejor",
    "Grabé la toma recién y me cansé",
    "¿Cómo hago para grabar mejor los finales de frase la próxima vez?",
    "En el silencio entre frases pierdo el aire",
    "Hoy quiero trabajar los finales de frase",
    "No puedo escuchar el fragmento porque no tengo auriculares",
    "Me basta con afinar la primera parte del estribillo",
    "Creo que sí",
    "Me gusta la canción",
    "La canción me queda alta",
    "No me gustó mi toma",
    "En mi toma anterior desafiné",
    "Gasta mucho aire esa frase",
    "",
  ];
  for (const said of notCommands) assert.equal(matchCommand(said), null, said);
});

test("listeningHint incluye el título y el vocabulario de las órdenes, sin pasarse de 200 caracteres", () => {
  assert.equal(listeningHint("Zamba para olvidar"), "Zamba para olvidar. Órdenes: grabo, grabemos, vamos de nuevo, otra vez, pausa, basta, pará.");
  assert.ok(listeningHint("").startsWith("Órdenes:"));
  assert.ok(listeningHint("x".repeat(500)).length <= 200);
});

// ----------------------------------------------------------------------- VAD

const FRAME_S = 1024 / 48000;
/** Alimenta `seconds` de audio a `db` y devuelve los eventos con su instante. */
function feed(ep: Endpointer, db: number, seconds: number, clock: { t: number }, events: [string, number][]) {
  for (let n = Math.round(seconds / FRAME_S); n > 0; n--) {
    clock.t += FRAME_S;
    const ev = ep.push(db, FRAME_S);
    if (ev !== "none") events.push([ev, Number(clock.t.toFixed(2))]);
  }
}

test("VAD: detecta el inicio y corta ~0,9 s después de que termina la voz", () => {
  const ep = new Endpointer(LISTEN_VAD);
  const clock = { t: 0 };
  const events: [string, number][] = [];
  feed(ep, -62, 1.0, clock, events); // silencio
  feed(ep, -22, 2.0, clock, events); // habla
  feed(ep, -62, 2.0, clock, events); // silencio
  assert.equal(events.length, 2);
  assert.equal(events[0][0], "start");
  assert.ok(events[0][1] >= 1.1 && events[0][1] <= 1.2, `inicio a los ${events[0][1]} s`);
  assert.ok(ep.onsetS >= 0.4, "se conserva la sílaba inicial más el pre-roll");
  assert.equal(events[1][0], "end");
  assert.ok(events[1][1] >= 3.85 && events[1][1] <= 4.0, `fin a los ${events[1][1]} s`);
  assert.equal(ep.state, "done");
  assert.equal(ep.push(-20, FRAME_S), "none", "después de terminar no emite más");
});

test("VAD: las pausas cortas entre palabras no cortan la frase", () => {
  const ep = new Endpointer(LISTEN_VAD);
  const clock = { t: 0 };
  const events: [string, number][] = [];
  feed(ep, -60, 0.5, clock, events);
  feed(ep, -20, 0.8, clock, events);
  feed(ep, -60, 0.5, clock, events); // respiración
  feed(ep, -24, 0.8, clock, events);
  feed(ep, -60, 1.2, clock, events);
  assert.deepEqual(events.map((e) => e[0]), ["start", "end"]);
  assert.ok(events[1][1] > 3.4, "termina después de la segunda parte");
});

test("VAD: un clic corto no cuenta como habla y sin voz se abandona a los 8 s", () => {
  const ep = new Endpointer(LISTEN_VAD);
  const clock = { t: 0 };
  const events: [string, number][] = [];
  feed(ep, -60, 1, clock, events);
  feed(ep, -15, 0.05, clock, events); // golpe
  feed(ep, -60, 8, clock, events);
  assert.deepEqual(events.map((e) => e[0]), ["timeout"]);
  assert.ok(events[0][1] >= 8 && events[0][1] <= 8.1);
});

test("VAD: el umbral se adapta al ruido de fondo y hay tope de 30 s", () => {
  const noisy = new Endpointer(LISTEN_VAD);
  const clock = { t: 0 };
  const events: [string, number][] = [];
  feed(noisy, -40, 3, clock, events); // ambiente ruidoso pero parejo: no es habla
  assert.deepEqual(events, []);
  assert.ok(noisy.thresholdDb > -33 && noisy.thresholdDb < -27, `umbral ${noisy.thresholdDb}`);
  feed(noisy, -18, 31, clock, events);
  assert.deepEqual(events.map((e) => e[0]), ["start", "cap"]);
  assert.ok(Math.abs(events[1][1] - events[0][1] - 30) < 0.3);
});

test("VAD de interrupción: exige 300 ms de voz clara y puede arrancar ya en habla", () => {
  const ep = new Endpointer(BARGE_IN_VAD);
  const clock = { t: 0 };
  const events: [string, number][] = [];
  feed(ep, -60, 1, clock, events);
  feed(ep, -25, 0.2, clock, events); // muy corto
  feed(ep, -60, 0.5, clock, events);
  feed(ep, -42, 1, clock, events); // audible pero por debajo del umbral conservador
  assert.deepEqual(events, []);
  feed(ep, -22, 0.5, clock, events);
  assert.deepEqual(events.map((e) => e[0]), ["start"]);
  assert.ok(Math.abs(events[0][1] - 3.0) < 0.06, `disparó a los ${events[0][1]} s`);

  const continued = new Endpointer(LISTEN_VAD, { inSpeech: true });
  assert.equal(continued.state, "speech");
  const ev: [string, number][] = [];
  feed(continued, -20, 0.5, { t: 0 }, ev);
  feed(continued, -70, 1.0, { t: 0.5 }, ev);
  assert.deepEqual(ev.map((e) => e[0]), ["end"]);
  assert.equal(rmsToDb(1), 0);
  assert.equal(rmsToDb(0), -Infinity);
});

// ------------------------------------------------------- cola de oraciones

function fakePlayer(log: string[], opts: { loadMs?: number; playMs?: number; failOn?: string } = {}) {
  const wait = (ms: number, signal: AbortSignal) =>
    new Promise<void>((resolve) => {
      const timer = setTimeout(resolve, ms);
      signal.addEventListener("abort", () => {
        clearTimeout(timer);
        resolve();
      });
    });
  return {
    async load(sentence: string, signal: AbortSignal) {
      log.push(`load:${sentence}`);
      await wait(opts.loadMs ?? 5, signal);
      if (sentence === opts.failOn) throw new Error("503");
      return sentence.toUpperCase();
    },
    async play(clip: string, signal: AbortSignal) {
      log.push(`play:${clip}`);
      await wait(opts.playMs ?? 20, signal);
      log.push(signal.aborted ? `cut:${clip}` : `end:${clip}`);
    },
  };
}

test("cola de oraciones: suena en orden y pide la siguiente mientras suena la actual", async () => {
  const log: string[] = [];
  const result = await playSentenceQueue(["a", "b", "c"], fakePlayer(log), new AbortController().signal);
  assert.equal(result, "done");
  assert.deepEqual(log, ["load:a", "load:b", "play:A", "end:A", "load:c", "play:B", "end:B", "play:C", "end:C"]);
});

test("cola de oraciones: cancelar corta la reproducción y no pide más audio", async () => {
  const log: string[] = [];
  const ctrl = new AbortController();
  const promise = playSentenceQueue(["a", "b", "c", "d"], fakePlayer(log, { playMs: 40 }), ctrl.signal);
  setTimeout(() => ctrl.abort(), 60); // durante la segunda oración
  assert.equal(await promise, "cancelled");
  assert.deepEqual(log.filter((l) => l.startsWith("play:")), ["play:A", "play:B"]);
  assert.ok(log.includes("cut:B"));
  assert.ok(!log.includes("load:d"), "no se pide la cuarta");
  const before = log.length;
  await new Promise((r) => setTimeout(r, 80));
  assert.equal(log.length, before, "nada sigue ocurriendo después de cancelar");
});

test("cola de oraciones: cancelada antes de empezar no hace nada; un error de carga se propaga", async () => {
  const log: string[] = [];
  const ctrl = new AbortController();
  ctrl.abort();
  assert.equal(await playSentenceQueue(["a"], fakePlayer(log), ctrl.signal), "cancelled");
  assert.deepEqual(log, []);
  assert.equal(await playSentenceQueue([], fakePlayer(log), new AbortController().signal), "done");
  const log2: string[] = [];
  await assert.rejects(playSentenceQueue(["a", "b"], fakePlayer(log2, { failOn: "b" }), new AbortController().signal), /503/);
  assert.equal(log2.filter((l) => l.startsWith("play:")).join(), "play:A");
});

// --------------------------------------------------------------- notación

test("notación: nombres sueltos en solfeo y en cifrado", () => {
  assert.equal(noteName("C4", "solfege"), "Do4");
  assert.equal(noteName("C#4", "solfege"), "Do#4");
  assert.equal(noteName("Bb3", "solfege"), "Sib3");
  assert.equal(noteName("G", "solfege"), "Sol");
  assert.equal(noteName("A-1", "solfege"), "La-1");
  assert.equal(noteName("E4", "letters"), "E4");
  assert.equal(noteName(null, "solfege"), "");
  assert.equal(noteName("sin referencia", "solfege"), "sin referencia");
});

test("notación: convierte notas dentro de un texto sin tocar palabras ni ids", () => {
  const c = (t: string) => convertNoteTokens(t, "solfege");
  assert.equal(c("El centro de la nota C4 quedó 45 cents por debajo."), "El centro de la nota Do4 quedó 45 cents por debajo.");
  assert.equal(c("core_cents en E4 (n3): -29.9 → -4.9 cents"), "core_cents en Mi4 (n3): -29.9 → -4.9 cents");
  assert.equal(c("En lugar de D3 se cantó aproximadamente E4 (+1379 cents)."), "En lugar de Re3 se cantó aproximadamente Mi4 (+1379 cents).");
  assert.equal(c("C#4, Bb3 y F#2; rango A3–E4"), "Do#4, Sib3 y Fa#2; rango La3–Mi4");
  assert.equal(c("(G3)"), "(Sol3)");
  assert.equal(c("eventos e1, e12 y p1; notas n6 y n4"), "eventos e1, e12 y p1; notas n6 y n4");
  assert.equal(c("A capela, Bueno, Estrofa 1, Do4, CD4, A30, E4x, toma 2"), "A capela, Bueno, Estrofa 1, Do4, CD4, A30, E4x, toma 2");
  assert.equal(c("ANTHROPIC_API_KEY y el intento A3_b"), "ANTHROPIC_API_KEY y el intento A3_b");
  assert.equal(c("La nota E quedó baja"), "La nota E quedó baja", "sin octava no se toca");
  assert.equal(convertNoteTokens("E4 y C#4", "letters"), "E4 y C#4");
  assert.equal(c(""), "");
  assert.equal(convertNoteTokens(null, "solfege"), "");
});

test("notación: el texto de referencia en solfeo se manda al backend en cifrado", () => {
  assert.equal(toLetterNotation("La3:1 Si3:0.5 r:0.5 Do#4:2"), "A3:1 B3:0.5 r:0.5 C#4:2");
  assert.equal(toLetterNotation("sol4:1, Sib3:0.5 mi4 FA#3:2 re5:1"), "G4:1, Bb3:0.5 E4 F#3:2 D5:1");
  assert.equal(toLetterNotation("A3:1 r:0.5 C#4:2"), "A3:1 r:0.5 C#4:2", "el cifrado pasa sin cambios");
  assert.equal(toLetterNotation("r:1 s:0.5 -:2"), "r:1 s:0.5 -:2");
});
