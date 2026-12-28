"""Descarga los modelos de voz local.

    python -m vocalcoach.voice.setup                 # voz y reconocimiento configurados
    python -m vocalcoach.voice.setup --voices es_AR-daniela-high es_MX-claude-high
    python -m vocalcoach.voice.setup --sample "Hola, soy tu profe de canto."   # además genera un WAV de prueba
"""
from __future__ import annotations

import argparse

from ..config import get_settings
from .engine import get_voice


def main() -> None:
    ap = argparse.ArgumentParser(description="Instala la voz local (Piper + Whisper).")
    ap.add_argument("--voices", nargs="*", help="Voces de Piper a descargar (por defecto, la configurada)")
    ap.add_argument("--sample", help="Texto para generar un WAV de prueba con cada voz")
    args = ap.parse_args()
    settings = get_settings()
    voice = get_voice(settings)
    voice.install(args.voices)
    st = voice.status()
    print(f"Voces instaladas: {', '.join(st['tts']['installed_voices'])}")
    print(f"Reconocimiento: {st['stt']['model']} ({'listo' if st['stt']['ready'] else 'falta'})")
    print(f"Modelos en {voice.dir}")
    if args.sample:
        for name in st["tts"]["installed_voices"]:
            out = voice.dir / f"muestra_{name}.wav"
            out.write_bytes(voice.speak(args.sample, name))
            print(f"Muestra: {out}")


if __name__ == "__main__":
    main()
