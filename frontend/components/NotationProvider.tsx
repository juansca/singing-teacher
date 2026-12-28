"use client";

import { createContext, useCallback, useContext, useMemo } from "react";
import type { ReactNode } from "react";

import { useStoredState } from "@/lib/hooks";
import { convertNoteTokens, DEFAULT_NOTATION, noteName } from "@/lib/notation";
import type { Notation } from "@/lib/notation";

interface NotationContextValue {
  notation: Notation;
  setNotation: (n: Notation) => void;
  /** Nombre de una nota suelta ("C#4" → "Do#4"). */
  note: (name: string | null | undefined) => string;
  /** Texto libre con notas adentro (mensajes del profesor, descripciones de eventos…). */
  text: (value: string | null | undefined) => string;
}

const NotationContext = createContext<NotationContextValue>({
  notation: DEFAULT_NOTATION,
  setNotation: () => undefined,
  note: (name) => noteName(name, DEFAULT_NOTATION),
  text: (value) => convertNoteTokens(value, DEFAULT_NOTATION),
});

export function NotationProvider({ children }: { children: ReactNode }) {
  const [stored, setStored] = useStoredState<Notation>("vc.notation", DEFAULT_NOTATION);
  const notation: Notation = stored === "letters" ? "letters" : "solfege";
  const note = useCallback((name: string | null | undefined) => noteName(name, notation), [notation]);
  const text = useCallback((value: string | null | undefined) => convertNoteTokens(value, notation), [notation]);
  const value = useMemo(() => ({ notation, setNotation: setStored, note, text }), [notation, setStored, note, text]);
  return <NotationContext.Provider value={value}>{children}</NotationContext.Provider>;
}

export function useNotation(): NotationContextValue {
  return useContext(NotationContext);
}

/** Selector "Do Re Mi / C D E". */
export function NotationToggle() {
  const { notation, setNotation } = useNotation();
  return (
    <div className="segmented" role="group" aria-label="Notación de las notas">
      <button type="button" aria-pressed={notation === "solfege"} onClick={() => setNotation("solfege")}>
        Do Re Mi
      </button>
      <button type="button" aria-pressed={notation === "letters"} onClick={() => setNotation("letters")}>
        C D E
      </button>
    </div>
  );
}
