"use client";

import { useCallback, useEffect, useRef, useState } from "react";

/** Estado persistido en localStorage. Arranca con `initial` y lee lo guardado al montar. */
export function useStoredState<T>(key: string, initial: T): [T, (value: T) => void] {
  const [value, setValue] = useState<T>(initial);
  useEffect(() => {
    try {
      const raw = window.localStorage.getItem(key);
      if (raw !== null) setValue(JSON.parse(raw) as T);
    } catch {
      /* almacenamiento no disponible o valor corrupto */
    }
  }, [key]);
  const set = useCallback(
    (next: T) => {
      setValue(next);
      try {
        window.localStorage.setItem(key, JSON.stringify(next));
      } catch {
        /* sin almacenamiento: queda solo en memoria */
      }
    },
    [key],
  );
  return [value, set];
}

/** Referencia que siempre apunta al último valor (para callbacks de larga vida). */
export function useLatest<T>(value: T) {
  const ref = useRef(value);
  useEffect(() => {
    ref.current = value;
  });
  return ref;
}

export function errorMessage(e: unknown, fallback = "Algo salió mal."): string {
  return e instanceof Error && e.message ? e.message : fallback;
}
