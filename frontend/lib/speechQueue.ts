/**
 * Cola de oraciones para leer en voz alta: se reproduce en orden y, mientras suena
 * una, se va pidiendo la siguiente, así el audio arranca apenas está lista la primera.
 * Lógica pura: la carga y la reproducción se inyectan.
 */
export interface SentencePlayer<T> {
  load(sentence: string, signal: AbortSignal): Promise<T>;
  play(clip: T, signal: AbortSignal): Promise<void>;
}

export type QueueResult = "done" | "cancelled";

export async function playSentenceQueue<T>(sentences: string[], player: SentencePlayer<T>, signal: AbortSignal): Promise<QueueResult> {
  const clips: (Promise<T> | undefined)[] = [];
  const ensure = (i: number) => {
    if (i >= sentences.length || clips[i] || signal.aborted) return;
    const p = player.load(sentences[i], signal);
    p.catch(() => undefined); // el error se informa al esperar el clip, no como rechazo suelto
    clips[i] = p;
  };
  for (let i = 0; i < sentences.length; i++) {
    if (signal.aborted) return "cancelled";
    ensure(i);
    let clip: T;
    try {
      clip = await clips[i]!;
    } catch (e) {
      if (signal.aborted) return "cancelled";
      throw e;
    }
    if (signal.aborted) return "cancelled";
    ensure(i + 1); // la próxima se pide mientras suena la actual
    await player.play(clip, signal);
  }
  return signal.aborted ? "cancelled" : "done";
}
