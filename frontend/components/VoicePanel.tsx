"use client";

import { useEffect, useState } from "react";

import { api } from "@/lib/api";
import { COMMAND_HELP } from "@/lib/commands";
import { errorMessage } from "@/lib/hooks";
import { voiceLabel } from "@/lib/localVoice";
import type { HybridVoiceProvider, VoiceSettings } from "@/lib/localVoice";
import type { VoiceStatus } from "@/lib/types";
import type { VoiceEngine } from "@/lib/voice";

interface Props {
  voice: HybridVoiceProvider;
  status: VoiceStatus | null;
  onStatus: (status: VoiceStatus) => void;
  settings: VoiceSettings;
  onSettings: (settings: VoiceSettings) => void;
  /** Leer en voz alta las respuestas (sin manos libres). */
  readAloud: boolean;
  onReadAloud: (on: boolean) => void;
  conversationOn: boolean;
  /** Mientras se canta o suena la canción no se prueba la voz. */
  disabled: boolean;
  onClose: () => void;
}

const ENGINE_TEXT: Record<VoiceEngine, string> = { local: "local, en esta computadora", browser: "del navegador", none: "no disponible" };

export default function VoicePanel({ voice, status, onStatus, settings, onSettings, readAloud, onReadAloud, conversationOn, disabled, onClose }: Props) {
  const [testing, setTesting] = useState(false);
  const [error, setError] = useState("");
  const [installing, setInstalling] = useState(false);

  const tts = voice.ttsEngine;
  const stt = voice.sttEngine;
  const localReady = Boolean(status?.tts.ready && status?.stt.ready);
  const downloading = Boolean(status?.downloading) || installing;
  const canInstall = Boolean(status && status.tts.package_installed && status.stt.package_installed && !localReady);

  // Mientras se descarga la voz local se consulta el avance.
  useEffect(() => {
    if (!status?.downloading) return;
    const timer = window.setInterval(() => {
      api
        .voiceStatus()
        .then(onStatus)
        .catch(() => undefined);
    }, 2000);
    return () => window.clearInterval(timer);
  }, [status?.downloading, onStatus]);

  const test = async () => {
    setError("");
    setTesting(true);
    try {
      await voice.speak("Hola, soy tu profesor de canto. Cuando quieras, cantamos.");
    } catch (e) {
      setError(errorMessage(e, "No pude reproducir la voz."));
    } finally {
      setTesting(false);
    }
  };

  const install = async () => {
    setError("");
    setInstalling(true);
    try {
      onStatus(await api.voiceInstall());
    } catch (e) {
      setError(errorMessage(e, "No pude iniciar la descarga."));
    } finally {
      setInstalling(false);
    }
  };

  return (
    <div className="voice-panel" role="region" aria-label="Ajustes de voz">
      <div className="row between">
        <h3>Voz</h3>
        <button type="button" className="btn small ghost" onClick={onClose}>
          Cerrar
        </button>
      </div>

      <p className="small muted">
        Voz del profesor: <strong>{ENGINE_TEXT[tts]}</strong>
        {tts === "local" && status ? ` · ${voiceLabel(settings.voice ?? status.tts.voice)}` : ""}. Dictado: <strong>{ENGINE_TEXT[stt]}</strong>
        {stt === "local" && status ? ` · ${status.stt.engine} ${status.stt.model}` : ""}.
      </p>

      <label className="switch">
        <input type="checkbox" checked={readAloud || conversationOn} disabled={conversationOn || tts === "none"} onChange={(e) => onReadAloud(e.target.checked)} />
        Voz del profesor: leer las respuestas en voz alta
      </label>
      {conversationOn && <p className="tiny faint">En el modo conversación las respuestas siempre se leen.</p>}

      {tts === "local" && status && (
        <div className="voice-grid">
          <label className="field">
            <span>Voz</span>
            <select value={settings.voice ?? status.tts.voice} onChange={(e) => onSettings({ ...settings, voice: e.target.value })}>
              {status.tts.installed_voices.map((v) => (
                <option key={v} value={v}>
                  {voiceLabel(v)}
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            <span>
              Velocidad <span className="hint num">{settings.speed.toFixed(2).replace(".", ",")}×</span>
            </span>
            <input type="range" min={0.6} max={1.6} step={0.05} value={settings.speed} onChange={(e) => onSettings({ ...settings, speed: Number(e.target.value) })} />
          </label>
        </div>
      )}

      {tts !== "none" && (
        <div className="row">
          {testing ? (
            <button
              type="button"
              className="btn small"
              onClick={() => {
                voice.cancelSpeech();
                setTesting(false);
              }}
            >
              ❚❚ Detener
            </button>
          ) : (
            <button type="button" className="btn small" onClick={() => void test()} disabled={disabled}>
              ▶ Probar voz
            </button>
          )}
        </div>
      )}

      <label className="switch">
        <input type="checkbox" checked={settings.bargeIn} disabled={stt !== "local"} onChange={(e) => onSettings({ ...settings, bargeIn: e.target.checked })} />
        Interrumpir al profesor hablándole
      </label>
      <p className="tiny faint">
        {stt === "local"
          ? "Pensado para auriculares. Si usás parlantes, apagalo para que el profesor no se interrumpa con su propia voz."
          : "Solo funciona con el dictado local."}
      </p>

      {!localReady && (
        <div className="note">
          {downloading ? (
            <span className="row" style={{ gap: 8 }}>
              <span className="spinner" aria-hidden="true" /> Descargando la voz local… Puede tardar unos minutos.
            </span>
          ) : status?.install_hint ? (
            <>
              <strong>Voz local sin instalar.</strong> {status.install_hint}
            </>
          ) : canInstall ? (
            <div className="row between">
              <span>La voz local funciona sin internet y suena más natural.</span>
              <button type="button" className="btn small" onClick={() => void install()}>
                Instalar voz local (~600 MB)
              </button>
            </div>
          ) : (
            <span>La voz local no está disponible en este servidor; se usa la del navegador cuando existe.</span>
          )}
          {status?.error && <div style={{ marginTop: 6 }}>{status.error}</div>}
        </div>
      )}

      <div className="stack tight">
        <h3>Comandos del modo conversación</h3>
        <ul className="command-list">
          {COMMAND_HELP.map((c) => (
            <li key={c.does}>
              <span>{c.say}</span> <span className="faint">→ {c.does}</span>
            </li>
          ))}
        </ul>
        <p className="tiny faint">Los comandos no se le envían al profesor: se confirman con un tono.</p>
      </div>

      {error && (
        <p className="note error" role="alert">
          {error}
        </p>
      )}
    </div>
  );
}
