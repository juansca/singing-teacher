/**
 * Carga de la IFrame Player API oficial de YouTube. Es el ÚNICO acceso a YouTube:
 * la app solo controla el reproductor (play/pausa/seek) y lee el tiempo actual;
 * no descarga, captura ni analiza el audio del video.
 */
export const YT_STATE = { UNSTARTED: -1, ENDED: 0, PLAYING: 1, PAUSED: 2, BUFFERING: 3, CUED: 5 } as const;

export interface YTPlayer {
  playVideo(): void;
  pauseVideo(): void;
  seekTo(seconds: number, allowSeekAhead: boolean): void;
  getCurrentTime(): number;
  getDuration(): number;
  getPlayerState(): number;
  isMuted(): boolean;
  unMute(): void;
  destroy(): void;
}

export interface YTPlayerOptions {
  videoId: string;
  width?: string | number;
  height?: string | number;
  host?: string;
  playerVars?: Record<string, string | number>;
  events?: {
    onReady?: (e: { target: YTPlayer }) => void;
    onStateChange?: (e: { data: number; target: YTPlayer }) => void;
    onError?: (e: { data: number }) => void;
  };
}

export interface YTNamespace {
  Player: new (element: HTMLElement | string, options: YTPlayerOptions) => YTPlayer;
}

declare global {
  interface Window {
    YT?: YTNamespace;
    onYouTubeIframeAPIReady?: () => void;
  }
}

const API_SRC = "https://www.youtube.com/iframe_api";
let loading: Promise<YTNamespace> | null = null;

export function loadYouTubeApi(timeoutMs = 15000): Promise<YTNamespace> {
  if (typeof window === "undefined") return Promise.reject(new Error("Solo disponible en el navegador"));
  if (window.YT?.Player) return Promise.resolve(window.YT);
  if (loading) return loading;
  loading = new Promise<YTNamespace>((resolve, reject) => {
    const fail = () => {
      loading = null;
      reject(new Error("No pude cargar el reproductor de YouTube. Revisá tu conexión."));
    };
    const timer = setTimeout(fail, timeoutMs);
    const previous = window.onYouTubeIframeAPIReady;
    window.onYouTubeIframeAPIReady = () => {
      previous?.();
      clearTimeout(timer);
      if (window.YT?.Player) resolve(window.YT);
      else fail();
    };
    if (!document.querySelector(`script[src="${API_SRC}"]`)) {
      const script = document.createElement("script");
      script.src = API_SRC;
      script.async = true;
      script.onerror = () => {
        clearTimeout(timer);
        script.remove();
        fail();
      };
      document.head.appendChild(script);
    }
  });
  return loading;
}

export function youtubeErrorMessage(code: number): string {
  if (code === 2) return "El enlace del video no es válido.";
  if (code === 100) return "El video no existe o es privado.";
  if (code === 101 || code === 150) return "El dueño del video no permite reproducirlo fuera de YouTube. Podés grabar a capela.";
  return "El reproductor de YouTube no pudo reproducir el video.";
}
