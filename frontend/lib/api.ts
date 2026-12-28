import type {
  AttemptComparison,
  AttemptDetail,
  Fragment,
  FragmentIn,
  Health,
  Profile,
  Progress,
  RefNote,
  Reference,
  ReferenceTextIn,
  SessionDetail,
  SessionOut,
  Song,
  SongIn,
  TeacherTurn,
  Transcription,
  VoiceStatus,
} from "./types";

export const API_URL = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000").replace(/\/+$/, "");

export class ApiError extends Error {
  status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

/** Extrae el mensaje legible de un error de FastAPI (`detail` string o lista de validaciones). */
export function errorDetail(body: unknown, fallback: string): string {
  if (body && typeof body === "object" && "detail" in body) {
    const detail = (body as { detail: unknown }).detail;
    if (typeof detail === "string") return detail;
    if (Array.isArray(detail)) {
      const parts = detail
        .map((d) => (d && typeof d === "object" && "msg" in d ? String((d as { msg: unknown }).msg) : ""))
        .filter(Boolean);
      if (parts.length) return parts.join(" · ");
    }
  }
  return fallback;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, init);
  } catch (e) {
    if (init?.signal?.aborted) throw e; // pedido cancelado a propósito
    throw new ApiError(0, `No pude conectar con el servidor (${API_URL}). ¿Está corriendo el backend?`);
  }
  if (!res.ok) {
    let body: unknown = null;
    try {
      body = await res.json();
    } catch {
      /* respuesta sin JSON */
    }
    throw new ApiError(res.status, errorDetail(body, `Error ${res.status} del servidor.`));
  }
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

function json(method: string, body: unknown): RequestInit {
  return { method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
}

function query(params: Record<string, string | number | boolean | null | undefined>): string {
  const q = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v !== null && v !== undefined) q.set(k, String(v));
  }
  const s = q.toString();
  return s ? `?${s}` : "";
}

export const api = {
  health: () => request<Health>("/api/health"),

  getProfile: () => request<Profile>("/api/profile"),
  putProfile: (p: Profile) => request<Profile>("/api/profile", json("PUT", p)),

  listSongs: () => request<Song[]>("/api/songs"),
  createSong: (body: SongIn) => request<Song>("/api/songs", json("POST", body)),
  getSong: (id: number) => request<Song>(`/api/songs/${id}`),
  deleteSong: (id: number) => request<void>(`/api/songs/${id}`, { method: "DELETE" }),

  createFragment: (songId: number, body: FragmentIn) => request<Fragment>(`/api/songs/${songId}/fragments`, json("POST", body)),
  updateFragment: (id: number, body: FragmentIn) => request<Fragment>(`/api/fragments/${id}`, json("PUT", body)),
  deleteFragment: (id: number) => request<void>(`/api/fragments/${id}`, { method: "DELETE" }),

  /** Devuelve `null` si el fragmento no tiene referencia (404). */
  getReference: async (fragmentId: number): Promise<Reference | null> => {
    try {
      return await request<Reference>(`/api/fragments/${fragmentId}/reference`);
    } catch (e) {
      if (e instanceof ApiError && e.status === 404) return null;
      throw e;
    }
  },
  putReferenceNotes: (fragmentId: number, notes: RefNote[]) => request<Reference>(`/api/fragments/${fragmentId}/reference`, json("PUT", { notes })),
  putReferenceText: (fragmentId: number, body: ReferenceTextIn) => request<Reference>(`/api/fragments/${fragmentId}/reference/text`, json("POST", body)),
  putReferenceFile: (fragmentId: number, file: File, offsetS = 0, transpose = 0) => {
    const form = new FormData();
    form.append("file", file, file.name);
    form.append("offset_s", String(offsetS));
    form.append("transpose", String(Math.round(transpose)));
    return request<Reference>(`/api/fragments/${fragmentId}/reference/file`, { method: "POST", body: form });
  },
  referenceFromVideo: (fragmentId: number) => request<Reference>(`/api/fragments/${fragmentId}/reference/from-video`, { method: "POST" }),
  referenceFromAttempt: (fragmentId: number, attemptId: number) =>
    request<Reference>(`/api/fragments/${fragmentId}/reference/from-attempt/${attemptId}`, { method: "POST" }),
  deleteReference: (fragmentId: number) => request<void>(`/api/fragments/${fragmentId}/reference`, { method: "DELETE" }),

  createSession: (songId: number, goal = "") => request<SessionOut>("/api/sessions", json("POST", { song_id: songId, goal })),
  listSessions: (opts: { songId?: number; limit?: number } = {}) => request<SessionOut[]>(`/api/sessions${query({ song_id: opts.songId, limit: opts.limit })}`),
  getSession: (id: number) => request<SessionDetail>(`/api/sessions/${id}`),
  deleteSession: (id: number) => request<void>(`/api/sessions/${id}`, { method: "DELETE" }),

  /** Sube una toma en WAV. `playbackOffsetS` se omite si se cantó a capela. */
  createAttempt: (sessionId: number, fragmentId: number, wav: Blob, playbackOffsetS?: number | null) => {
    const form = new FormData();
    form.append("audio", wav, "toma.wav");
    form.append("fragment_id", String(fragmentId));
    if (playbackOffsetS !== null && playbackOffsetS !== undefined && Number.isFinite(playbackOffsetS)) {
      form.append("playback_offset_s", playbackOffsetS.toFixed(3));
    }
    return request<AttemptDetail>(`/api/sessions/${sessionId}/attempts`, { method: "POST", body: form });
  },
  getAttempt: (id: number) => request<AttemptDetail>(`/api/attempts/${id}`),
  attemptAudioUrl: (id: number) => `${API_URL}/api/attempts/${id}/audio`,
  deleteAttempt: (id: number, audioOnly = false) => request<void>(`/api/attempts/${id}${query({ audio_only: audioOnly })}`, { method: "DELETE" }),

  compare: (before: number, after: number) => request<AttemptComparison>(`/api/compare${query({ before, after })}`),

  /** El alumno le habla al profesor. `spoken` avisa que el mensaje se dijo en voz alta (respuestas más cortas). */
  sendText: (sessionId: number, text: string, spoken = false) =>
    request<TeacherTurn>(`/api/sessions/${sessionId}/messages`, json("POST", spoken ? { text, spoken: true } : { text })),
  /** Pide la devolución del profesor sobre una toma (puede tardar 10–40 s con el LLM). */
  requestFeedback: (sessionId: number, attemptId: number) => request<TeacherTurn>(`/api/sessions/${sessionId}/messages`, json("POST", { attempt_id: attemptId })),

  progress: (songId?: number | null) => request<Progress>(`/api/progress${query({ song_id: songId })}`),

  deleteAllData: () => request<void>("/api/data", { method: "DELETE" }),

  // ------------------------------------------------ voz local (todo en esta computadora)
  voiceStatus: () => request<VoiceStatus>("/api/voice"),
  voiceInstall: () => request<VoiceStatus>("/api/voice/install", { method: "POST" }),
  /** Oraciones ya preparadas para leer en voz alta. */
  voiceSentences: async (text: string, signal?: AbortSignal) => (await request<{ sentences: string[] }>("/api/voice/sentences", { ...json("POST", { text }), signal })).sentences,
  /** Audio (WAV) de una oración. */
  voiceSpeak: async (body: { text: string; voice?: string | null; speed?: number }, signal?: AbortSignal): Promise<ArrayBuffer> => {
    const payload: Record<string, unknown> = { text: body.text };
    if (body.voice) payload.voice = body.voice;
    if (body.speed) payload.speed = Math.max(0.6, Math.min(1.6, body.speed));
    let res: Response;
    try {
      res = await fetch(`${API_URL}/api/voice/speak`, { ...json("POST", payload), signal });
    } catch (e) {
      if (signal?.aborted) throw e;
      throw new ApiError(0, `No pude conectar con el servidor (${API_URL}).`);
    }
    if (!res.ok) throw new ApiError(res.status, errorDetail(await res.json().catch(() => null), "La voz local no está disponible."));
    return res.arrayBuffer();
  },
  /** Transcribe un mensaje HABLADO para el profesor. Nunca se usa con tomas cantadas. */
  voiceTranscribe: (wav: Blob, hint = "", signal?: AbortSignal) => {
    const form = new FormData();
    form.append("audio", wav, "mensaje.wav");
    if (hint) form.append("hint", hint.slice(0, 200));
    return request<Transcription>("/api/voice/transcribe", { method: "POST", body: form, signal });
  },
};
