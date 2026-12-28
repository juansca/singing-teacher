"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { api, API_URL } from "@/lib/api";
import { formatDate, formatDateTime, plural } from "@/lib/format";
import { errorMessage } from "@/lib/hooks";
import type { Health, SessionOut, Song } from "@/lib/types";

export default function HomePage() {
  const router = useRouter();
  const [health, setHealth] = useState<Health | null>(null);
  const [offline, setOffline] = useState("");
  const [songs, setSongs] = useState<Song[] | null>(null);
  const [sessions, setSessions] = useState<SessionOut[] | null>(null);
  const [title, setTitle] = useState("");
  const [url, setUrl] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    try {
      const [h, s, ss] = await Promise.all([api.health(), api.listSongs(), api.listSessions({ limit: 8 })]);
      setHealth(h);
      setSongs(s);
      setSessions(ss);
      setOffline("");
    } catch (e) {
      setOffline(errorMessage(e));
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const practice = async (songId: number) => {
    setBusy(true);
    setError("");
    try {
      const session = await api.createSession(songId);
      router.push(`/practice/${session.id}`);
    } catch (e) {
      setError(errorMessage(e));
      setBusy(false);
    }
  };

  const quickStart = async () => {
    if (!title.trim()) {
      setError("Ponele un nombre a la canción.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      const song = await api.createSong({ title: title.trim(), youtube_url: url.trim() });
      const session = await api.createSession(song.id);
      router.push(`/practice/${session.id}`);
    } catch (e) {
      setError(errorMessage(e));
      setBusy(false);
    }
  };

  const removeSong = async (song: Song) => {
    const extra = song.sessions_count > 0 ? ` Se borran también sus ${plural(song.sessions_count, "sesión", "sesiones")} y todas las tomas.` : "";
    if (!window.confirm(`¿Borrar «${song.title}»?${extra}`)) return;
    setError("");
    try {
      await api.deleteSong(song.id);
      await load();
    } catch (e) {
      setError(errorMessage(e));
    }
  };

  return (
    <main className="shell">
      <div className="stack loose">
        <section className="card hero">
          <div className="hero-art" aria-hidden="true">
            {[38, 64, 46, 82, 54, 96, 60, 74, 42, 66, 30].map((h, i) => (
              <i key={i} style={{ height: `${h}%`, animationDelay: `${i * -0.23}s` }} />
            ))}
          </div>
          <h1>
            ¿Qué <em>cantamos</em> hoy?
          </h1>
          <p className="muted">Pegá el enlace de YouTube, marcá un fragmento, cantalo con auriculares y recibí una sola cosa concreta para probar en el próximo intento.</p>
          <form
            className="quick-form"
            onSubmit={(e) => {
              e.preventDefault();
              void quickStart();
            }}
          >
            <label className="field">
              <span>Canción</span>
              <input type="text" value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Zamba para olvidar" maxLength={200} />
            </label>
            <label className="field">
              <span>
                Enlace de YouTube <span className="hint">(opcional: sin enlace, grabás a capela)</span>
              </span>
              <input type="url" value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://www.youtube.com/watch?v=…" inputMode="url" />
            </label>
            <button type="submit" className="btn primary" disabled={busy || Boolean(offline)}>
              Empezar a practicar
            </button>
          </form>
          {error && (
            <p className="note error" role="alert" style={{ marginTop: 14 }}>
              {error}
            </p>
          )}
        </section>

        {offline && (
          <div className="note error" role="alert">
            <div className="row between">
              <span>{offline}</span>
              <button type="button" className="btn small" onClick={() => void load()}>
                Reintentar
              </button>
            </div>
          </div>
        )}

        <div className="home-grid">
          <section className="card" aria-labelledby="songs-title">
            <div className="card-head">
              <h2 id="songs-title">Tus canciones</h2>
            </div>
            {songs === null ? (
              !offline && <p className="muted small">Cargando…</p>
            ) : songs.length === 0 ? (
              <div className="empty">
                <strong>Todavía no cargaste canciones</strong>
                Empezá con el formulario de arriba.
              </div>
            ) : (
              <ul className="songs">
                {songs.map((song) => (
                  <li key={song.id} className="song">
                    <button type="button" className="song-cover" disabled={busy} onClick={() => void practice(song.id)} aria-label={`Practicar ${song.title}`}>
                      {/* La tapa es la miniatura del video que ya se reproduce desde YouTube. */}
                      {song.video_id ? <img src={`https://i.ytimg.com/vi/${song.video_id}/mqdefault.jpg`} alt="" loading="lazy" /> : <span className="song-glyph">♪</span>}
                      <span className="song-play" aria-hidden="true">
                        ▶
                      </span>
                    </button>
                    <div className="title">{song.title}</div>
                    <div className="small muted">
                      {plural(song.fragments.length, "fragmento", "fragmentos")} · {song.last_practiced ? `última práctica: ${formatDate(song.last_practiced)}` : "sin practicar todavía"}
                      {!song.video_id && " · a capela"}
                    </div>
                    <div className="row" style={{ gap: 6 }}>
                      <button type="button" className="btn small primary" disabled={busy} onClick={() => void practice(song.id)}>
                        Practicar
                      </button>
                      <button type="button" className="btn small ghost danger" disabled={busy} onClick={() => void removeSong(song)} aria-label={`Borrar ${song.title}`}>
                        Borrar
                      </button>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section className="card" aria-labelledby="sessions-title">
            <div className="card-head">
              <h2 id="sessions-title">Sesiones recientes</h2>
              <Link href="/progress" className="small">
                Ver progreso
              </Link>
            </div>
            {sessions === null ? (
              !offline && <p className="muted small">Cargando…</p>
            ) : sessions.length === 0 ? (
              <div className="empty">
                <strong>Sin sesiones todavía</strong>
                Cada vez que practiques, la sesión queda guardada acá para retomarla.
              </div>
            ) : (
              <ul className="list">
                {sessions.map((s) => (
                  <li key={s.id}>
                    <div className="grow">
                      <div className="title">{s.song_title}</div>
                      <div className="small muted">
                        {formatDateTime(s.started_at)} · {plural(s.attempts_count, "toma", "tomas")}
                      </div>
                      {s.goal && <div className="small muted">Objetivo: {s.goal}</div>}
                    </div>
                    <Link href={`/practice/${s.id}`} className="btn small">
                      Retomar
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </div>

        {health && (
          <p className="status-line" role="status">
            <i className={`dot ${health.teacher_mode === "llm" ? "ok" : ""}`} aria-hidden="true" />
            <span className="grow">
            {health.teacher_mode === "llm" ? (
              <span>El profesor conversa usando el modelo {health.llm_model ?? "de lenguaje"}.</span>
            ) : (
              <span>
                El profesor está en <strong>modo básico</strong>: da devoluciones a partir de las mediciones, sin conversar libremente. Para activar el profesor conversacional, configurá{" "}
                <code className="mono">ANTHROPIC_API_KEY</code> en el backend.
              </span>
            )}
            <span className="faint"> · Servidor: {API_URL}</span>
            </span>
          </p>
        )}
      </div>
    </main>
  );
}
