"""Voz local: síntesis con Piper y reconocimiento con Whisper (faster-whisper).

Todo corre en esta máquina; ni el texto ni el audio salen a internet. Los modelos se
descargan una vez a ``DATA_DIR/models`` (``python -m vocalcoach.voice.setup``).
Las dependencias son opcionales (``pip install -e '.[voice]'``): sin ellas la API
informa que la voz local no está disponible y la interfaz usa la del navegador.
"""
from __future__ import annotations

import io
import logging
import threading
import wave
from pathlib import Path
from typing import Any, Optional

import librosa
import numpy as np
import soundfile as sf

from ..config import Settings

log = logging.getLogger("vocalcoach.voice")

# Vocabulario que orienta al reconocedor hacia el tema de la conversación.
STT_PROMPT = (
    "Clase de canto. Afinación, apoyo respiratorio, vibrato, nota sostenida, frase, estrofa, estribillo, fragmento, melodía de referencia. "
    "Órdenes: grabo, grabar, grabemos, otra vez, de nuevo, pausa, basta, pará, esperá, silencio, poné la canción, escuchar el fragmento, escuchar mi toma."
)
# Las órdenes de una sola palabra son lo que peor reconoce Whisper: se le sesga el vocabulario.
# Medido con voz sintética: de 2–5 a 9–10 órdenes reconocidas sobre 13, sin empeorar las frases normales.
STT_HOTWORDS = "grabo grabar grabemos otra vez de nuevo pausa basta pará esperá silencio poné la canción escuchar el fragmento escuchar mi toma"
MAX_SPEECH_SECONDS = 60
MAX_TTS_CHARS = 1200


class VoiceUnavailable(Exception):
    pass


def _installed(module: str) -> bool:
    try:
        __import__(module)
        return True
    except Exception:  # el paquete puede existir y fallar al cargar sus binarios
        return False


class LocalVoice:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.dir = settings.data_dir / "models"
        self._tts: dict[str, Any] = {}
        self._stt: Any = None
        self._lock = threading.Lock()
        self.downloading = False
        self.error = ""

    # ------------------------------------------------------------------ estado

    def _voice_path(self, name: str) -> Path:
        return self.dir / "piper" / f"{name}.onnx"

    def _stt_ready(self) -> bool:
        return (self.dir / "whisper" / f"models--Systran--faster-whisper-{self.settings.voice_stt_model}").exists()

    def installed_voices(self) -> list[str]:
        return sorted(p.stem for p in (self.dir / "piper").glob("*.onnx"))

    def status(self) -> dict[str, Any]:
        tts_pkg, stt_pkg = _installed("piper"), _installed("faster_whisper")
        s = self.settings
        return {
            "tts": {
                "engine": "piper",
                "package_installed": tts_pkg,
                "voice": s.voice_tts_voice,
                "ready": tts_pkg and self._voice_path(s.voice_tts_voice).exists(),
                "installed_voices": self.installed_voices(),
            },
            "stt": {"engine": "faster-whisper", "package_installed": stt_pkg, "model": s.voice_stt_model, "ready": stt_pkg and self._stt_ready()},
            "downloading": self.downloading,
            "error": self.error,
            "install_hint": "" if tts_pkg and stt_pkg else "Instalá las dependencias de voz: pip install -e 'backend[voice]' y luego python -m vocalcoach.voice.setup",
        }

    # ---------------------------------------------------------------- descarga

    def install(self, voices: Optional[list[str]] = None) -> None:
        """Descarga la voz y el modelo de reconocimiento (bloqueante; ~600 MB la primera vez)."""
        from faster_whisper import WhisperModel
        from piper.download_voices import download_voice

        self.downloading, self.error = True, ""
        try:
            (self.dir / "piper").mkdir(parents=True, exist_ok=True)
            for name in voices or [self.settings.voice_tts_voice]:
                if not self._voice_path(name).exists():
                    log.info("Descargando voz %s", name)
                    download_voice(name, self.dir / "piper")
            log.info("Preparando modelo de reconocimiento '%s'", self.settings.voice_stt_model)
            WhisperModel(self.settings.voice_stt_model, device="cpu", compute_type="int8", download_root=str(self.dir / "whisper"))
        except Exception as e:
            self.error = f"{type(e).__name__}: {e}"
            raise
        finally:
            self.downloading = False

    def install_in_background(self) -> None:
        if not self.downloading:
            threading.Thread(target=lambda: self._safe(self.install), daemon=True).start()

    def warm_up(self) -> None:
        """Carga en memoria lo que ya esté descargado, para que la primera respuesta no espere."""
        st = self.status()
        if st["tts"]["ready"]:
            self._safe(lambda: self._load_tts(self.settings.voice_tts_voice))
        if st["stt"]["ready"]:
            self._safe(self._load_stt)

    def _safe(self, fn) -> None:
        try:
            fn()
        except Exception as e:
            self.error = f"{type(e).__name__}: {e}"
            log.warning("Voz local: %s", self.error)

    # ---------------------------------------------------------------- síntesis

    def _load_tts(self, name: str) -> Any:
        with self._lock:
            if name not in self._tts:
                if not _installed("piper"):
                    raise VoiceUnavailable("Falta el paquete piper-tts.")
                path = self._voice_path(name)
                if not path.exists():
                    raise VoiceUnavailable(f"La voz '{name}' no está descargada.")
                from piper import PiperVoice

                self._tts[name] = PiperVoice.load(path)
                log.info("Voz cargada: %s", name)
            return self._tts[name]

    def speak(self, text: str, voice: Optional[str] = None, speed: float = 1.0) -> bytes:
        """Devuelve un WAV con el texto leído."""
        from .text import spoken_text

        text = spoken_text(text)[:MAX_TTS_CHARS]
        if not text:
            raise VoiceUnavailable("No hay texto para leer.")
        v = self._load_tts(voice or self.settings.voice_tts_voice)
        from piper import SynthesisConfig

        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            v.synthesize_wav(text, w, syn_config=SynthesisConfig(length_scale=1.0 / float(np.clip(speed, 0.6, 1.6))))
        return buf.getvalue()

    # ---------------------------------------------------------- reconocimiento

    def _load_stt(self) -> Any:
        with self._lock:
            if self._stt is None:
                if not _installed("faster_whisper"):
                    raise VoiceUnavailable("Falta el paquete faster-whisper.")
                if not self._stt_ready():
                    raise VoiceUnavailable("El modelo de reconocimiento no está descargado.")
                from faster_whisper import WhisperModel

                self._stt = WhisperModel(self.settings.voice_stt_model, device="cpu", compute_type="int8", download_root=str(self.dir / "whisper"))
                log.info("Reconocimiento cargado: %s", self.settings.voice_stt_model)
            return self._stt

    def transcribe(self, audio: bytes, hint: str = "") -> dict[str, Any]:
        """Transcribe HABLA (un mensaje para el profesor). El canto nunca pasa por acá."""
        try:
            y, sr = sf.read(io.BytesIO(audio), dtype="float32", always_2d=True)
        except Exception as e:
            raise VoiceUnavailable("No pude leer el audio (se espera WAV).") from e
        y = y.mean(axis=1)
        duration = len(y) / sr
        if duration > MAX_SPEECH_SECONDS:
            raise VoiceUnavailable(f"El mensaje de voz supera los {MAX_SPEECH_SECONDS} segundos.")
        if duration < 0.25 or not np.isfinite(y).all():
            return {"text": "", "duration_s": round(duration, 2), "no_speech": True}
        if sr != 16000:
            y = librosa.resample(y, orig_sr=sr, target_sr=16000)
        model = self._load_stt()
        # vad_filter descarta el silencio: sin él, Whisper "inventa" frases cuando nadie habla.
        segments, _info = model.transcribe(y, language="es", beam_size=3, vad_filter=True, initial_prompt=f"{STT_PROMPT} {hint}".strip(), hotwords=STT_HOTWORDS, condition_on_previous_text=False)
        text = " ".join(s.text.strip() for s in segments if s.no_speech_prob < 0.8).strip()
        return {"text": text, "duration_s": round(duration, 2), "no_speech": not text}


_instances: dict[str, LocalVoice] = {}


def get_voice(settings: Settings) -> LocalVoice:
    key = str(settings.data_dir)
    if key not in _instances:
        _instances[key] = LocalVoice(settings)
    return _instances[key]
