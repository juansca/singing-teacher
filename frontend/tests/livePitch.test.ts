import assert from "node:assert/strict";
import { test } from "node:test";

import { detectPitch, foldOctave, hzToMidi } from "../lib/livePitch.ts";

/** Tono con armónicos (parecido a una voz) de `hz` a `sampleRate`. */
function tone(hz: number, sampleRate: number, amp = 0.3, n = 2048): Float32Array {
  const out = new Float32Array(n);
  for (let i = 0; i < n; i++) {
    const t = (2 * Math.PI * hz * i) / sampleRate;
    out[i] = amp * (Math.sin(t) + 0.5 * Math.sin(2 * t) + 0.3 * Math.sin(3 * t)) / 1.8;
  }
  return out;
}

const cents = (a: number, b: number) => 1200 * Math.abs(Math.log2(a / b));

test("detecta la altura de una voz sintética en todo el rango cantable", () => {
  for (const sampleRate of [44100, 48000]) {
    for (const hz of [82.4, 110, 220, 329.6, 523.3, 880]) {
      const got = detectPitch(tone(hz, sampleRate), sampleRate);
      assert.ok(got !== null && cents(got, hz) < 10, `${hz} Hz a ${sampleRate}: ${got}`);
    }
  }
});

test("no inventa una altura en silencio, ruido o bloques cortos", () => {
  assert.equal(detectPitch(new Float32Array(2048), 48000), null);
  assert.equal(detectPitch(tone(220, 48000, 0.002), 48000), null);
  let seed = 1;
  const noise = Float32Array.from({ length: 2048 }, () => ((seed = (seed * 16807) % 2147483647) / 2147483647 - 0.5) * 0.6);
  assert.equal(detectPitch(noise, 48000), null);
  assert.equal(detectPitch(tone(220, 48000, 0.3, 512), 48000), null);
});

test("midi y octavas", () => {
  assert.equal(hzToMidi(440), 69);
  assert.equal(foldOctave(45.2, 60), 57.2); // una octava abajo de la referencia → se dibuja en la octava de la referencia
  assert.equal(foldOctave(72, 60), 60);
  assert.equal(foldOctave(63, 60), 63);
});
