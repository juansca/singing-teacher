from __future__ import annotations

import io

import mido
import pytest

from vocalcoach.melody import reference as melody
from vocalcoach.pedagogy.library import get_library


def test_notas_escritas_a_mano():
    notes = melody.parse_manual("A3:1 B3:0.5 r:0.5 C#4:2", bpm=120, offset_s=1.0)
    assert [(n.start_s, n.end_s, n.midi) for n in notes] == [(1.0, 1.5, 57), (1.5, 1.75, 59), (2.0, 3.0, 61)]
    assert melody.parse_manual("Bb3:0.5, c4:1", transpose=-12)[0].midi == 46
    with pytest.raises(melody.ReferenceError):
        melody.parse_manual("r:1 r:2")
    with pytest.raises(melody.ReferenceError):
        melody.parse_manual("X4:1")


def test_midi_respeta_el_tempo_y_queda_monofonico():
    mid = mido.MidiFile(ticks_per_beat=480)
    track = mido.MidiTrack()
    mid.tracks.append(track)
    track.append(mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(120), time=0))
    track.append(mido.Message("note_on", note=60, velocity=80, time=480))  # empieza tras un tiempo de silencio
    track.append(mido.Message("note_on", note=64, velocity=80, time=480))  # se superpone con la anterior
    track.append(mido.Message("note_off", note=60, time=240))
    track.append(mido.Message("note_off", note=64, time=240))
    buf = io.BytesIO()
    mid.save(file=buf)
    notes = melody.parse_midi(buf.getvalue(), offset_s=2.0)
    assert [(n.start_s, n.end_s, n.midi) for n in notes] == [(2.0, 2.5, 60), (2.5, 3.0, 64)]
    with pytest.raises(melody.ReferenceError):
        melody.parse_midi(b"esto no es midi")


def test_musicxml_con_ligadura_y_silencio():
    xml = b"""<score-partwise><part id="P1">
      <measure number="1"><attributes><divisions>2</divisions></attributes>
        <direction><sound tempo="60"/></direction>
        <note><pitch><step>C</step><octave>4</octave></pitch><duration>2</duration><tie type="start"/></note>
        <note><pitch><step>C</step><octave>4</octave></pitch><duration>2</duration><tie type="stop"/></note>
        <note><rest/><duration>2</duration></note>
        <note><pitch><step>F</step><alter>1</alter><octave>4</octave></pitch><duration>1</duration></note>
      </measure></part></score-partwise>"""
    notes = melody.parse_musicxml(xml)
    assert [(n.start_s, n.end_s, n.midi) for n in notes] == [(0.0, 2.0, 60), (3.0, 3.5, 66)]


def test_base_de_conocimiento_declara_evidencia_y_fuentes(settings):
    lib = get_library(settings.skills_dir, settings.knowledge_dir)
    assert {"pitch-accuracy", "sustained-notes", "melodic-memory", "musical-interpretation", "intervention-selection"} <= set(lib.skills)
    for card in lib.cards.values():
        assert card.evidence, card.id
        for ref in card.sources:
            assert ref in lib.bibliography, f"{card.id} cita {ref}, que no está en la bibliografía verificada"
    for iv in lib.interventions.values():
        assert all(r in lib.bibliography for r in iv.principle_refs), iv.id
        assert all(f in lib.interventions for fs in iv.follow_ups.values() for f in fs), iv.id
    for entry in lib.bibliography.values():
        assert entry["status"] in ("verified", "partial") and entry["support"] in ("yes", "partial", "record-only")
    top = lib.search("la nota se cae al final, ¿es falta de apoyo?")[0]
    assert top["id"] == "deriva-final-de-nota" and top["sources"][0]["status"] == "verified"
    assert lib.search("me duele la garganta")[0]["id"] == "cuidado-vocal"
