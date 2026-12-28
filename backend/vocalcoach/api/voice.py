"""Endpoints de voz local (síntesis y reconocimiento). Ver vocalcoach/voice/."""
from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field

from ..config import Settings, get_settings
from ..voice.engine import MAX_TTS_CHARS, VoiceUnavailable, get_voice
from ..voice.text import split_sentences, spoken_text

router = APIRouter(prefix="/api/voice", tags=["voz"])


class SpeakIn(BaseModel):
    text: str = Field(min_length=1, max_length=MAX_TTS_CHARS * 4)
    voice: Optional[str] = None
    speed: float = Field(1.0, ge=0.6, le=1.6)


class SentencesIn(BaseModel):
    text: str = Field(min_length=1, max_length=20000)


@router.get("")
def voice_status(settings: Settings = Depends(get_settings)) -> dict[str, Any]:
    """Qué hay disponible. Si ``tts.ready`` o ``stt.ready`` es falso, la interfaz usa la voz del navegador."""
    return get_voice(settings).status()


@router.post("/install", status_code=202)
def voice_install(settings: Settings = Depends(get_settings)) -> dict[str, Any]:
    """Descarga en segundo plano la voz y el modelo de reconocimiento (~600 MB). Consultar el avance con GET /api/voice."""
    voice = get_voice(settings)
    st = voice.status()
    if not (st["tts"]["package_installed"] and st["stt"]["package_installed"]):
        raise HTTPException(503, st["install_hint"])
    voice.install_in_background()
    return voice.status()


@router.post("/sentences")
def voice_sentences(body: SentencesIn) -> dict[str, list[str]]:
    """Parte un texto en oraciones listas para leer, para pedir el audio de a una y empezar a hablar enseguida."""
    return {"sentences": [s for s in (spoken_text(x) for x in split_sentences(body.text)) if s]}


@router.post("/speak", response_class=Response, responses={200: {"content": {"audio/wav": {}}}})
def voice_speak(body: SpeakIn, settings: Settings = Depends(get_settings)) -> Response:
    """Lee un texto (idealmente una oración) y devuelve un WAV."""
    try:
        audio = get_voice(settings).speak(body.text, body.voice, body.speed)
    except VoiceUnavailable as e:
        raise HTTPException(503, str(e)) from e
    return Response(audio, media_type="audio/wav", headers={"Cache-Control": "no-store"})


@router.post("/transcribe")
def voice_transcribe(audio: UploadFile = File(..., description="Mensaje hablado en WAV"), hint: str = Form("", description="Contexto opcional, p. ej. el título de la canción"), settings: Settings = Depends(get_settings)) -> dict[str, Any]:
    """Transcribe un mensaje hablado para el profesor. No usar para tomas de canto."""
    data = audio.file.read(20 * 1024 * 1024)
    try:
        return get_voice(settings).transcribe(data, hint[:200])
    except VoiceUnavailable as e:
        raise HTTPException(503, str(e)) from e
