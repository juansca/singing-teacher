/**
 * Captura de VOZ HABLADA para conversar con el profesor (dictado y modo conversación).
 * No se usa para las tomas cantadas: esas van por recorder-worklet.js, sin procesamiento.
 *
 * Envía en forma continua bloques de ~21 ms ({type: "frame", samples, rms}) para que
 * el hilo principal detecte cuándo se empieza y se termina de hablar.
 */
const FRAME = 1024;

class SpeechProcessor extends AudioWorkletProcessor {
  constructor() {
    super();
    this.buffer = new Float32Array(FRAME);
    this.filled = 0;
  }

  process(inputs) {
    const channel = inputs[0] && inputs[0][0];
    if (!channel) return true;
    let offset = 0;
    while (offset < channel.length) {
      const n = Math.min(channel.length - offset, FRAME - this.filled);
      this.buffer.set(channel.subarray(offset, offset + n), this.filled);
      this.filled += n;
      offset += n;
      if (this.filled === FRAME) {
        const samples = this.buffer.slice(0);
        let sum = 0;
        for (let i = 0; i < FRAME; i++) sum += samples[i] * samples[i];
        this.filled = 0;
        this.port.postMessage({ type: "frame", samples, rms: Math.sqrt(sum / FRAME) }, [samples.buffer]);
      }
    }
    return true;
  }
}

registerProcessor("speech-processor", SpeechProcessor);
