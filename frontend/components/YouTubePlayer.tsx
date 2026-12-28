"use client";

import { forwardRef, useEffect, useImperativeHandle, useRef, useState } from "react";

import { useLatest } from "@/lib/hooks";
import { loadYouTubeApi, youtubeErrorMessage, YT_STATE } from "@/lib/youtube";
import type { YTPlayer } from "@/lib/youtube";

/** Control mínimo del reproductor oficial: solo transporte y lectura del tiempo. */
export interface PlayerHandle {
  isReady(): boolean;
  getCurrentTime(): number;
  getDuration(): number;
  getState(): number;
  seekTo(seconds: number): void;
  play(): void;
  pause(): void;
}

interface Props {
  videoId: string;
  onReady?: () => void;
  onStateChange?: (state: number) => void;
}

const YouTubePlayer = forwardRef<PlayerHandle, Props>(function YouTubePlayer({ videoId, onReady, onStateChange }, ref) {
  const hostRef = useRef<HTMLDivElement>(null);
  const playerRef = useRef<YTPlayer | null>(null);
  const readyRef = useRef(false);
  const [error, setError] = useState("");
  const onReadyRef = useLatest(onReady);
  const onStateRef = useLatest(onStateChange);

  useImperativeHandle(
    ref,
    () => ({
      isReady: () => readyRef.current,
      getCurrentTime: () => (readyRef.current ? (playerRef.current?.getCurrentTime() ?? 0) : 0),
      getDuration: () => (readyRef.current ? (playerRef.current?.getDuration() ?? 0) : 0),
      getState: () => (readyRef.current ? (playerRef.current?.getPlayerState() ?? YT_STATE.UNSTARTED) : YT_STATE.UNSTARTED),
      seekTo: (s: number) => {
        if (readyRef.current) playerRef.current?.seekTo(Math.max(0, s), true);
      },
      play: () => {
        const player = playerRef.current;
        if (!readyRef.current || !player) return;
        // YouTube recuerda el silencio entre visitas: si el reproductor quedó muteado,
        // "Escuchar fragmento" sonaría mudo sin que se note por qué.
        try {
          if (player.isMuted()) player.unMute();
        } catch {
          /* el reproductor todavía no expone el control de volumen */
        }
        player.playVideo();
      },
      pause: () => {
        if (readyRef.current) playerRef.current?.pauseVideo();
      },
    }),
    [],
  );

  useEffect(() => {
    const host = hostRef.current;
    if (!host || !videoId) return;
    let cancelled = false;
    setError("");
    // YT.Player reemplaza el elemento que recibe por un iframe: se le da un nodo propio, fuera de React.
    const mount = document.createElement("div");
    host.appendChild(mount);
    loadYouTubeApi()
      .then((YT) => {
        if (cancelled) return;
        playerRef.current = new YT.Player(mount, {
          videoId,
          width: "100%",
          height: "100%",
          playerVars: { playsinline: 1, rel: 0, modestbranding: 1, origin: window.location.origin },
          events: {
            onReady: () => {
              if (cancelled) return;
              readyRef.current = true;
              onReadyRef.current?.();
            },
            onStateChange: (e) => onStateRef.current?.(e.data),
            onError: (e) => setError(youtubeErrorMessage(e.data)),
          },
        });
      })
      .catch((e: unknown) => {
        if (!cancelled) setError(e instanceof Error ? e.message : "No pude cargar el reproductor de YouTube.");
      });
    return () => {
      cancelled = true;
      readyRef.current = false;
      try {
        playerRef.current?.destroy();
      } catch {
        /* el iframe ya no existe */
      }
      playerRef.current = null;
      host.replaceChildren();
    };
  }, [videoId, onReadyRef, onStateRef]);

  return (
    <div className="stack tight">
      <div className="player" ref={hostRef} />
      {error && (
        <p className="note warn" role="alert">
          {error}
        </p>
      )}
    </div>
  );
});

export default YouTubePlayer;
