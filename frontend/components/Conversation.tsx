"use client";

import { useEffect, useRef, useState } from "react";
import type { RefObject } from "react";

import type { ConversationState } from "@/lib/conversation";
import { errorMessage } from "@/lib/hooks";
import type { HybridVoiceProvider, VoiceSettings } from "@/lib/localVoice";
import type { AttemptOut, Message, VoiceStatus } from "@/lib/types";

import { useNotation } from "./NotationProvider";
import TeacherMessage from "./TeacherMessage";
import VoicePanel from "./VoicePanel";

export interface ConversationModeView {
  /** El interruptor está encendido (se recuerda entre visitas). */
  enabled: boolean;
  state: ConversationState;
  /** Mensaje breve cuando algo falló; el modo sigue andando. */
  error: string;
  /** Elemento cuyo ancho refleja el nivel del micrófono. */
  levelRef: RefObject<HTMLElement | null>;
  toggle: (on: boolean) => void;
  /** Activa el micrófono desde un gesto (primera vez o después de recargar). */
  activate: () => void;
  resume: () => void;
}

interface Props {
  messages: Message[];
  attempts: AttemptOut[];
  /** Qué está esperando la conversación: la devolución de una toma o la respuesta a un mensaje. */
  pending: "attempt" | "text" | null;
  /** Hay una toma subiéndose o una respuesta en camino: no se envía otro mensaje todavía. */
  busy: boolean;
  /** Mientras se canta no se dicta, no se envía ni se interrumpe. */
  recording: boolean;
  technical: boolean;
  voice: HybridVoiceProvider | null;
  voiceStatus: VoiceStatus | null;
  onVoiceStatus: (status: VoiceStatus) => void;
  voiceSettings: VoiceSettings;
  onVoiceSettings: (settings: VoiceSettings) => void;
  voiceOn: boolean;
  onVoiceToggle: (on: boolean) => void;
  mode: ConversationModeView;
  /** Lo que el alumno acaba de decir y se está enviando. */
  heard: string | null;
  /** Contexto para el dictado (título de la canción). */
  hint: string;
  onSend: (text: string) => Promise<void>;
  onPickMessage: (message: Message) => void;
}

const STATE_TEXT: Record<ConversationState, string> = {
  off: "",
  starting: "Preparando el micrófono…",
  listening: "Te escucho",
  thinking: "Pensando…",
  speaking: "Hablando",
  suspended: "En pausa mientras cantás o suena la canción",
  paused: "Conversación en pausa",
};

export default function Conversation(props: Props) {
  const { messages, attempts, pending, busy, recording, technical, voice, voiceStatus, voiceSettings, voiceOn, mode, heard, hint, onSend, onPickMessage } = props;
  const { text: nt } = useNotation();
  const [text, setText] = useState("");
  const [sending, setSending] = useState("");
  const [listening, setListening] = useState(false);
  const [error, setError] = useState("");
  const [support, setSupport] = useState({ stt: false, tts: false });
  const [panelOpen, setPanelOpen] = useState(false);
  const scrollRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    setSupport({ stt: Boolean(voice?.sttSupported), tts: Boolean(voice?.ttsSupported) });
  }, [voice, voiceStatus]);

  // El hilo sigue al último mensaje.
  useEffect(() => {
    const el = scrollRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [messages.length, pending, sending, heard]);

  // Si empieza una grabación, se corta el dictado.
  useEffect(() => {
    if (recording && listening) voice?.cancelListening();
  }, [recording, listening, voice]);

  const takeNumber = (id: number | null) => (id === null ? 0 : attempts.findIndex((a) => a.id === id) + 1);
  const blocked = recording || busy;
  const canConverse = support.stt && support.tts;
  const running = mode.enabled && mode.state !== "off";
  const needsGesture = mode.enabled && mode.state === "off" && canConverse;

  const send = async () => {
    const body = text.trim();
    if (!body || blocked) return;
    setError("");
    setSending(body);
    setText("");
    try {
      await onSend(body);
    } catch (e) {
      setText(body);
      setError(errorMessage(e, "No pude enviar el mensaje."));
    } finally {
      setSending("");
    }
  };

  const dictate = async () => {
    if (!voice) return;
    if (listening) {
      voice.stopListening();
      return;
    }
    setError("");
    setListening(true);
    try {
      const said = await voice.listen({ hint });
      if (said) setText((prev) => (prev.trim() ? `${prev.trim()} ${said}` : said));
    } catch (e) {
      setError(errorMessage(e, "No pude usar el dictado."));
    } finally {
      setListening(false);
    }
  };

  return (
    <section className="card chat" aria-label="Conversación con el profesor">
      <div className="chat-head">
        <h2>Profesor</h2>
        <div className="row" style={{ gap: 8, flexWrap: "nowrap" }}>
          <label className="switch" title={canConverse ? "Hablá con el profesor sin tocar nada" : "Hace falta voz y dictado (locales o del navegador)"}>
            <input type="checkbox" checked={mode.enabled && canConverse} disabled={!canConverse} onChange={(e) => mode.toggle(e.target.checked)} />
            Modo conversación
          </label>
          <button type="button" className="btn small icon" onClick={() => setPanelOpen((o) => !o)} aria-pressed={panelOpen} aria-label="Ajustes de voz" title="Ajustes de voz">
            <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <path d="M2.5 6.2v3.6h2.3L8 12.5v-9L4.8 6.2H2.5Z" />
              <path d="M10.6 5.6a3.4 3.4 0 0 1 0 4.8M12.6 3.8a6 6 0 0 1 0 8.4" />
            </svg>
          </button>
        </div>
      </div>

      {(running || needsGesture) && (
        <div className={`conv-bar s-${needsGesture ? "gesture" : mode.state}`} role="status" aria-live="polite">
          {needsGesture ? (
            <>
              <span className="conv-label">Para conversar hace falta activar el micrófono.</span>
              <button type="button" className="btn small primary" onClick={mode.activate}>
                Activar micrófono
              </button>
            </>
          ) : (
            <>
              <span className="conv-dot" aria-hidden="true" />
              <span className="conv-label">
                {STATE_TEXT[mode.state]}
                {mode.state === "speaking" && voiceSettings.bargeIn && voice?.sttEngine === "local" && <span className="faint"> · podés interrumpirme</span>}
              </span>
              {(mode.state === "listening" || mode.state === "speaking") && (
                <span className="conv-meter" role="img" aria-label="Nivel del micrófono">
                  <i ref={mode.levelRef} />
                </span>
              )}
              {mode.state === "paused" && (
                <button type="button" className="btn small" onClick={mode.resume}>
                  Reanudar
                </button>
              )}
            </>
          )}
        </div>
      )}
      {mode.error && (running || needsGesture || !mode.enabled) && (
        <p className="conv-error" role="alert">
          {mode.error}
        </p>
      )}

      {panelOpen && voice && (
        <VoicePanel
          voice={voice}
          status={voiceStatus}
          onStatus={props.onVoiceStatus}
          settings={voiceSettings}
          onSettings={props.onVoiceSettings}
          readAloud={voiceOn}
          onReadAloud={props.onVoiceToggle}
          conversationOn={mode.enabled && canConverse}
          disabled={recording || mode.state === "suspended"}
          onClose={() => setPanelOpen(false)}
        />
      )}

      <div className="chat-scroll" ref={scrollRef} aria-live="polite">
        {messages.length === 0 && !pending && !sending && !heard && (
          <p className="muted small">
            Grabá una toma y el profesor te va a decir una sola cosa concreta para probar. También podés contarle qué querés trabajar hoy o qué te indicó tu profesor de canto.
          </p>
        )}
        {messages.map((m) =>
          m.role === "event" ? (
            <div className="msg-event" key={m.id}>
              {m.attempt_id !== null && takeNumber(m.attempt_id) > 0 ? `Toma ${takeNumber(m.attempt_id)} grabada` : nt(m.content)}
            </div>
          ) : m.role === "user" ? (
            <div className="msg-user" key={m.id}>
              {nt(m.content)}
            </div>
          ) : (
            <TeacherMessage
              key={m.id}
              message={m}
              takeNumber={takeNumber(m.attempt_id)}
              technical={technical}
              onPick={m.attempt_id !== null && takeNumber(m.attempt_id) > 0 ? () => onPickMessage(m) : undefined}
            />
          ),
        )}
        {(sending || heard) && <div className="msg-user">{nt(sending || heard)}</div>}
        {pending && (
          <div className="msg-pending" role="status">
            {pending === "attempt" ? "El profesor está escuchando tu toma" : "El profesor está pensando"}
            <span className="dots" aria-hidden="true">
              <i />
              <i />
              <i />
            </span>
          </div>
        )}
      </div>

      <form
        className="chat-input"
        onSubmit={(e) => {
          e.preventDefault();
          void send();
        }}
      >
        {error && (
          <p className="note error" role="alert">
            {error}
          </p>
        )}
        <div className="row">
          <textarea
            className="grow"
            rows={1}
            value={text}
            onChange={(e) => setText(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
                e.preventDefault();
                void send();
              }
            }}
            placeholder={recording ? "Estás grabando…" : listening ? "Te escucho…" : running ? "Hablá o escribile al profesor" : "Escribile al profesor"}
            disabled={recording}
            aria-label="Mensaje para el profesor"
          />
          {support.stt && !running && (
            <button
              type="button"
              className="btn icon"
              onClick={() => void dictate()}
              disabled={blocked}
              aria-pressed={listening}
              aria-label={listening ? "Terminar el dictado" : "Dictar un mensaje"}
              title={listening ? "Terminar el dictado" : "Dictar un mensaje"}
            >
              <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" aria-hidden="true">
                <rect x="5.5" y="1.5" width="5" height="8" rx="2.5" />
                <path d="M3 7.5a5 5 0 0 0 10 0M8 12.5v2" />
              </svg>
            </button>
          )}
          <button type="submit" className="btn primary" disabled={blocked || !text.trim()}>
            Enviar
          </button>
        </div>
      </form>
    </section>
  );
}
