import assert from "node:assert/strict";
import { test } from "node:test";

import { formatClock, formatNumber, formatShare, formatSigned, formatValue, humanizeId, parseApiDate, parseClock, plural } from "../lib/format.ts";
import { eventLabel, isExpressive, metricLabel, verdictClass } from "../lib/labels.ts";
import { centsClass, labelStep, midiToHz, midiToName, noteIndexAt, pitchRange } from "../lib/pitch.ts";

test("formatClock", () => {
  assert.equal(formatClock(0), "0:00");
  assert.equal(formatClock(83.5), "1:24");
  assert.equal(formatClock(83.5, 1), "1:23.5");
  assert.equal(formatClock(59.96, 1), "1:00.0");
  assert.equal(formatClock(-2), "-0:02");
  assert.equal(formatClock(3725), "62:05");
  assert.equal(formatClock(NaN), "–");
});

test("parseClock acepta segundos, m:ss y h:mm:ss", () => {
  assert.equal(parseClock("83.5"), 83.5);
  assert.equal(parseClock(" 1:23.5 "), 83.5);
  assert.equal(parseClock("1:23,5"), 83.5);
  assert.equal(parseClock("1:02:03"), 3723);
  assert.equal(parseClock("0"), 0);
  assert.equal(parseClock(""), null);
  assert.equal(parseClock("abc"), null);
  assert.equal(parseClock("1:75"), null);
  assert.equal(parseClock("-3"), null);
  assert.equal(parseClock("1:2:3:4"), null);
});

test("parseClock y formatClock son inversas", () => {
  for (const s of [0, 12.3, 59.9, 60, 754.2]) assert.equal(parseClock(formatClock(s, 1)), s);
});

test("parseApiDate interpreta como UTC las fechas sin zona", () => {
  assert.equal(parseApiDate("2026-11-15T23:01:28.514069").toISOString(), "2026-11-15T23:01:28.514Z");
  assert.equal(parseApiDate("2026-11-15T23:01:28Z").toISOString(), "2026-11-15T23:01:28.000Z");
  assert.equal(parseApiDate("2026-11-15T20:01:28-03:00").toISOString(), "2026-11-15T23:01:28.000Z");
});

test("números con signo y unidades", () => {
  assert.equal(formatSigned(12.4), "+12");
  assert.equal(formatSigned(-44.9), "−45");
  assert.equal(formatSigned(-0.2), "0");
  assert.equal(formatSigned(null), "–");
  assert.equal(formatNumber(-3.14159, 2), "−3.14");
  assert.equal(formatValue(-44.9, "cents"), "−45 cents");
  assert.equal(formatValue(0.016, "s"), "0.02 s");
  assert.equal(formatValue(-3.25, "dB", true), "−3.3 dB");
  assert.equal(formatValue(83, "%"), "83 %");
  assert.equal(formatValue(null, "cents"), "–");
  assert.equal(formatShare(0.33), "33 %");
  assert.equal(humanizeId("sostener-mas-suave"), "Sostener mas suave");
  assert.equal(plural(1, "toma", "tomas"), "1 toma");
  assert.equal(plural(3, "toma", "tomas"), "3 tomas");
});

test("alturas: nombres, frecuencia y clases de desvío", () => {
  assert.equal(midiToName(69), "A4");
  assert.equal(midiToName(60), "C4");
  assert.equal(midiToName(61.4), "C#4");
  assert.equal(midiToName(57), "A3");
  assert.equal(midiToHz(69), 440);
  assert.ok(Math.abs(midiToHz(57) - 220) < 1e-9);
  assert.equal(centsClass(25), "good");
  assert.equal(centsClass(-25.1), "warn");
  assert.equal(centsClass(50), "warn");
  assert.equal(centsClass(-51), "off");
  assert.equal(centsClass(null), "neutral");
});

test("pitchRange agrega margen y garantiza un rango mínimo", () => {
  assert.deepEqual(pitchRange([57, null, 64]), [55.5, 65.5]);
  const [lo, hi] = pitchRange([60, 60.2]);
  assert.ok(Math.abs(hi - lo - 7) < 1e-9 && lo < 60 && hi > 60.2);
  assert.deepEqual(pitchRange([null, undefined]), [55, 67]);
  assert.equal(labelStep(20), 1);
  assert.equal(labelStep(8), 2);
  assert.equal(labelStep(3), 12);
});

test("noteIndexAt ubica la nota que contiene un instante", () => {
  const notes = [{ start_s: 0.3, end_s: 0.8 }, { start_s: 0.8, end_s: 1.3 }, { start_s: 2, end_s: 3 }];
  assert.equal(noteIndexAt(notes, 0.1), -1);
  assert.equal(noteIndexAt(notes, 0.5), 0);
  assert.equal(noteIndexAt(notes, 1.0), 1);
  assert.equal(noteIndexAt(notes, 1.6), -1);
  assert.equal(noteIndexAt(notes, 2.5), 2);
  assert.equal(noteIndexAt(notes, 9), -1);
});

test("etiquetas en español y recursos expresivos", () => {
  assert.equal(eventLabel("end_drift"), "Cambio de afinación al final");
  assert.equal(eventLabel("desconocido"), "desconocido");
  assert.equal(metricLabel("drift_total_cents"), "Caída centro→final");
  for (const t of ["vibrato", "onset_glide", "energy_decay", "timing_deviation"]) assert.equal(isExpressive(t), true);
  assert.equal(isExpressive("pitch_deviation"), false);
  assert.equal(isExpressive("pitch_deviation", true), true);
  assert.equal(verdictClass("mejoró"), "good");
  assert.equal(verdictClass("empeoró"), "bad");
  assert.equal(verdictClass("no_medible"), "muted");
});
