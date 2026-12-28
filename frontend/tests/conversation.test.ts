import assert from "node:assert/strict";
import { test } from "node:test";

import { ConversationController, FILLER_THINKING } from "../lib/conversation.ts";
import type { ConversationDeps, ConversationState } from "../lib/conversation.ts";
import type { ListenOptions, VoiceEngine, VoiceProvider } from "../lib/voice.ts";

const sleep = (ms: number) => new Promise<void>((r) => setTimeout(r, ms));

/** Proveedor de voz simulado: `heard` son los resultados sucesivos de listen(); sin más resultados, se queda escuchando. */
class FakeVoice implements VoiceProvider {
  sttSupported = true;
  ttsSupported = true;
  sttEngine: VoiceEngine = "local";
  ttsEngine: VoiceEngine = "local";
  log: string[] = [];
  heard: (string | Error)[] = [];
  speakMs = 20;
  micOpen = false;
  private endListen: ((text: string) => void) | null = null;
  private endSpeech: (() => void) | null = null;
  bargeIn: (() => void) | null = null;

  listen(options?: ListenOptions): Promise<string> {
    this.log.push(options?.continueSpeech ? "listen:continue" : "listen");
    return new Promise<string>((resolve, reject) => {
      this.endListen = resolve;
      const next = this.heard.shift();
      if (next === undefined) return;
      setTimeout(() => {
        this.endListen = null;
        if (next instanceof Error) reject(next);
        else resolve(next);
      }, 5);
    });
  }
  speak(text: string): Promise<void> {
    this.log.push(`speak:${text}`);
    return new Promise<void>((resolve) => {
      const timer = setTimeout(done, this.speakMs);
      const self = this;
      function done() {
        clearTimeout(timer);
        self.endSpeech = null;
        self.log.push("speak-end");
        resolve();
      }
      this.endSpeech = done;
    });
  }
  cancelSpeech(): void {
    if (this.endSpeech) {
      this.log.push("cancel-speech");
      this.endSpeech();
    }
  }
  cancelListening(): void {
    const end = this.endListen;
    this.endListen = null;
    if (end) {
      this.log.push("cancel-listen");
      end("");
    }
  }
  stopListening(): void {
    this.cancelListening();
  }
  cancel(): void {
    this.cancelSpeech();
    this.cancelListening();
  }
  watchForSpeech(onSpeech: () => void): () => void {
    this.bargeIn = onSpeech;
    return () => {
      this.bargeIn = null;
    };
  }
  async holdMic(): Promise<void> {
    this.micOpen = true;
  }
  releaseMic(): void {
    if (this.micOpen) this.log.push("mic-released");
    this.micOpen = false;
  }
}

function setup(overrides: Partial<ConversationDeps> = {}) {
  const voice = new FakeVoice();
  const sent: string[] = [];
  const commands: string[] = [];
  const states: ConversationState[] = [];
  const errors: string[] = [];
  const heard: (string | null)[] = [];
  let acks = 0;
  let controller!: ConversationController;
  const deps: ConversationDeps = {
    voice,
    send: async (text) => {
      sent.push(text);
      await sleep(10);
      void controller.say(`Respuesta a: ${text}`);
    },
    onCommand: (c) => commands.push(c),
    onState: (s) => states.push(s),
    onHeard: (t) => heard.push(t),
    onLevel: () => undefined,
    onError: (m) => errors.push(m),
    ack: () => {
      acks++;
    },
    hint: () => "Zamba",
    bargeInEnabled: () => true,
    fillerDelayMs: 40,
    retryDelayMs: 5,
    ...overrides,
  };
  controller = new ConversationController(deps);
  return { voice, controller, sent, commands, states, errors, heard, acks: () => acks };
}

test("conversación: escucha → piensa → habla → vuelve a escuchar", async () => {
  const t = setup();
  t.voice.heard = ["", "Hoy quiero trabajar los finales"];
  await t.controller.start();
  await sleep(120);
  assert.deepEqual(t.sent, ["Hoy quiero trabajar los finales"], "el silencio se ignora y la frase se envía una sola vez");
  assert.deepEqual(t.heard, ["Hoy quiero trabajar los finales", null], "se muestra como mensaje del alumno mientras se envía");
  assert.deepEqual(t.voice.log, ["listen", "listen", "speak:Respuesta a: Hoy quiero trabajar los finales", "speak-end", "listen"]);
  assert.deepEqual(t.states, ["starting", "listening", "thinking", "speaking", "listening"]);
  t.controller.stop();
  assert.equal(t.voice.micOpen, false, "al apagar se suelta el micrófono");
  assert.equal(t.states.at(-1), "off");
});

test("conversación: los comandos se resuelven localmente y no se envían al profesor", async () => {
  const t = setup();
  t.voice.heard = ["Dale, grabemos.", "Escuchar mi toma", "Basta"];
  await t.controller.start();
  await sleep(80);
  assert.deepEqual(t.commands, ["record", "play_take"]);
  assert.equal(t.acks(), 3, "cada comando se confirma con un tono");
  assert.deepEqual(t.sent, []);
  assert.ok(!t.voice.log.some((l) => l.startsWith("speak:")), "un comando no se contesta hablando");
  t.controller.stop();
});

test("conversación: «pausa» suelta el micrófono hasta reanudar", async () => {
  const t = setup();
  t.voice.heard = ["Pausa"];
  await t.controller.start();
  await sleep(40);
  assert.equal(t.controller.currentState, "paused");
  assert.equal(t.voice.micOpen, false);
  const listens = t.voice.log.filter((l) => l.startsWith("listen")).length;
  await sleep(30);
  assert.equal(t.voice.log.filter((l) => l.startsWith("listen")).length, listens, "en pausa no escucha");
  t.controller.resume();
  await sleep(20);
  assert.equal(t.controller.currentState, "listening");
  t.controller.stop();
});

test("conversación: se suspende mientras se canta o suena la canción y retoma sola", async () => {
  const t = setup();
  await t.controller.start();
  await sleep(15);
  assert.equal(t.controller.currentState, "listening");
  t.controller.setBlock("singing");
  assert.equal(t.controller.currentState, "suspended");
  assert.equal(t.voice.micOpen, false, "micrófono de voz cerrado durante la toma");
  assert.ok(t.voice.log.includes("cancel-listen"));
  const before = t.voice.log.length;
  await t.controller.say("No debería sonar");
  await sleep(40);
  assert.equal(t.voice.log.length, before, "ni escucha ni habla mientras se canta");

  // Después de la toma: se sube (busy), muletilla, devolución hablada y recién después escucha.
  t.controller.setBlock("busy");
  assert.equal(t.controller.currentState, "thinking");
  void t.controller.say("Dame unos segundos, estoy escuchando tu toma.");
  await sleep(5);
  void t.controller.say("Buena toma.");
  t.controller.setBlock(null);
  await sleep(100);
  assert.deepEqual(t.voice.log.slice(before), ["speak:Dame unos segundos, estoy escuchando tu toma.", "speak-end", "speak:Buena toma.", "speak-end", "listen"]);
  assert.equal(t.controller.currentState, "listening");

  t.controller.setBlock("playback");
  assert.equal(t.controller.currentState, "suspended");
  t.controller.setBlock(null);
  await sleep(15);
  assert.equal(t.controller.currentState, "listening");
  t.controller.stop();
});

test("conversación: si la respuesta tarda, dice una muletilla y después la respuesta", async () => {
  let controller!: ConversationController;
  const t = setup({
    send: async () => {
      await sleep(90);
      void controller.say("Acá va la respuesta.");
    },
  });
  controller = t.controller;
  t.voice.heard = ["¿Cómo sostengo mejor la última nota?"];
  await t.controller.start();
  await sleep(200);
  const spoken = t.voice.log.filter((l) => l.startsWith("speak:"));
  assert.deepEqual(spoken, [`speak:${FILLER_THINKING}`, "speak:Acá va la respuesta."]);
  assert.equal(t.voice.log.at(-1), "listen");
  assert.deepEqual(t.states, ["starting", "listening", "thinking", "speaking", "thinking", "speaking", "listening"], "entre la muletilla y la respuesta vuelve a «pensando»");
  t.controller.stop();
});

test("conversación: interrumpir al profesor corta la voz y sigue como inicio de la frase", async () => {
  const t = setup();
  t.voice.speakMs = 500;
  t.voice.heard = ["Contame de la respiración"];
  await t.controller.start();
  await sleep(60);
  assert.equal(t.controller.currentState, "speaking");
  assert.ok(t.voice.bargeIn, "mientras habla se vigila el micrófono");
  t.voice.bargeIn!();
  await sleep(20);
  assert.ok(t.voice.log.includes("cancel-speech"));
  assert.equal(t.voice.log.at(-1), "listen:continue");
  assert.equal(t.controller.currentState, "listening");
  t.controller.stop();

  const off = setup({ bargeInEnabled: () => false });
  off.voice.speakMs = 60;
  off.voice.heard = ["Hola"];
  await off.controller.start();
  await sleep(40);
  assert.equal(off.controller.currentState, "speaking");
  assert.equal(off.voice.bargeIn, null, "con la interrupción apagada no se vigila");
  off.controller.stop();
});

test("conversación: sobrevive a errores de transcripción y del profesor", async () => {
  const t = setup({
    send: async () => {
      throw new Error("El profesor no respondió.");
    },
  });
  t.voice.heard = [new Error("No pude transcribir lo que dijiste."), "Hola profe", "¿Seguís ahí?"];
  await t.controller.start();
  await sleep(120);
  assert.deepEqual(t.errors, ["No pude transcribir lo que dijiste.", "El profesor no respondió.", "El profesor no respondió."]);
  assert.equal(t.controller.currentState, "listening", "vuelve a escuchar");
  assert.equal(t.voice.log.filter((l) => l === "listen").length, 4);
  t.controller.stop();
});

test("conversación: una respuesta a un mensaje escrito corta la escucha y se lee", async () => {
  const t = setup();
  await t.controller.start();
  await sleep(15);
  await t.controller.say("Respuesta a lo que escribiste.");
  await sleep(20);
  assert.deepEqual(t.voice.log, ["listen", "cancel-listen", "speak:Respuesta a lo que escribiste.", "speak-end", "listen"]);
  t.controller.stop();
  await t.controller.say("apagado");
  assert.ok(!t.voice.log.includes("speak:apagado"), "apagado no habla");
});
