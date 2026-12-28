"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import Conversation from "@/components/Conversation";
import type { ConversationModeView } from "@/components/Conversation";
import FragmentPanel from "@/components/FragmentPanel";
import type { FragmentHandle } from "@/components/FragmentPanel";
import { NotationToggle } from "@/components/NotationProvider";
import PitchCanvas from "@/components/PitchCanvas";
import type { PitchCanvasHandle, PitchTrack } from "@/components/PitchCanvas";
import RecorderPanel from "@/components/RecorderPanel";
import type { RecorderHandle } from "@/components/RecorderPanel";
import ReferencePanel from "@/components/ReferencePanel";
import { EventList, NoteInspector, QualityNotice, SummaryStrip } from "@/components/TakeDetails";
import TakesStrip from "@/components/TakesStrip";
import YouTubePlayer from "@/components/YouTubePlayer";
import type { PlayerHandle } from "@/components/YouTubePlayer";
import { api, ApiError } from "@/lib/api";
import { playAckTone } from "@/lib/audioOut";
import { listeningHint } from "@/lib/commands";
import type { VoiceCommand } from "@/lib/commands";
import { ConversationController, FILLER_TAKE } from "@/lib/conversation";
import type { ConversationBlock, ConversationState } from "@/lib/conversation";
import { formatDateTime, plural } from "@/lib/format";
import { errorMessage, useLatest, useStoredState } from "@/lib/hooks";
import { DEFAULT_VOICE_SETTINGS, HybridVoiceProvider } from "@/lib/localVoice";
import type { VoiceSettings } from "@/lib/localVoice";
import { activeIntervention, feedbackFor, highlightsFor, orderMessages, takeNumber } from "@/lib/session";
import type { Message, RefNote, SessionDetail, TeacherTurn, VocalAnalysis, VoiceStatus } from "@/lib/types";
import { YT_STATE } from "@/lib/youtube";

type Pending = "upload" | "attempt" | "text" | null;

export default function PracticePage() {
  const params = useParams<{ sessionId: string }>();
  const sessionId = Number(params.sessionId);
  const router = useRouter();

  const [detail, setDetail] = useState<SessionDetail | null>(null);
  const [loadError, setLoadError] = useState("");
  const [fragmentId, setFragmentId] = useState<number | null>(null);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [analyses, setAnalyses] = useState<Record<number, VocalAnalysis>>({});
  const [analysisError, setAnalysisError] = useState("");
  const [noteId, setNoteId] = useState<string | null>(null);
  const [flash, setFlash] = useState(0);
  const [pending, setPending] = useState<Pending>(null);
  const [recording, setRecording] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [refToken, setRefToken] = useState(0);
  const [reference, setReference] = useState<RefNote[] | null>(null);
  const [refVersion, setRefVersion] = useState(0);
  const [view, setView] = useStoredState<"simple" | "technical">("vc.view", "simple");
  const [voiceOn, setVoiceOn] = useStoredState("vc.teacherVoice", false);
  const [voiceSettings, setVoiceSettings] = useStoredState<VoiceSettings>("vc.voiceSettings", DEFAULT_VOICE_SETTINGS);
  const [voiceStatus, setVoiceStatus] = useState<VoiceStatus | null>(null);
  // Modo conversación (manos libres)
  const [convEnabled, setConvEnabled] = useStoredState("vc.conversation", false);
  const [convState, setConvState] = useState<ConversationState>("off");
  const [convError, setConvError] = useState("");
  const [heard, setHeard] = useState<string | null>(null);
  // Qué está sonando: el video, el audio de una toma o la referencia.
  const [playerPlaying, setPlayerPlaying] = useState(false);
  const [takePlaying, setTakePlaying] = useState(false);
  const [refPlaying, setRefPlaying] = useState(false);

  const playerRef = useRef<PlayerHandle | null>(null);
  const recorderRef = useRef<RecorderHandle | null>(null);
  const fragmentRef = useRef<FragmentHandle | null>(null);
  const canvasRef = useRef<PitchCanvasHandle | null>(null);
  const levelRef = useRef<HTMLElement | null>(null);
  const takesRef = useRef<HTMLElement>(null);
  const singRef = useRef<HTMLElement>(null);
  const recordingRef = useRef(false);
  const initialised = useRef(false);
  const voice = useMemo(() => (typeof window === "undefined" ? null : new HybridVoiceProvider()), []);
  const technical = view === "technical";

  // ---------------------------------------------------------------------- carga
  const reload = useCallback(async () => {
    const d = await api.getSession(sessionId);
    d.messages = orderMessages(d.messages);
    setDetail(d);
    return d;
  }, [sessionId]);

  useEffect(() => {
    if (!Number.isFinite(sessionId)) {
      setLoadError("Esa sesión no existe.");
      return;
    }
    let cancelled = false;
    initialised.current = false;
    reload()
      .then((d) => {
        if (cancelled || initialised.current) return;
        initialised.current = true;
        const last = d.attempts[d.attempts.length - 1];
        setSelectedId(last ? last.id : null);
        setFragmentId(last ? last.fragment_id : (d.song.fragments[0]?.id ?? null));
      })
      .catch((e: unknown) => {
        if (!cancelled) setLoadError(e instanceof ApiError && e.status === 404 ? "Esa sesión no existe (puede que la hayas borrado)." : errorMessage(e));
      });
    return () => {
      cancelled = true;
    };
  }, [sessionId, reload]);

  // Voz local: qué hay disponible en esta computadora (si el backend no la tiene, queda la del navegador).
  const onVoiceStatus = useCallback(
    (status: VoiceStatus) => {
      voice?.setStatus(status);
      setVoiceStatus(status);
    },
    [voice],
  );
  useEffect(() => {
    let cancelled = false;
    api
      .voiceStatus()
      .then((st) => {
        if (!cancelled) onVoiceStatus(st);
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [onVoiceStatus]);
  useEffect(() => {
    voice?.setSettings({ ...DEFAULT_VOICE_SETTINGS, ...voiceSettings });
  }, [voice, voiceSettings]);

  const song = detail?.song ?? null;
  const attempts = useMemo(() => detail?.attempts ?? [], [detail]);
  const messages = useMemo(() => detail?.messages ?? [], [detail]);
  const fragment = song?.fragments.find((f) => f.id === fragmentId) ?? null;
  const selected = attempts.find((a) => a.id === selectedId) ?? null;
  const analysis = selectedId !== null ? (analyses[selectedId] ?? null) : null;
  const consigna = activeIntervention(detail?.interventions ?? []);

  // Si el fragmento elegido deja de existir, se pasa al primero.
  useEffect(() => {
    if (!song) return;
    if (fragmentId === null || !song.fragments.some((f) => f.id === fragmentId)) setFragmentId(song.fragments[0]?.id ?? null);
  }, [song, fragmentId]);

  // Melodía de referencia del fragmento, para el carril de notas.
  const hasReference = fragment?.has_reference ?? false;
  useEffect(() => {
    setReference(null);
    if (fragmentId === null || !hasReference) return;
    let cancelled = false;
    api
      .getReference(fragmentId)
      .then((r) => {
        if (!cancelled) setReference(r?.notes ?? null);
      })
      .catch(() => undefined); // el panel de referencia ya muestra el error
    return () => {
      cancelled = true;
    };
  }, [fragmentId, hasReference, refVersion]);

  // Análisis de la toma seleccionada (se guarda en memoria).
  useEffect(() => {
    if (selectedId === null || analyses[selectedId]) return;
    let cancelled = false;
    setAnalysisError("");
    api
      .getAttempt(selectedId)
      .then((d) => {
        if (!cancelled) setAnalyses((prev) => ({ ...prev, [selectedId]: d.analysis }));
      })
      .catch((e: unknown) => {
        if (!cancelled) setAnalysisError(errorMessage(e));
      });
    return () => {
      cancelled = true;
    };
  }, [selectedId, analyses]);

  // ------------------------------------------------------------------- acciones
  const selectTake = useCallback(
    (id: number) => {
      setSelectedId(id);
      setNoteId(null);
      const a = attempts.find((x) => x.id === id);
      if (a) setFragmentId(a.fragment_id);
    },
    [attempts],
  );

  const applyTurn = useCallback(
    (turn: TeacherTurn) => {
      setDetail((prev) => {
        if (!prev) return prev;
        const known = new Set(prev.messages.map((m) => m.id));
        const extra = [turn.user_message, turn.message].filter((m): m is Message => Boolean(m) && !known.has(m!.id));
        return { ...prev, messages: orderMessages([...prev.messages, ...extra]), interventions: turn.interventions };
      });
      // Nunca se interrumpe al cantante: el profesor solo habla si no se está grabando ni suena la canción.
      const controller = controllerRef.current;
      if (controller?.isActive) void controller.say(turn.message.content);
      else if (voiceOn && voice?.ttsSupported && !recordingRef.current) void voice.speak(turn.message.content).catch(() => undefined);
    },
    [voiceOn, voice],
  );

  const askFeedback = useCallback(
    async (attemptId: number) => {
      setPending("attempt");
      setError("");
      try {
        applyTurn(await api.requestFeedback(sessionId, attemptId));
      } catch (e) {
        setError(`${errorMessage(e)} Podés volver a pedir la devolución de esta toma.`);
      } finally {
        setPending(null);
        void reload().catch(() => undefined);
      }
    },
    [sessionId, applyTurn, reload],
  );

  const handleTake = useCallback(
    async (wav: Blob, playbackOffsetS: number | null) => {
      if (!fragment) return;
      setPending("upload");
      setError("");
      setNotice("");
      let attemptId: number;
      try {
        const res = await api.createAttempt(sessionId, fragment.id, wav, playbackOffsetS);
        attemptId = res.attempt.id;
        setAnalyses((prev) => ({ ...prev, [attemptId]: res.analysis }));
        await reload();
        setSelectedId(attemptId);
        setNoteId(null);
        // La curva de la toma nueva queda a la vista sin que haya que buscarla.
        window.setTimeout(() => takesRef.current?.scrollIntoView({ behavior: "smooth", block: "start" }), 80);
        // Manos libres: se avisa que la devolución está en camino (el pedido tarda unos segundos).
        if (controllerRef.current?.isActive) void controllerRef.current.say(FILLER_TAKE);
      } catch (e) {
        setPending(null);
        setError(errorMessage(e, "No pude subir la toma."));
        return;
      }
      // El análisis ya está a la vista; recién ahora se le pide la devolución al profesor.
      await askFeedback(attemptId);
    },
    [fragment, sessionId, reload, askFeedback],
  );

  const sendText = useCallback(
    async (text: string, spoken = false) => {
      setPending("text");
      try {
        applyTurn(await api.sendText(sessionId, text, spoken));
      } finally {
        setPending(null);
      }
      void reload().catch(() => undefined);
    },
    [sessionId, applyTurn, reload],
  );

  const onRecordingChange = useCallback(
    (rec: boolean) => {
      recordingRef.current = rec;
      setRecording(rec);
      if (rec) {
        voice?.cancel();
        setNotice("");
        // El carril y el botón quedan a la vista mientras se canta.
        singRef.current?.scrollIntoView({ behavior: "smooth", block: "nearest" });
      }
    },
    [voice],
  );

  // ---------------------------------------------------------- modo conversación
  const controllerRef = useRef<ConversationController | null>(null);
  const sendTextRef = useLatest(sendText);
  const settingsRef = useLatest(voiceSettings);
  const hintRef = useLatest(detail?.song.title ?? "");
  const pendingRef = useLatest(pending);
  const playbackRef = useLatest(playerPlaying || takePlaying || refPlaying);

  /** Por qué el modo conversación no puede escuchar ahora (o `null` si puede). */
  const currentBlock = useCallback((): ConversationBlock => {
    if (recordingRef.current) return "singing";
    if (playbackRef.current) return "playback";
    const p = pendingRef.current;
    return p === "upload" || p === "attempt" ? "busy" : null;
  }, [playbackRef, pendingRef]);

  const runCommand = useCallback(
    (command: VoiceCommand) => {
      const controller = controllerRef.current;
      if (!controller) return;
      // El bloqueo se pone ANTES de arrancar, para que no quede ni un instante escuchando mientras se canta.
      let started = false;
      if (command === "record") {
        controller.setBlock("singing");
        started = Boolean(recorderRef.current?.start());
        if (!started) setConvError("Ahora no puedo empezar a grabar.");
      } else if (command === "play_fragment") {
        controller.setBlock("playback");
        started = Boolean(fragmentRef.current?.preview());
        if (!started) setConvError("No puedo reproducir el fragmento ahora.");
      } else if (command === "play_take") {
        controller.setBlock("playback");
        started = Boolean(canvasRef.current?.play());
        if (!started) setConvError("Esa toma no tiene audio para escuchar.");
      }
      // Si al final no arrancó nada (o tarda en avisar), se vuelve al estado real.
      window.setTimeout(() => controllerRef.current?.setBlock(currentBlock()), started ? 3000 : 0);
    },
    [currentBlock],
  );
  const runCommandRef = useLatest(runCommand);

  useEffect(() => {
    if (!voice) return;
    const controller = new ConversationController({
      voice,
      send: (text) => sendTextRef.current(text, true),
      onCommand: (command) => runCommandRef.current(command),
      onState: setConvState,
      onHeard: setHeard,
      onLevel: (fraction) => {
        if (levelRef.current) levelRef.current.style.transform = `scaleX(${fraction.toFixed(3)})`;
      },
      onError: setConvError,
      ack: playAckTone,
      hint: () => listeningHint(hintRef.current),
      bargeInEnabled: () => settingsRef.current.bargeIn !== false,
    });
    controllerRef.current = controller;
    return () => {
      controller.stop();
      controllerRef.current = null;
      voice.cancel();
      voice.releaseMic();
    };
  }, [voice, sendTextRef, runCommandRef, hintRef, settingsRef]);

  // Mientras se canta, durante la cuenta previa o si suena la canción, el modo queda suspendido.
  useEffect(() => {
    controllerRef.current?.setBlock(recording ? "singing" : playerPlaying || takePlaying || refPlaying ? "playback" : pending === "upload" || pending === "attempt" ? "busy" : null);
  }, [recording, playerPlaying, takePlaying, refPlaying, pending]);

  const startConversation = useCallback(() => {
    const controller = controllerRef.current;
    if (!controller) return;
    setConvError("");
    controller.setBlock(currentBlock());
    // Se llama desde un clic: es el gesto que habilita micrófono y audio.
    controller.start().catch((e: unknown) => {
      setConvError(errorMessage(e, "No pude activar el micrófono."));
      setConvEnabled(false);
    });
  }, [currentBlock, setConvEnabled]);

  const conversationMode: ConversationModeView = {
    enabled: convEnabled,
    state: convState,
    error: convError,
    levelRef,
    toggle: (on) => {
      setConvEnabled(on);
      if (on) startConversation();
      else {
        controllerRef.current?.stop();
        setConvError("");
      }
    },
    activate: startConversation,
    resume: () => controllerRef.current?.resume(),
  };

  const pickMessage = useCallback(
    (m: Message) => {
      const target = m.payload?.reply?.highlights?.[0]?.attempt_id ?? m.attempt_id;
      if (target !== null && target !== undefined && attempts.some((a) => a.id === target)) {
        if (target !== selectedId) selectTake(target);
        setFlash((n) => n + 1);
      }
    },
    [attempts, selectedId, selectTake],
  );

  const mutate = async (action: () => Promise<void>) => {
    setError("");
    setNotice("");
    try {
      await action();
    } catch (e) {
      setError(errorMessage(e));
    }
  };

  const deleteTake = (id: number) =>
    mutate(async () => {
      if (!window.confirm(`¿Borrar la toma ${takeNumber(attempts, id)}? Se borran también su audio, sus mediciones y la devolución del profesor.`)) return;
      await api.deleteAttempt(id);
      const d = await reload();
      setAnalyses((prev) => {
        const next = { ...prev };
        delete next[id];
        return next;
      });
      if (selectedId === id) {
        const last = d.attempts[d.attempts.length - 1];
        setSelectedId(last ? last.id : null);
        setNoteId(null);
      }
    });

  const deleteAudio = (id: number) =>
    mutate(async () => {
      if (!window.confirm(`¿Borrar el audio de la toma ${takeNumber(attempts, id)}? Las mediciones se conservan.`)) return;
      await api.deleteAttempt(id, true);
      await reload();
    });

  const setAsReference = (id: number) =>
    mutate(async () => {
      const a = attempts.find((x) => x.id === id);
      if (!a) return;
      if (!window.confirm(`¿Usar la toma ${takeNumber(attempts, id)} como melodía de referencia de «${a.fragment_label}»? Hacelo solo con grabaciones que tengas derecho a usar (tuyas o de tu profesor). Reemplaza la referencia actual.`)) return;
      await api.referenceFromAttempt(a.fragment_id, id);
      await reload();
      setRefToken((n) => n + 1);
      setRefVersion((n) => n + 1);
      setNotice(`Listo: la toma ${takeNumber(attempts, id)} es ahora la referencia de «${a.fragment_label}». Se aplica a las próximas tomas.`);
    });

  const compareWith = (otherId: number) => {
    if (selectedId === null) return;
    const before = Math.min(selectedId, otherId);
    const after = Math.max(selectedId, otherId);
    router.push(`/compare?before=${before}&after=${after}`);
  };

  // ---------------------------------------------------------------------- vista
  const tracks = useMemo<PitchTrack[]>(() => {
    if (!selected || !analysis) return [];
    return [{ key: String(selected.id), label: `Toma ${takeNumber(attempts, selected.id)}`, analysis, audioUrl: selected.has_audio ? api.attemptAudioUrl(selected.id) : null }];
  }, [selected, analysis, attempts]);
  const highlights = useMemo(() => (selectedId === null ? [] : highlightsFor(messages, selectedId)), [messages, selectedId]);
  const note = analysis && noteId ? (analysis.notes.find((n) => n.id === noteId) ?? null) : null;
  const needsFeedback = selected !== null && pending === null && !recording && feedbackFor(messages, selected.id) === null;

  if (loadError) {
    return (
      <main className="shell">
        <div className="empty">
          <strong>No pude abrir la sesión</strong>
          {loadError}
          <div style={{ marginTop: 14 }}>
            <Link href="/" className="btn">
              Volver al inicio
            </Link>
          </div>
        </div>
      </main>
    );
  }

  if (!detail || !song) {
    return (
      <main className="shell">
        <p className="row muted">
          <span className="spinner" aria-hidden="true" /> Cargando la sesión…
        </p>
      </main>
    );
  }

  // Recorrido de la práctica: qué está hecho y qué toca ahora. Después de la devolución se vuelve a cantar.
  const lastAttempt = attempts[attempts.length - 1] ?? null;
  const hasFeedback = lastAttempt !== null && feedbackFor(messages, lastAttempt.id) !== null;
  const steps = [
    { id: "paso-fragmento", label: "Fragmento", hint: fragment ? fragment.label : "Marcá qué parte cantar", done: Boolean(fragment) },
    { id: "paso-melodia", label: "Melodía", hint: hasReference ? "cargada" : "opcional", done: hasReference },
    { id: "paso-cantar", label: "Cantá", hint: attempts.length ? plural(attempts.length, "toma", "tomas") : "Grabá tu primera toma", done: attempts.length > 0 },
    { id: "paso-devolucion", label: "Devolución", hint: consigna ? "Hay una consigna para probar" : "Qué probar en la próxima", done: hasFeedback },
  ];
  const currentStep = recording ? 2 : !fragment ? 0 : !hasReference && attempts.length === 0 ? 1 : pending === "attempt" || (lastAttempt !== null && !hasFeedback) ? 3 : 2;

  const busyLabel = pending === "upload" ? "Analizando tu toma…" : pending === "attempt" ? "El profesor está escuchando tu toma…" : pending === "text" ? "El profesor está respondiendo…" : null;

  return (
    <main className="shell wide">
      <div className="practice-head">
        <div>
          <h1>{song.title}</h1>
          <p className="small muted" style={{ marginTop: 4 }}>
            Sesión del {formatDateTime(detail.session.started_at)}
            {detail.session.goal ? ` · Objetivo: ${detail.session.goal}` : ""}
          </p>
        </div>
        <div className="row">
          <NotationToggle />
          <div className="segmented" role="group" aria-label="Nivel de detalle">
            <button type="button" aria-pressed={!technical} onClick={() => setView("simple")}>
              Vista simple
            </button>
            <button type="button" aria-pressed={technical} onClick={() => setView("technical")}>
              Vista técnica
            </button>
          </div>
        </div>
      </div>

      <nav className="steps" aria-label="Recorrido de la práctica">
        {steps.map((st, i) => (
          <a key={st.id} href={`#${st.id}`} className={`step${st.done ? " done" : ""}`} aria-current={i === currentStep ? "step" : undefined}>
            <span className="step-n" aria-hidden="true">
              {st.done && i !== currentStep ? "✓" : i + 1}
            </span>
            <span className="step-text">
              <b>{st.label}</b>
              <small>{st.hint}</small>
            </span>
          </a>
        ))}
      </nav>

      <div className="practice">
        <div className="practice-main">
          <section className="card" id="paso-fragmento" aria-label="Canción y fragmento">
            <div className="stage">
              {song.video_id ? (
                <YouTubePlayer ref={playerRef} videoId={song.video_id} onStateChange={(state) => setPlayerPlaying(state === YT_STATE.PLAYING || state === YT_STATE.BUFFERING)} />
              ) : (
                <div className="player-empty">
                  <p>
                    Esta canción no tiene video.
                    <br />
                    Podés grabarte a capela.
                  </p>
                </div>
              )}
              <div className="stack">
                <FragmentPanel ref={fragmentRef} song={song} selectedId={fragmentId} onSelect={setFragmentId} player={playerRef} disabled={recording} onChanged={async () => void (await reload())} />
              </div>
            </div>
          </section>

          {fragment && (
            <div id="paso-melodia">
              <ReferencePanel
                fragment={fragment}
                hasVideo={Boolean(song.video_id)}
                reloadToken={refToken}
                disabled={recording}
                onChanged={async () => {
                  await reload();
                  setRefVersion((n) => n + 1);
                }}
                onPlayingChange={setRefPlaying}
              />
            </div>
          )}

          <section className={`card sing${recording ? " live" : ""}`} id="paso-cantar" aria-label="Cantar" ref={singRef}>
            <RecorderPanel
              ref={recorderRef}
              fragment={fragment}
              hasVideo={Boolean(song.video_id)}
              player={playerRef}
              reference={reference}
              consigna={consigna ? consigna.instruction : null}
              busyLabel={busyLabel}
              onRecordingChange={onRecordingChange}
              onTake={handleTake}
            />
          </section>

          {error && (
            <p className="note error" role="alert">
              {error}
            </p>
          )}
          {notice && (
            <p className="note info" role="status">
              {notice}
            </p>
          )}

          <section className="card" aria-label="Tomas" ref={takesRef}>
            <div className="card-head">
              <h2>Tomas</h2>
              {attempts.length > 0 && <span className="small faint">{attempts.length === 1 ? "1 toma en esta sesión" : `${attempts.length} tomas en esta sesión`}</span>}
            </div>
            <TakesStrip
              attempts={attempts}
              selectedId={selectedId}
              disabled={recording || pending !== null}
              onSelect={selectTake}
              onCompare={compareWith}
              onUseAsReference={(id) => void setAsReference(id)}
              onDeleteAudio={(id) => void deleteAudio(id)}
              onDelete={(id) => void deleteTake(id)}
            />
          </section>

          {selected && (
            <section className="card" aria-label="Afinación de la toma">
              <div className="card-head">
                <h2>
                  Toma {takeNumber(attempts, selected.id)} <span className="faint" style={{ fontFamily: "var(--font)", fontSize: 14, fontWeight: 400 }}>· {selected.fragment_label}</span>
                </h2>
                {needsFeedback && (
                  <button type="button" className="btn small" onClick={() => void askFeedback(selected.id)}>
                    Pedir devolución del profesor
                  </button>
                )}
              </div>
              {analysis ? (
                <div className="stack">
                  <QualityNotice analysis={analysis} />
                  <PitchCanvas
                    ref={canvasRef}
                    tracks={tracks}
                    highlights={highlights}
                    flashToken={flash}
                    selectedNoteId={noteId}
                    onSelectNote={setNoteId}
                    showEvents={technical}
                    onPlayingChange={setTakePlaying}
                  />
                  {technical && (
                    <>
                      <SummaryStrip analysis={analysis} />
                      <hr className="rule" />
                      <NoteInspector analysis={analysis} note={note} onSelect={setNoteId} />
                      <hr className="rule" />
                      <div className="stack tight">
                        <h3>Eventos detectados</h3>
                        <EventList analysis={analysis} onSelectNote={setNoteId} />
                      </div>
                    </>
                  )}
                </div>
              ) : analysisError ? (
                <p className="note error" role="alert">
                  {analysisError}
                </p>
              ) : (
                <p className="row muted">
                  <span className="spinner" aria-hidden="true" /> Cargando el análisis…
                </p>
              )}
            </section>
          )}
        </div>

        <aside className="practice-side" id="paso-devolucion">
          <Conversation
            messages={messages}
            attempts={attempts}
            pending={pending === "attempt" || pending === "text" ? pending : null}
            busy={pending !== null}
            recording={recording}
            technical={technical}
            voice={voice}
            voiceStatus={voiceStatus}
            onVoiceStatus={onVoiceStatus}
            voiceSettings={{ ...DEFAULT_VOICE_SETTINGS, ...voiceSettings }}
            onVoiceSettings={setVoiceSettings}
            voiceOn={voiceOn}
            onVoiceToggle={setVoiceOn}
            mode={conversationMode}
            heard={heard}
            hint={song.title}
            onSend={(text) => sendText(text)}
            onPickMessage={pickMessage}
          />
        </aside>
      </div>
    </main>
  );
}
