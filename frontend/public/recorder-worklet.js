/**
 * Captura PCM crudo del micrófono para la toma cantada.
 *
 * - Siempre informa el nivel de entrada ({type: "level"}) para el vúmetro.
 * - Entre los mensajes "start" y "stop" envía además los bloques de audio
 *   ({type: "chunk", samples: Float32Array}) sin ningún procesamiento.
 * - Al recibir "stop" vacía lo pendiente y confirma con {type: "stopped"}.
 */
const BLOCK = 2048;

class RecorderProcessor extends AudioWorkletProcessor {
  constructor() {
    super();
    this.recording = false;
    this.buffer = new Float32Array(BLOCK);
    this.filled = 0;
    this.levelSum = 0;
    this.levelPeak = 0;
    this.levelCount = 0;
    this.port.onmessage = (event) => {
      const type = event.data && event.data.type;
      if (type === "start") {
        this.filled = 0;
        this.recording = true;
      } else if (type === "stop") {
        this.recording = false;
        this.flush();
        this.port.postMessage({ type: "stopped" });
      }
    };
  }

  flush() {
    if (this.filled === 0) return;
    const samples = this.buffer.slice(0, this.filled);
    this.filled = 0;
    this.port.postMessage({ type: "chunk", samples }, [samples.buffer]);
  }

  process(inputs) {
    const channel = inputs[0] && inputs[0][0];
    if (!channel) return true;

    for (let i = 0; i < channel.length; i++) {
      const v = channel[i];
      this.levelSum += v * v;
      const a = v < 0 ? -v : v;
      if (a > this.levelPeak) this.levelPeak = a;
    }
    this.levelCount += channel.length;
    if (this.levelCount >= BLOCK) {
      this.port.postMessage({ type: "level", rms: Math.sqrt(this.levelSum / this.levelCount), peak: this.levelPeak });
      this.levelSum = 0;
      this.levelPeak = 0;
      this.levelCount = 0;
    }

    if (this.recording) {
      let offset = 0;
      while (offset < channel.length) {
        const n = Math.min(channel.length - offset, BLOCK - this.filled);
        this.buffer.set(channel.subarray(offset, offset + n), this.filled);
        this.filled += n;
        offset += n;
        if (this.filled === BLOCK) this.flush();
      }
    }
    return true;
  }
}

registerProcessor("recorder-processor", RecorderProcessor);
