import assert from "node:assert/strict";
import { test } from "node:test";

import { alignmentShift, countIn, playbackOffset, recordSeekTime, shouldAutoStop, takeTimeToVideoTime } from "../lib/timing.ts";

test("recordSeekTime retrocede la cuenta previa sin pasar de cero", () => {
  assert.equal(recordSeekTime(43), 41);
  assert.equal(recordSeekTime(43, 3.5), 39.5);
  assert.equal(recordSeekTime(1.2), 0);
  assert.equal(recordSeekTime(10, -4), 10);
});

test("playbackOffset es negativo cuando la grabación arranca durante la cuenta previa", () => {
  assert.equal(playbackOffset(41.03, 43), -1.97);
  assert.equal(playbackOffset(43, 43), 0);
  assert.equal(playbackOffset(43.4567, 43), 0.457);
  assert.equal(playbackOffset(0.2, 1.2), -1);
});

test("shouldAutoStop corta 0,7 s después del final del fragmento", () => {
  assert.equal(shouldAutoStop(50.69, 50), false);
  assert.equal(shouldAutoStop(50.7, 50), true);
  assert.equal(shouldAutoStop(51, 50, 2), false);
});

test("countIn cuenta los segundos que faltan para entrar", () => {
  assert.equal(countIn(41, 43), 2);
  assert.equal(countIn(41.2, 43), 2);
  assert.equal(countIn(42.1, 43), 1);
  assert.equal(countIn(42.97, 43), 0);
  assert.equal(countIn(44, 43), 0);
});

test("takeTimeToVideoTime invierte playbackOffset", () => {
  const start = 43;
  const offset = playbackOffset(41, start);
  assert.equal(takeTimeToVideoTime(0, offset, start), 41);
  assert.equal(takeTimeToVideoTime(2, offset, start), 43);
});

test("alignmentShift prioriza referencia, luego reproducción, luego primera nota", () => {
  assert.equal(alignmentShift({ firstReferenceStartS: 2.3, playbackOffsetS: -2 }, { firstReferenceStartS: 1.8, playbackOffsetS: -9 }), 0.5);
  // toma A empezó 2 s antes del fragmento y B 1,5 s antes: B va 0,5 s más a la derecha en el eje de A
  assert.equal(alignmentShift({ playbackOffsetS: -2 }, { playbackOffsetS: -1.5 }), 0.5);
  assert.equal(alignmentShift({ firstNoteStartS: 0.4 }, { firstNoteStartS: 1.4, playbackOffsetS: null }), -1);
  assert.equal(alignmentShift({}, {}), 0);
});
