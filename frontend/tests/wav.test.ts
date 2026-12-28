import assert from "node:assert/strict";
import { test } from "node:test";

import { blockLevel, durationSeconds, encodeWav, floatToInt16, meterFraction, totalSamples, WAV_HEADER_BYTES } from "../lib/wav.ts";

const ascii = (view: DataView, offset: number, n: number) => String.fromCharCode(...Array.from({ length: n }, (_, i) => view.getUint8(offset + i)));

test("encodeWav escribe un encabezado RIFF/WAVE PCM mono de 16 bits", () => {
  const chunks = [new Float32Array(1000), new Float32Array(205)];
  const buf = encodeWav(chunks, 48000);
  const v = new DataView(buf);
  assert.equal(buf.byteLength, WAV_HEADER_BYTES + 1205 * 2);
  assert.equal(ascii(v, 0, 4), "RIFF");
  assert.equal(v.getUint32(4, true), buf.byteLength - 8);
  assert.equal(ascii(v, 8, 4), "WAVE");
  assert.equal(ascii(v, 12, 4), "fmt ");
  assert.equal(v.getUint32(16, true), 16);
  assert.equal(v.getUint16(20, true), 1, "formato PCM");
  assert.equal(v.getUint16(22, true), 1, "un canal");
  assert.equal(v.getUint32(24, true), 48000, "frecuencia de muestreo");
  assert.equal(v.getUint32(28, true), 96000, "bytes por segundo");
  assert.equal(v.getUint16(32, true), 2, "block align");
  assert.equal(v.getUint16(34, true), 16, "bits por muestra");
  assert.equal(ascii(v, 36, 4), "data");
  assert.equal(v.getUint32(40, true), 1205 * 2);
});

test("encodeWav conserva el orden de los bloques y satura fuera de [-1, 1]", () => {
  const buf = encodeWav([new Float32Array([0, 0.5, -0.5]), new Float32Array([1, -1, 2, -2, NaN])], 44100);
  const v = new DataView(buf);
  const samples = Array.from({ length: 8 }, (_, i) => v.getInt16(WAV_HEADER_BYTES + i * 2, true));
  assert.deepEqual(samples, [0, 16384, -16384, 32767, -32768, 32767, -32768, 0]);
});

test("encodeWav sin muestras produce solo el encabezado", () => {
  const buf = encodeWav([], 44100);
  assert.equal(buf.byteLength, 44);
  assert.equal(new DataView(buf).getUint32(40, true), 0);
});

test("la frecuencia de muestreo fraccionaria se redondea", () => {
  assert.equal(new DataView(encodeWav([new Float32Array(4)], 44099.6)).getUint32(24, true), 44100);
});

test("floatToInt16 es simétrico en los extremos", () => {
  assert.equal(floatToInt16(1), 32767);
  assert.equal(floatToInt16(-1), -32768);
  assert.equal(floatToInt16(0), 0);
});

test("duración y cantidad de muestras", () => {
  const chunks = [new Float32Array(22050), new Float32Array(22050)];
  assert.equal(totalSamples(chunks), 44100);
  assert.equal(durationSeconds(chunks, 44100), 1);
  assert.equal(durationSeconds(chunks, 0), 0);
});

test("blockLevel mide RMS y pico en dBFS", () => {
  const full = blockLevel(new Float32Array([1, -1, 1, -1]));
  assert.ok(Math.abs(full.rmsDb) < 1e-9 && Math.abs(full.peakDb) < 1e-9);
  const half = blockLevel(new Float32Array([0.5, -0.5]));
  assert.ok(Math.abs(half.rmsDb + 6.0206) < 1e-3);
  assert.equal(blockLevel(new Float32Array(8)).rmsDb, -Infinity);
});

test("meterFraction mapea dB a 0..1", () => {
  assert.equal(meterFraction(-Infinity), 0);
  assert.equal(meterFraction(-60), 0);
  assert.equal(meterFraction(-30), 0.5);
  assert.equal(meterFraction(0), 1);
  assert.equal(meterFraction(6), 1);
});
