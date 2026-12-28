"""Melodía de referencia: fuentes y formato común.

La reproducción de la canción (YouTube) y su melodía de referencia son cosas
separadas: el enlace no da acceso al audio ni a las notas. La referencia la aporta
el usuario desde una fuente con derechos adecuados: MIDI, MusicXML, notas escritas a
mano, una grabación propia/autorizada ya analizada, o un archivo de audio de la canción
del que se extrae la voz (ver ``extract.py``).
"""
from __future__ import annotations

import io
import math
import xml.etree.ElementTree as ET
from typing import Optional

import mido
from pydantic import BaseModel, Field

from ..acoustics.features import name_to_midi
from ..acoustics.schema import VocalAnalysis

MIDI_MIN, MIDI_MAX = 24, 108  # C1–C8: fuera de eso no es una melodía cantable
MAX_NOTE_S = 60.0
MAX_TOTAL_S = 1800.0
MAX_NOTES = 5000


class MelodyNote(BaseModel):
    start_s: float = Field(ge=0)
    end_s: float
    midi: float


class ReferenceError(ValueError):
    pass


def _finish(notes: list[tuple[float, float, float]], offset_s: float = 0.0, transpose: int = 0) -> list[MelodyNote]:
    """Valida y normaliza: ordena, deja la melodía monofónica y aplica desfase y transporte."""
    if not math.isfinite(offset_s) or abs(offset_s) > MAX_TOTAL_S:
        raise ReferenceError("El desfase no es un número válido.")
    for start, end, midi in notes:
        if not all(math.isfinite(v) for v in (start, end, midi)):
            raise ReferenceError("La referencia tiene tiempos o alturas que no son números válidos.")
    raw = sorted(((s, e, m) for s, e, m in notes if e - s > 0.02), key=lambda n: n[0])
    if not raw:
        raise ReferenceError("La referencia no contiene notas.")
    if len(raw) > MAX_NOTES:
        raise ReferenceError("La referencia tiene demasiadas notas para un fragmento.")
    mono: list[list[float]] = []
    for start, end, midi in raw:  # monofónica: una nota termina cuando empieza la siguiente
        if mono and start < mono[-1][1]:
            mono[-1][1] = start
        mono.append([start, end, midi])
    out: list[MelodyNote] = []
    for start, end, midi in mono:
        if end - start <= 0.02:
            continue
        start, end, midi = round(start + offset_s, 3), round(end + offset_s, 3), midi + transpose
        if start < 0:
            raise ReferenceError("Con ese desfase la melodía empezaría antes del inicio del fragmento.")
        if end - start > MAX_NOTE_S or end > MAX_TOTAL_S:
            raise ReferenceError("La referencia tiene notas o una duración total demasiado largas.")
        if not MIDI_MIN <= midi <= MIDI_MAX:
            raise ReferenceError(f"La referencia tiene notas fuera del rango admitido (Do1–Do8): MIDI {midi:g}.")
        out.append(MelodyNote(start_s=start, end_s=end, midi=midi))
    if not out:
        raise ReferenceError("La referencia no contiene notas.")
    return out


def parse_manual(text: str, bpm: Optional[float] = None, offset_s: float = 0.0, transpose: int = 0) -> list[MelodyNote]:
    """Notas escritas a mano: ``La3:1 Si3:0.5 r:0.5 Do#4:2`` (o ``A3:1 B3:0.5 r:0.5 C#4:2``).

    La duración va en tiempos (negras) si se indica ``bpm``, o en segundos si no.
    ``r`` (o ``-``) es un silencio. Separadores: espacios, comas o saltos de línea.
    """
    if bpm is not None and not (math.isfinite(bpm) and bpm > 0):
        raise ReferenceError("El tempo (bpm) tiene que ser un número mayor que cero.")
    unit = 60.0 / bpm if bpm else 1.0
    t = 0.0
    notes: list[tuple[float, float, float]] = []
    for tok in text.replace(",", " ").replace(";", " ").split():
        name, _, dur = tok.partition(":")
        try:
            d = float(dur) * unit if dur else unit
            if not math.isfinite(d) or d <= 0 or d > MAX_NOTE_S:
                raise ValueError("duración inválida")
            if name.lower() not in ("r", "-", "s"):
                notes.append((t, t + d, float(name_to_midi(name))))
        except ValueError as e:
            raise ReferenceError(f"No entiendo '{tok}'. Formato: NOTA:DURACIÓN con duración mayor que cero, por ejemplo La3:1, A3:1 o r:0.5") from e
        t += d
    return _finish(notes, offset_s, transpose)


def parse_midi(data: bytes, offset_s: float = 0.0, transpose: int = 0, trim_leading: bool = True) -> list[MelodyNote]:
    """Archivo MIDI monofónico (si hay acordes, queda la nota que suena última).

    Se ignora la percusión (canal 10). Si el archivo tiene varias pistas se mezclan en una
    sola línea, así que conviene exportar solo la melodía.
    """
    if not data:
        raise ReferenceError("El archivo MIDI está vacío.")
    t = 0.0
    open_notes: dict[tuple[int, int], float] = {}
    notes: list[tuple[float, float, float]] = []
    try:
        mid = mido.MidiFile(file=io.BytesIO(data))
        if mid.type == 2:
            raise ReferenceError("No se admiten archivos MIDI de tipo 2; exportalo como tipo 0 o 1.")
        for msg in mid:  # iterar el archivo entrega los tiempos ya en segundos, respetando el tempo
            t += msg.time
            if msg.type not in ("note_on", "note_off") or msg.channel == 9:
                continue
            key = (msg.channel, msg.note)
            if key in open_notes:  # termina la nota abierta (note_off, o la misma nota vuelta a atacar)
                notes.append((open_notes.pop(key), t, float(msg.note)))
            if msg.type == "note_on" and msg.velocity > 0:
                open_notes[key] = t
    except ReferenceError:
        raise
    except Exception as e:  # mido lanza varios tipos según el daño del archivo
        detail = str(e) or type(e).__name__
        raise ReferenceError(f"No pude leer el MIDI ({detail}). ¿Es un archivo .mid válido y completo?") from e
    notes.extend((start, t, float(note)) for (_, note), start in open_notes.items())  # notas sin cerrar al final
    if not notes:
        raise ReferenceError("El archivo MIDI no tiene notas (fuera de la percusión).")
    if trim_leading:
        first = min(n[0] for n in notes)
        notes = [(s - first, e - first, m) for s, e, m in notes]
    return _finish(notes, offset_s, transpose)


def parse_musicxml(data: bytes, offset_s: float = 0.0, transpose: int = 0, bpm: Optional[float] = None) -> list[MelodyNote]:
    """MusicXML sin comprimir (score-partwise): primera parte, primera voz, con ligaduras."""
    try:
        root = ET.fromstring(data)
    except ET.ParseError as e:
        raise ReferenceError(f"No pude leer el MusicXML (¿está comprimido como .mxl?): {e}") from e
    part = root.find("part")
    if part is None:
        raise ReferenceError("El MusicXML no tiene partes (se espera score-partwise).")
    steps = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
    divisions, tempo, t = 1.0, float(bpm or 0.0), 0.0
    notes: list[list[float]] = []
    tied: Optional[list[float]] = None

    def seconds(el: ET.Element) -> float:
        d = float(el.findtext("duration") or 0)
        if d < 0:
            raise ValueError("duración negativa")
        return d / divisions * 60.0 / (tempo or 120.0)

    try:
        for measure in part.findall("measure"):
            for el in measure:
                if el.tag == "attributes" and el.findtext("divisions"):
                    divisions = float(el.findtext("divisions"))
                    if divisions <= 0:
                        raise ValueError("divisions debe ser mayor que cero")
                elif el.tag in ("direction", "sound") and not bpm:
                    snd = el if el.tag == "sound" else el.find("sound")
                    if snd is not None and snd.get("tempo"):  # los cambios de tempo valen desde ese punto
                        tempo = float(snd.get("tempo"))
                        if tempo <= 0:
                            raise ValueError("tempo debe ser mayor que cero")
                elif el.tag in ("backup", "forward"):
                    t += seconds(el) if el.tag == "forward" else -seconds(el)
                elif el.tag == "note":
                    if el.find("grace") is not None or el.find("chord") is not None or (el.findtext("voice") or "1") != "1":
                        continue
                    d = seconds(el)
                    pitch = el.find("pitch")
                    if pitch is not None:
                        midi = (int(pitch.findtext("octave")) + 1) * 12 + steps[pitch.findtext("step")] + int(float(pitch.findtext("alter") or 0))
                        ties = {x.get("type") for x in el.findall("tie")}
                        if tied is not None and "stop" in ties and tied[2] == midi:
                            tied[1] = t + d
                        else:
                            tied = [t, t + d, float(midi)]
                            notes.append(tied)
                        if "start" not in ties:
                            tied = None
                    t += d
    except (ValueError, TypeError, KeyError, ZeroDivisionError) as e:
        raise ReferenceError(f"El MusicXML tiene un valor que no pude interpretar ({e}).") from e
    return _finish([(s, e, m) for s, e, m in notes], offset_s, transpose)


def from_notes(notes: list[tuple[float, float, float]], transpose: int = 0) -> list[MelodyNote]:
    """Notas ya estructuradas (edición manual en la interfaz, o extraídas del audio de la canción)."""
    return _finish(notes, transpose=transpose)


def from_analysis(analysis: VocalAnalysis, playback_offset_s: float = 0.0, min_confidence: float = 0.5) -> list[MelodyNote]:
    """Referencia a partir de una grabación ya analizada (propia o autorizada).

    Cada nota detectada se redondea al semitono más cercano. Sirve, por ejemplo,
    para que el docente o el propio alumno grabe la melodía tocada o cantada.
    """
    notes = [
        (max(0.0, n.start_s + playback_offset_s), n.end_s + playback_offset_s, float(round(n.pitch_midi)))
        for n in analysis.notes
        if n.pitch_midi is not None and n.confidence >= min_confidence
    ]
    return _finish(notes)
