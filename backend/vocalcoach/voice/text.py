"""Prepara el texto del profesor para ser leído en voz alta."""
from __future__ import annotations

import re

SOLFEGE = {"C": "do", "D": "re", "E": "mi", "F": "fa", "G": "sol", "A": "la", "B": "si"}
_NOTE = re.compile(r"\b([A-G])([#♯b♭]?)(-?\d)\b")
_SENTENCE = re.compile(r"(?<=[.!?…])\s+(?=[A-ZÁÉÍÓÚÑ¡¿\"'(])")


def _note(m: re.Match) -> str:
    acc = {"#": " sostenido", "♯": " sostenido", "b": " bemol", "♭": " bemol"}.get(m.group(2), "")
    return SOLFEGE[m.group(1)] + acc


def spoken_text(text: str) -> str:
    """Quita lo que no se pronuncia bien: cifrado (E4 → mi), símbolos, markdown y emojis."""
    t = _NOTE.sub(_note, text)
    t = re.sub(r"[*_`#]+", "", t)
    t = t.replace("→", " a ").replace("±", "más o menos ").replace("%", " por ciento").replace("≥", " al menos ").replace("≤", " hasta ")
    t = re.sub(r"(?<=\d),(?=\d)", " coma ", t)
    t = re.sub(r"(?<![\w])-(?=\d)", "menos ", t)
    t = re.sub(r"(?<![\w])\+(?=\d)", "más ", t)
    t = re.sub(r"\bHz\b", "hercios", t)
    t = re.sub(r"\bdB\b", "decibeles", t)
    t = re.sub(r"\b(\d+)\s*s\b", r"\1 segundos", t)
    t = re.sub(r"[\U0001F000-\U0001FAFF☀-➿]", "", t)
    return re.sub(r"\s+", " ", t).strip()


def split_sentences(text: str, max_chars: int = 240) -> list[str]:
    """Oraciones para sintetizar de a una (así la primera empieza a sonar enseguida)."""
    out: list[str] = []
    for s in _SENTENCE.split(text.strip()):
        s = s.strip()
        while len(s) > max_chars:
            cut = s.rfind(",", 0, max_chars)
            cut = cut if cut > 40 else s.rfind(" ", 0, max_chars)
            cut = cut if cut > 0 else max_chars
            out.append(s[: cut + 1].strip())
            s = s[cut + 1 :].strip()
        if s:
            out.append(s)
    return out
