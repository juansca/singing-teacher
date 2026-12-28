/** Notación de las notas en pantalla: solfeo (Do Re Mi) o cifrado (C D E). Solo afecta lo que se muestra. */

export type Notation = "solfege" | "letters";

export const DEFAULT_NOTATION: Notation = "solfege";

const SOLFEGE: Record<string, string> = { C: "Do", D: "Re", E: "Mi", F: "Fa", G: "Sol", A: "La", B: "Si" };
const LETTERS: Record<string, string> = { do: "C", re: "D", mi: "E", fa: "F", sol: "G", la: "A", si: "B" };

// Una nota es una letra A–G mayúscula, alteración opcional y UN dígito de octava, sin nada pegado
// alrededor: así no se tocan palabras ni ids como n6, e1 o p1.
const LETTER_TOKEN = /(?<![A-Za-zÀ-ÿ0-9_#♯♭])([A-G])([#♯b♭]?)(-?\d)(?![A-Za-zÀ-ÿ0-9_#♯♭])/g;
const SOLFEGE_TOKEN = /(?<![A-Za-zÀ-ÿ0-9_])(do|re|mi|fa|sol|la|si)([#♯b♭]?)(-?\d)(?![A-Za-zÀ-ÿ0-9_#♯♭])/gi;

/** "C#4" → "Do#4", "Bb3" → "Sib3" (en cifrado se devuelve tal cual). */
export function noteName(name: string | null | undefined, notation: Notation): string {
  if (!name) return "";
  if (notation === "letters") return name;
  const m = /^([A-G])([#♯b♭]?)(-?\d+)?$/.exec(name.trim());
  return m ? `${SOLFEGE[m[1]]}${m[2]}${m[3] ?? ""}` : name;
}

/** Convierte las notas con octava que aparezcan dentro de un texto: "bajó en E4 (n3)" → "bajó en Mi4 (n3)". */
export function convertNoteTokens(text: string | null | undefined, notation: Notation): string {
  if (!text) return "";
  if (notation === "letters") return text;
  return text.replace(LETTER_TOKEN, (_all, letter: string, acc: string, octave: string) => `${SOLFEGE[letter]}${acc}${octave}`);
}

/** Para enviar al backend notas escritas en solfeo: "La3:1 Sib3:0.5 r:0.5 Do#4:2" → "A3:1 Bb3:0.5 r:0.5 C#4:2". */
export function toLetterNotation(text: string): string {
  return text.replace(SOLFEGE_TOKEN, (_all, syllable: string, acc: string, octave: string) => `${LETTERS[syllable.toLowerCase()]}${acc}${octave}`);
}

export function referenceExample(notation: Notation): string {
  return notation === "letters" ? "A3:1 B3:0.5 r:0.5 C#4:2" : "La3:1 Si3:0.5 r:0.5 Do#4:2";
}
