"""API HTTP del AI Vocal Coach."""
from __future__ import annotations

import logging
import math
import re
import shutil
import tempfile
import threading
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Iterator, Optional
from urllib.parse import parse_qs, urlparse

import numpy as np
from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..acoustics.align import RefNote
from ..acoustics.compare import AttemptComparison, compare_attempts
from ..acoustics.features import load_audio, midi_to_name
from ..acoustics.pipeline import ENGINE, analyze
from ..acoustics.schema import SCHEMA_VERSION
from ..agent.teacher import Trigger, teacher_respond
from ..config import Settings, get_settings
from ..melody import extract as melody_extract
from ..melody import reference as melody
from ..pedagogy.library import get_library
from ..progress.skill_model import compute_progress
from ..storage import db as m
from ..storage.files import audio_path, delete_attempt_files, load_analysis, save_analysis
from . import schemas as s
from .voice import router as voice_router
from ..voice.engine import get_voice

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("vocalcoach.api")

MAX_AUDIO_BYTES = 60 * 1024 * 1024
MAX_AUDIO_SECONDS = 300
# shortcut: m4a/aac necesitan ffmpeg, que la app no exige; sumarlos si se instala.
SONG_SUFFIXES = (".mp3", ".wav", ".flac", ".ogg")


def _warm_up() -> None:
    """La primera llamada al estimador de F0 compila código (numba) y tarda ~15 s."""
    analyze(np.zeros(22050, dtype=np.float32), 22050)
    log.info("Motor acústico listo")


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    get_library(settings.skills_dir, settings.knowledge_dir)
    threading.Thread(target=_warm_up, daemon=True).start()
    threading.Thread(target=get_voice(settings).warm_up, daemon=True).start()
    log.info("Datos en %s · profesor: %s", settings.data_dir, "LLM " + settings.llm_model if settings.llm_enabled() else "básico (sin credenciales)")
    yield


app = FastAPI(title="AI Vocal Coach", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in get_settings().cors_origins.split(",") if o.strip()],
    allow_methods=["*"],
    allow_headers=["*"],
)


app.include_router(voice_router)


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    """422 con el detalle de validación, sin repetir el valor recibido (un NaN no se puede serializar)."""
    detail = [{"loc": list(e.get("loc", ())), "msg": e.get("msg", ""), "type": e.get("type", "")} for e in exc.errors()]
    return JSONResponse(status_code=422, content={"detail": detail})


def get_db(settings: Settings = Depends(get_settings)) -> Iterator[Session]:
    with m.get_sessionmaker(settings.database_url)() as db:
        yield db


def _get(db: Session, model, id_: int, what: str):
    obj = db.get(model, id_) if 0 < id_ < 2**62 else None  # fuera de ese rango SQLite no puede ni buscarlo
    if obj is None:
        raise HTTPException(404, f"No existe {what} {id_}")
    return obj


YOUTUBE_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com", "www.youtube-nocookie.com"}
_VIDEO_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")


def video_id_from_url(url: str) -> str:
    """Id del video de un enlace https de YouTube; cadena vacía si no es un enlace válido."""
    try:
        u = urlparse(url.strip())
    except ValueError:
        return ""
    host = (u.hostname or "").lower()
    if u.scheme != "https":
        return ""
    candidate = ""
    if host == "youtu.be":
        candidate = u.path.strip("/").split("/")[0]
    elif host in YOUTUBE_HOSTS:
        parts = [x for x in u.path.split("/") if x]
        if parts[:1] == ["watch"]:
            candidate = (parse_qs(u.query).get("v") or [""])[0]
        elif len(parts) >= 2 and parts[0] in ("embed", "shorts", "live", "v"):
            candidate = parts[1]
    return candidate if _VIDEO_ID.match(candidate) else ""


def _abandon_active_interventions(db: Session, fragment_id: int) -> None:
    """Si cambia la referencia de un fragmento, sus intervenciones activas ya no se pueden evaluar."""
    for iv in db.execute(select(m.Intervention).where(m.Intervention.fragment_id == fragment_id, m.Intervention.status == "active")).scalars():
        iv.status = "abandoned"


# ------------------------------------------------------------------ serialización


def fragment_out(f: m.Fragment) -> s.FragmentOut:
    return s.FragmentOut(
        id=f.id, song_id=f.song_id, label=f.label, start_s=f.start_s, end_s=f.end_s,
        has_reference=f.reference is not None, reference_source=f.reference.source if f.reference else None, attempts_count=len(f.attempts),
    )


def song_out(song: m.Song) -> s.SongOut:
    last = max((sess.started_at for sess in song.sessions), default=None)
    return s.SongOut(
        id=song.id, title=song.title, youtube_url=song.youtube_url, video_id=song.video_id, created_at=song.created_at,
        fragments=[fragment_out(f) for f in song.fragments], sessions_count=len(song.sessions), last_practiced=last,
    )


def session_out(sess: m.PracticeSession) -> s.SessionOut:
    return s.SessionOut(id=sess.id, song_id=sess.song_id, song_title=sess.song.title, goal=sess.goal, notes=sess.notes, started_at=sess.started_at, attempts_count=len(sess.attempts))


def attempt_out(a: m.Attempt) -> s.AttemptOut:
    return s.AttemptOut(
        id=a.id, session_id=a.session_id, fragment_id=a.fragment_id, fragment_label=a.fragment.label, created_at=a.created_at,
        playback_offset_s=a.playback_offset_s, has_audio=a.has_audio, has_reference=a.has_reference, quality=a.quality,
        summary=a.summary, event_counts=a.event_counts,
    )


def intervention_out(i: m.Intervention) -> s.InterventionOut:
    return s.InterventionOut.model_validate(i, from_attributes=True)


def message_out(msg: m.Message) -> s.MessageOut:
    return s.MessageOut.model_validate(msg, from_attributes=True)


def reference_out(ref: m.Reference) -> s.ReferenceOut:
    return s.ReferenceOut(
        fragment_id=ref.fragment_id, source=ref.source,
        notes=[s.RefNoteIO(start_s=n["start_s"], end_s=n["end_s"], midi=n["midi"], name=midi_to_name(n["midi"])) for n in ref.notes],
    )


# ----------------------------------------------------------------------- general


@app.get("/api/health", response_model=s.Health)
def health(settings: Settings = Depends(get_settings)):
    lib = get_library(settings.skills_dir, settings.knowledge_dir)
    llm = settings.llm_enabled()
    return s.Health(status="ok", teacher_mode="llm" if llm else "basic", llm_model=settings.llm_model if llm else None, engine=ENGINE, analysis_schema_version=SCHEMA_VERSION, skills=list(lib.skills))


@app.get("/api/profile", response_model=s.ProfileIO)
def get_profile(db: Session = Depends(get_db)):
    return s.ProfileIO.model_validate(m.get_profile(db), from_attributes=True)


@app.put("/api/profile", response_model=s.ProfileIO)
def put_profile(body: s.ProfileIO, db: Session = Depends(get_db)):
    p = m.get_profile(db)
    p.name, p.goals, p.teacher_indications, p.preferences = body.name, body.goals, body.teacher_indications, body.preferences
    db.commit()
    return body


# --------------------------------------------------------------------- canciones


@app.get("/api/songs", response_model=list[s.SongOut])
def list_songs(db: Session = Depends(get_db)):
    return [song_out(x) for x in db.execute(select(m.Song).order_by(m.Song.id.desc())).scalars()]


@app.post("/api/songs", response_model=s.SongOut, status_code=201)
def create_song(body: s.SongIn, db: Session = Depends(get_db)):
    vid = video_id_from_url(body.youtube_url) if body.youtube_url else ""
    if body.youtube_url and not vid:
        raise HTTPException(422, "No reconozco ese enlace de YouTube (tiene que ser un enlace https de youtube.com o youtu.be).")
    song = m.Song(title=body.title, youtube_url=body.youtube_url, video_id=vid)
    db.add(song)
    db.commit()
    return song_out(song)


@app.get("/api/songs/{song_id}", response_model=s.SongOut)
def get_song(song_id: int, db: Session = Depends(get_db)):
    return song_out(_get(db, m.Song, song_id, "la canción"))


@app.delete("/api/songs/{song_id}", status_code=204)
def delete_song(song_id: int, db: Session = Depends(get_db), settings: Settings = Depends(get_settings)):
    song = _get(db, m.Song, song_id, "la canción")
    for sess in song.sessions:
        for a in sess.attempts:
            delete_attempt_files(settings, a.id)
    db.delete(song)
    db.commit()


@app.post("/api/songs/{song_id}/fragments", response_model=s.FragmentOut, status_code=201)
def create_fragment(song_id: int, body: s.FragmentIn, db: Session = Depends(get_db)):
    _get(db, m.Song, song_id, "la canción")
    if body.end_s <= body.start_s:
        raise HTTPException(422, "El fragmento debe terminar después de empezar.")
    f = m.Fragment(song_id=song_id, label=body.label, start_s=body.start_s, end_s=body.end_s)
    db.add(f)
    db.commit()
    return fragment_out(f)


@app.put("/api/fragments/{fragment_id}", response_model=s.FragmentOut)
def update_fragment(fragment_id: int, body: s.FragmentIn, db: Session = Depends(get_db)):
    f = _get(db, m.Fragment, fragment_id, "el fragmento")
    if body.end_s <= body.start_s:
        raise HTTPException(422, "El fragmento debe terminar después de empezar.")
    f.label, f.start_s, f.end_s = body.label, body.start_s, body.end_s
    db.commit()
    return fragment_out(f)


@app.delete("/api/fragments/{fragment_id}", status_code=204)
def delete_fragment(fragment_id: int, db: Session = Depends(get_db), settings: Settings = Depends(get_settings)):
    f = _get(db, m.Fragment, fragment_id, "el fragmento")
    for a in f.attempts:
        delete_attempt_files(settings, a.id)
        for msg in db.execute(select(m.Message).where(m.Message.attempt_id == a.id)).scalars():
            db.delete(msg)
    for iv in db.execute(select(m.Intervention).where(m.Intervention.fragment_id == fragment_id)).scalars():
        db.delete(iv)
    db.delete(f)
    db.commit()


# -------------------------------------------------------- melodía de referencia


def _store_reference(db: Session, fragment: m.Fragment, source: str, notes: list[melody.MelodyNote]) -> s.ReferenceOut:
    if fragment.reference is not None:
        db.delete(fragment.reference)
        db.flush()
    _abandon_active_interventions(db, fragment.id)
    ref = m.Reference(fragment_id=fragment.id, source=source, notes=[n.model_dump() for n in notes])
    db.add(ref)
    db.commit()
    log.info("Referencia de fragmento %s: %s notas (%s)", fragment.id, len(notes), source)
    return reference_out(ref)


@app.get("/api/fragments/{fragment_id}/reference", response_model=s.ReferenceOut)
def get_reference(fragment_id: int, db: Session = Depends(get_db)):
    f = _get(db, m.Fragment, fragment_id, "el fragmento")
    if f.reference is None:
        raise HTTPException(404, "Este fragmento no tiene melodía de referencia.")
    return reference_out(f.reference)


@app.put("/api/fragments/{fragment_id}/reference", response_model=s.ReferenceOut)
def put_reference_notes(fragment_id: int, body: s.ReferenceNotesIn, db: Session = Depends(get_db)):
    """Guarda notas ya estructuradas (edición manual en la interfaz)."""
    f = _get(db, m.Fragment, fragment_id, "el fragmento")
    try:
        notes = melody.from_notes([(n.start_s, n.end_s, n.midi) for n in body.notes])
    except melody.ReferenceError as e:
        raise HTTPException(422, str(e)) from e
    return _store_reference(db, f, "manual", notes)


@app.post("/api/fragments/{fragment_id}/reference/text", response_model=s.ReferenceOut)
def put_reference_text(fragment_id: int, body: s.ReferenceTextIn, db: Session = Depends(get_db)):
    """Notas escritas a mano: ``A3:1 B3:0.5 r:0.5 C#4:2`` (tiempos si hay bpm, segundos si no)."""
    f = _get(db, m.Fragment, fragment_id, "el fragmento")
    try:
        notes = melody.parse_manual(body.text, body.bpm, body.offset_s, body.transpose)
    except melody.ReferenceError as e:
        raise HTTPException(422, str(e)) from e
    return _store_reference(db, f, "manual", notes)


@app.post("/api/fragments/{fragment_id}/reference/file", response_model=s.ReferenceOut)
def put_reference_file(fragment_id: int, file: UploadFile = File(...), offset_s: float = Form(0.0), transpose: int = Form(0), db: Session = Depends(get_db)):
    """Importa un archivo MIDI (.mid), MusicXML sin comprimir (.musicxml/.xml) o el audio de la canción.

    Con audio (mp3, wav, flac, ogg) se extrae la melodía cantada del tramo del fragmento. El archivo
    tiene que ser la canción completa; ``offset_s`` es cuántos segundos más tarde suena en el video que
    en el archivo (0 si coinciden).
    """
    f = _get(db, m.Fragment, fragment_id, "el fragmento")
    name = (file.filename or "").lower()
    if name.endswith(SONG_SUFFIXES):
        return _store_reference(db, f, "audio", _reference_from_song(f, file, Path(name).suffix, offset_s, transpose))
    data = file.file.read(5 * 1024 * 1024)
    try:
        if name.endswith((".mid", ".midi")) or data[:4] == b"MThd":
            notes, source = melody.parse_midi(data, offset_s, transpose), "midi"
        elif name.endswith((".musicxml", ".xml")):
            notes, source = melody.parse_musicxml(data, offset_s, transpose), "musicxml"
        else:
            raise melody.ReferenceError("Formato no soportado: usá .mid, .musicxml o el audio de la canción (.mp3, .wav, .flac, .ogg)")
    except melody.ReferenceError as e:
        raise HTTPException(422, str(e)) from e
    return _store_reference(db, f, source, notes)


def _reference_from_song(f: m.Fragment, file: UploadFile, suffix: str, offset_s: float, transpose: int) -> list[melody.MelodyNote]:
    start = f.start_s - offset_s
    if not (math.isfinite(start) and start >= 0):
        raise HTTPException(422, "Con ese desfase el fragmento empezaría antes del inicio del archivo de audio.")
    with tempfile.NamedTemporaryFile(suffix=suffix) as tmp:  # el audio de la canción no se guarda
        shutil.copyfileobj(file.file, tmp)
        tmp.flush()
        if tmp.tell() > MAX_AUDIO_BYTES:
            raise HTTPException(413, "El archivo de audio es demasiado grande (máximo 60 MB).")
        try:
            return melody.from_notes(melody_extract.notes_from_song(tmp.name, start, f.end_s - offset_s), transpose)
        except melody_extract.MelodyUnavailable as e:
            raise HTTPException(503, str(e)) from e
        except melody.ReferenceError as e:
            raise HTTPException(422, str(e)) from e


@app.post("/api/fragments/{fragment_id}/reference/from-video", response_model=s.ReferenceOut)
def put_reference_from_video(fragment_id: int, db: Session = Depends(get_db), settings: Settings = Depends(get_settings)):
    """Saca la melodía cantada del tramo del fragmento, del audio del video de YouTube de la canción."""
    f = _get(db, m.Fragment, fragment_id, "el fragmento")
    if not f.song.video_id:
        raise HTTPException(422, "Esta canción no tiene un enlace de YouTube: subí el archivo de audio.")
    try:
        notes = melody.from_notes(melody_extract.notes_from_video(f.song.video_id, settings.data_dir / "songs", f.start_s, f.end_s))
    except melody_extract.MelodyUnavailable as e:
        raise HTTPException(503, str(e)) from e
    except melody.ReferenceError as e:
        raise HTTPException(422, str(e)) from e
    return _store_reference(db, f, "audio", notes)


@app.post("/api/fragments/{fragment_id}/reference/from-attempt/{attempt_id}", response_model=s.ReferenceOut)
def put_reference_from_attempt(fragment_id: int, attempt_id: int, db: Session = Depends(get_db), settings: Settings = Depends(get_settings)):
    """Usa una grabación propia o autorizada (ya analizada) como melodía de referencia."""
    f = _get(db, m.Fragment, fragment_id, "el fragmento")
    a = _get(db, m.Attempt, attempt_id, "el intento")
    analysis = load_analysis(settings, attempt_id)
    if a.fragment_id != fragment_id or analysis is None:
        raise HTTPException(422, "El intento no pertenece a este fragmento.")
    try:
        notes = melody.from_analysis(analysis, a.playback_offset_s or 0.0)
    except melody.ReferenceError as e:
        raise HTTPException(422, str(e)) from e
    return _store_reference(db, f, "grabación", notes)


@app.delete("/api/fragments/{fragment_id}/reference", status_code=204)
def delete_reference(fragment_id: int, db: Session = Depends(get_db)):
    f = _get(db, m.Fragment, fragment_id, "el fragmento")
    if f.reference is not None:
        db.delete(f.reference)
        _abandon_active_interventions(db, fragment_id)
        db.commit()


# ----------------------------------------------------------------------- sesiones


@app.post("/api/sessions", response_model=s.SessionOut, status_code=201)
def create_session(body: s.SessionIn, db: Session = Depends(get_db)):
    _get(db, m.Song, body.song_id, "la canción")
    sess = m.PracticeSession(song_id=body.song_id, goal=body.goal.strip())
    db.add(sess)
    db.commit()
    return session_out(sess)


@app.get("/api/sessions", response_model=list[s.SessionOut])
def list_sessions(song_id: Optional[int] = Query(None, ge=1, lt=2**62), limit: int = Query(30, ge=1, le=200), db: Session = Depends(get_db)):
    q = select(m.PracticeSession).order_by(m.PracticeSession.id.desc()).limit(limit)
    if song_id is not None:
        q = q.where(m.PracticeSession.song_id == song_id)
    return [session_out(x) for x in db.execute(q).scalars()]


@app.get("/api/sessions/{session_id}", response_model=s.SessionDetail)
def get_session(session_id: int, db: Session = Depends(get_db)):
    sess = _get(db, m.PracticeSession, session_id, "la sesión")
    return s.SessionDetail(
        session=session_out(sess), song=song_out(sess.song), messages=[message_out(x) for x in sess.messages],
        attempts=[attempt_out(a) for a in sess.attempts], interventions=[intervention_out(i) for i in sess.interventions],
    )


@app.delete("/api/sessions/{session_id}", status_code=204)
def delete_session(session_id: int, db: Session = Depends(get_db), settings: Settings = Depends(get_settings)):
    sess = _get(db, m.PracticeSession, session_id, "la sesión")
    for a in sess.attempts:
        delete_attempt_files(settings, a.id)
    db.delete(sess)
    db.commit()


# ----------------------------------------------------------------------- intentos


@app.post("/api/sessions/{session_id}/attempts", response_model=s.AttemptDetail, status_code=201)
def create_attempt(
    session_id: int,
    audio: UploadFile = File(..., description="Grabación en WAV (PCM), tal como la genera la interfaz"),
    fragment_id: int = Form(...),
    playback_offset_s: Optional[float] = Form(None, description="Tiempo del fragmento en t=0 de la grabación; omitir si se cantó sin reproducción"),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    sess = _get(db, m.PracticeSession, session_id, "la sesión")
    fragment = _get(db, m.Fragment, fragment_id, "el fragmento")
    if fragment.song_id != sess.song_id:
        raise HTTPException(422, "El fragmento no pertenece a la canción de esta sesión.")
    if playback_offset_s is not None and not (math.isfinite(playback_offset_s) and abs(playback_offset_s) <= 86400):
        raise HTTPException(422, "playback_offset_s no es un tiempo válido.")

    attempt = m.Attempt(session_id=session_id, fragment_id=fragment_id, playback_offset_s=playback_offset_s)
    db.add(attempt)
    db.flush()
    path = audio_path(settings, attempt.id)
    try:
        with path.open("wb") as out:
            shutil.copyfileobj(audio.file, out)
        if path.stat().st_size > MAX_AUDIO_BYTES:
            raise HTTPException(413, "La grabación es demasiado grande.")
        try:
            y, sr = load_audio(str(path))
        except Exception as e:
            raise HTTPException(422, "No pude leer el audio. Se espera un archivo WAV.") from e
        if len(y) / sr > MAX_AUDIO_SECONDS:
            raise HTTPException(413, f"La grabación supera los {MAX_AUDIO_SECONDS // 60} minutos.")
        if len(y) / sr < 0.5:
            raise HTTPException(422, "La grabación es demasiado corta.")

        ref_notes = None
        if fragment.reference is not None:
            shift = playback_offset_s or 0.0
            ref_notes = [RefNote(n["start_s"] - shift, n["end_s"] - shift, n["midi"]) for n in fragment.reference.notes]
        analysis = analyze(
            y, sr, reference=ref_notes, reference_source=fragment.reference.source if fragment.reference else None,
            analysis_id=f"attempt-{attempt.id}", anchor_first_onset=playback_offset_s is None,
        )
    except Exception:
        # Cualquier falla (también una inesperada del análisis) deja todo como estaba:
        # sin fila a medias y sin grabación huérfana en disco.
        db.rollback()
        path.unlink(missing_ok=True)
        raise

    save_analysis(settings, attempt.id, analysis)
    counts: dict[str, int] = {}
    for e in analysis.events:
        counts[e.type] = counts.get(e.type, 0) + 1
    attempt.has_reference = analysis.reference.available
    attempt.quality = analysis.quality.level
    attempt.summary = analysis.summary.model_dump(exclude_none=True)
    attempt.event_counts = counts
    number = len(sess.attempts)
    db.add(m.Message(session_id=session_id, role="event", attempt_id=attempt.id, content=f"Intento {number} grabado ({fragment.label})."))
    db.commit()
    log.info("Intento %s: %.1f s, %s notas, %s eventos, calidad %s", attempt.id, analysis.summary.duration_s, analysis.summary.n_notes, len(analysis.events), analysis.quality.level)
    return s.AttemptDetail(attempt=attempt_out(attempt), analysis=analysis)


@app.get("/api/attempts/{attempt_id}", response_model=s.AttemptDetail)
def get_attempt(attempt_id: int, db: Session = Depends(get_db), settings: Settings = Depends(get_settings)):
    a = _get(db, m.Attempt, attempt_id, "el intento")
    analysis = load_analysis(settings, attempt_id)
    if analysis is None:
        raise HTTPException(404, "El análisis de este intento fue eliminado.")
    return s.AttemptDetail(attempt=attempt_out(a), analysis=analysis)


@app.get("/api/attempts/{attempt_id}/audio")
def get_attempt_audio(attempt_id: int, db: Session = Depends(get_db), settings: Settings = Depends(get_settings)):
    _get(db, m.Attempt, attempt_id, "el intento")
    path = audio_path(settings, attempt_id)
    if not path.exists():
        raise HTTPException(404, "La grabación de este intento fue eliminada.")
    return FileResponse(path, media_type="audio/wav")


@app.delete("/api/attempts/{attempt_id}", status_code=204)
def delete_attempt(attempt_id: int, audio_only: bool = Query(False, description="Borra solo la grabación y conserva las métricas"), db: Session = Depends(get_db), settings: Settings = Depends(get_settings)):
    a = _get(db, m.Attempt, attempt_id, "el intento")
    delete_attempt_files(settings, attempt_id, audio_only=audio_only)
    if audio_only:
        a.has_audio = False
    else:
        for msg in db.execute(select(m.Message).where(m.Message.attempt_id == attempt_id)).scalars():
            db.delete(msg)
        for iv in db.execute(select(m.Intervention).where(m.Intervention.source_attempt_id == attempt_id)).scalars():
            db.delete(iv)
        # Una intervención que se evaluó con esta toma vuelve a quedar pendiente (su origen sigue existiendo).
        for iv in db.execute(select(m.Intervention).where(m.Intervention.evaluated_attempt_id == attempt_id, m.Intervention.source_attempt_id != attempt_id)).scalars():
            other_active = db.execute(select(m.Intervention.id).where(m.Intervention.session_id == iv.session_id, m.Intervention.status == "active")).first()
            iv.status, iv.verdict, iv.result, iv.evaluated_attempt_id = ("abandoned" if other_active else "active"), "", {}, None
        db.delete(a)
    db.commit()


@app.get("/api/compare", response_model=AttemptComparison)
def compare(before: int, after: int, db: Session = Depends(get_db), settings: Settings = Depends(get_settings)):
    a, b = _get(db, m.Attempt, before, "el intento"), _get(db, m.Attempt, after, "el intento")
    if a.fragment_id != b.fragment_id:
        raise HTTPException(422, "Solo se pueden comparar intentos del mismo fragmento.")
    xa, xb = load_analysis(settings, before), load_analysis(settings, after)
    if xa is None or xb is None:
        raise HTTPException(404, "Falta el análisis de alguno de los intentos.")
    return compare_attempts(xa, xb)


# ----------------------------------------------------------------------- profesor


@app.post("/api/sessions/{session_id}/messages", response_model=s.TeacherTurn)
def post_message(session_id: int, body: s.MessageIn, db: Session = Depends(get_db), settings: Settings = Depends(get_settings)):
    """Un turno del profesor: responde a un mensaje del alumno o da feedback sobre un intento."""
    sess = _get(db, m.PracticeSession, session_id, "la sesión")
    user_msg = None
    reply = None
    if body.attempt_id is not None:
        a = _get(db, m.Attempt, body.attempt_id, "el intento")
        if a.session_id != session_id:
            raise HTTPException(422, "El intento no pertenece a esta sesión.")
        trigger = Trigger(kind="attempt", attempt_id=a.id, spoken=body.spoken)
        if not body.force:  # pedir dos veces la devolución de la misma toma no genera otra ni otra intervención
            reply = db.execute(select(m.Message).where(m.Message.attempt_id == a.id, m.Message.role == "teacher").order_by(m.Message.id.desc())).scalars().first()
    elif body.text.strip():
        trigger = Trigger(kind="message", text=body.text.strip(), spoken=body.spoken)
        # Se guarda antes que la respuesta para que quede primero en la conversación;
        # el profesor lo recibe como mensaje actual, no repetido en el historial.
        user_msg = m.Message(session_id=session_id, role="user", content=trigger.text)
        db.add(user_msg)
        db.commit()
        db.refresh(sess)
    else:
        raise HTTPException(422, "Enviá un texto o un attempt_id.")
    if reply is None:
        reply = teacher_respond(db, settings, sess, trigger)
    db.refresh(sess)
    return s.TeacherTurn(
        user_message=message_out(user_msg) if user_msg else None,
        message=message_out(reply),
        interventions=[intervention_out(i) for i in sess.interventions],
    )


@app.get("/api/progress")
def progress(song_id: Optional[int] = Query(None, ge=1, lt=2**62), db: Session = Depends(get_db), settings: Settings = Depends(get_settings)):
    return compute_progress(db, song_id, get_library(settings.skills_dir, settings.knowledge_dir))


# --------------------------------------------------------------------- privacidad


@app.delete("/api/data", status_code=204)
def delete_all_data(db: Session = Depends(get_db), settings: Settings = Depends(get_settings)):
    """Borra todo: grabaciones, análisis, sesiones, canciones y perfil."""
    for model in (m.Message, m.Intervention, m.Attempt, m.PracticeSession, m.Reference, m.Fragment, m.Song, m.Profile):
        for row in db.execute(select(model)).scalars():
            db.delete(row)
    db.commit()
    for d in (settings.audio_dir, settings.analysis_dir):
        for f in d.glob("*"):
            f.unlink()
    log.info("Se eliminaron todos los datos del usuario")
