/**
 * Comandos de voz del modo conversación. Se reconocen localmente sobre la
 * transcripción y NO se le envían al profesor. Lógica pura.
 */
export type VoiceCommand = "record" | "play_fragment" | "play_take" | "pause" | "stop_talking";

/** minúsculas, sin acentos ni puntuación, espacios simples. */
export function normalizeUtterance(text: string): string {
  return text
    .toLowerCase()
    .normalize("NFD")
    .replace(/[̀-ͯ]/g, "")
    .replace(/[^a-z0-9ñ\s]/g, " ")
    .replace(/\s+/g, " ")
    .trim();
}

// Muletillas que pueden acompañar a un comando sin cambiarle el sentido.
const FILLERS = new Set([
  "dale", "bueno", "ok", "okey", "listo", "che", "profe", "profesor", "profesora", "por", "favor", "ahora", "ya", "entonces", "a", "ver", "eh", "em", "y", "si", "bien", "vamos",
  "quiero", "puedo", "podemos", "me", "un", "poco", "momento", "segundo",
]);

interface Rule {
  command: VoiceCommand;
  /** Frases disparadoras (ya normalizadas). */
  phrases: string[];
  /** Máximo de palabras "con contenido" (sin muletillas) que puede tener lo dicho. */
  maxWords: number;
  /** Máximo de palabras en total (para disparadores muy cortos como «la canción»). */
  maxTotal?: number;
}

// El orden importa: lo más específico primero.
const RULES: Rule[] = [
  { command: "play_take", phrases: ["escuchar mi toma", "escucho mi toma", "escuchemos mi toma", "escuchar la toma", "escucho la toma", "escuchar como sali", "escucharme"], maxWords: 5 },
  {
    command: "play_fragment",
    phrases: ["escuchar el fragmento", "escucho el fragmento", "escuchemos el fragmento", "pone la cancion", "poner la cancion", "pone el fragmento", "escuchar la cancion", "escuchemos la cancion"],
    maxWords: 5,
  },
  // Formas cortas: el reconocedor a veces pierde el verbo inicial ("poné la canción" → "con la canción").
  { command: "play_take", phrases: ["mi toma"], maxWords: 3, maxTotal: 3 },
  { command: "play_fragment", phrases: ["la cancion", "el fragmento"], maxWords: 3, maxTotal: 3 },
  { command: "record", phrases: ["vamos de nuevo", "otra vez", "de nuevo", "otra toma", "grabemos", "grabar", "grabo", "gravo", "graba", "grabame"], maxWords: 3 },
  { command: "pause", phrases: ["pausa", "pausemos", "esperame", "espera", "silencio"], maxWords: 2 },
  { command: "stop_talking", phrases: ["basta", "para", "pare", "suficiente", "callate"], maxWords: 1 },
];

/** Distancia de edición acotada: ¿`a` y `b` difieren en a lo sumo una letra? */
function withinOneEdit(a: string, b: string): boolean {
  if (a === b) return true;
  if (Math.abs(a.length - b.length) > 1) return false;
  let i = 0;
  let j = 0;
  let edits = 0;
  while (i < a.length && j < b.length) {
    if (a[i] === b[j]) {
      i++;
      j++;
      continue;
    }
    if (++edits > 1) return false;
    if (a.length > b.length) i++;
    else if (a.length < b.length) j++;
    else {
      i++;
      j++;
    }
  }
  return edits + (a.length - i) + (b.length - j) <= 1;
}

/**
 * Las palabras toleran un error de reconocimiento ("gravar" por "grabar"). En una orden suelta
 * de una o dos palabras alcanza con 5 letras ("gasta" por "basta"); dentro de una frase más
 * larga se exigen 6, para no confundir "grabé la toma recién" con una orden.
 */
function sameWord(heard: string, expected: string, minFuzzyLength: number): boolean {
  return heard === expected || (expected.length >= minFuzzyLength && withinOneEdit(heard, expected));
}

function containsPhrase(words: string[], phrase: string[]): boolean {
  const minFuzzyLength = words.length <= 2 ? 5 : 6;
  for (let start = 0; start + phrase.length <= words.length; start++) {
    let ok = true;
    for (let k = 0; k < phrase.length; k++) {
      if (!sameWord(words[start + k], phrase[k], minFuzzyLength)) {
        ok = false;
        break;
      }
    }
    if (ok) return true;
  }
  return false;
}

/**
 * Devuelve el comando si lo dicho es, en esencia, un comando corto ("dale, grabemos");
 * `null` si es una frase para el profesor ("otra vez me fui de tono en el final").
 */
export function matchCommand(transcript: string): VoiceCommand | null {
  const words = normalizeUtterance(transcript).split(" ").filter(Boolean);
  if (words.length === 0 || words.length > 9) return null;
  if (words.includes("no") || words.includes("nunca") || words.includes("tampoco")) return null;
  for (const rule of RULES) {
    if (rule.maxTotal !== undefined && words.length > rule.maxTotal) continue;
    for (const text of rule.phrases) {
      const phrase = text.split(" ");
      if (!containsPhrase(words, phrase)) continue;
      // Lo que queda fuera de la frase disparadora tienen que ser muletillas (o muy poco más).
      const content = words.filter((w) => !FILLERS.has(w));
      const phraseContent = phrase.filter((w) => !FILLERS.has(w)).length;
      if (content.length <= Math.max(rule.maxWords, phraseContent)) return rule.command;
    }
  }
  return null;
}

/**
 * Contexto para el reconocimiento en el modo conversación: el título de la canción y el
 * vocabulario de las órdenes. Sin esto, las órdenes de una sola palabra se transcriben mal
 * con frecuencia ("grabo" → "creo", "pausa" → "paso").
 */
export function listeningHint(songTitle: string): string {
  const title = songTitle.trim().slice(0, 90);
  return `${title ? `${title}. ` : ""}Órdenes: grabo, grabemos, vamos de nuevo, otra vez, pausa, basta, pará.`;
}

/** Texto de ayuda para el panel de voz. */
export const COMMAND_HELP: { say: string; does: string }[] = [
  { say: "«grabo», «grabemos», «vamos de nuevo», «otra vez»", does: "empieza a grabar una toma" },
  { say: "«escuchar el fragmento», «poné la canción»", does: "reproduce el fragmento" },
  { say: "«escuchar mi toma»", does: "reproduce tu última toma" },
  { say: "«pausa», «esperá», «silencio»", does: "pone la conversación en pausa" },
  { say: "«basta», «pará»", does: "hace callar al profesor" },
];
