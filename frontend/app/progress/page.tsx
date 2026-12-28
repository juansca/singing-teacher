"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";

import { NotationToggle } from "@/components/NotationProvider";
import Sparkline from "@/components/Sparkline";
import { api } from "@/lib/api";
import { formatDateTime, formatNumber, formatShare, humanizeId, plural, unitDigits } from "@/lib/format";
import { errorMessage } from "@/lib/hooks";
import { eventLabel, TREND_LABELS } from "@/lib/labels";
import type { Profile, Progress, SessionOut, Song } from "@/lib/types";

const TREND_CLASS: Record<string, string> = { mejorando: "good", empeorando: "bad", estable: "flat", "datos insuficientes": "muted" };
const TREND_ICON: Record<string, string> = { mejorando: "↑", empeorando: "↓", estable: "=", "datos insuficientes": "·" };

/** Campo de texto que crece con su contenido, para que las entradas largas no queden cortadas. */
function AutoTextarea({ value, onChange, label }: { value: string; onChange: (value: string) => void; label: string }) {
  const ref = useRef<HTMLTextAreaElement>(null);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${el.scrollHeight + 2}px`;
  }, [value]);
  return <textarea ref={ref} className="autogrow grow" rows={1} value={value} aria-label={label} onChange={(e) => onChange(e.target.value.replace(/\n/g, " "))} />;
}

function EditableList({ label, hint, items, placeholder, onChange }: { label: string; hint: string; items: string[]; placeholder: string; onChange: (items: string[]) => void }) {
  const [draft, setDraft] = useState("");
  const add = () => {
    const v = draft.trim();
    if (!v) return;
    onChange([...items, v]);
    setDraft("");
  };
  return (
    <div className="field">
      <span>{label}</span>
      <span className="hint">{hint}</span>
      {items.length > 0 && (
        <ul className="editable-list">
          {items.map((item, i) => (
            <li key={i}>
              <AutoTextarea value={item} label={`${label} ${i + 1}`} onChange={(v) => onChange(items.map((x, j) => (j === i ? v : x)))} />
              <button type="button" className="btn small ghost" onClick={() => onChange(items.filter((_, j) => j !== i))} aria-label={`Quitar: ${item}`}>
                Quitar
              </button>
            </li>
          ))}
        </ul>
      )}
      <div className="row" style={{ flexWrap: "nowrap" }}>
        <input
          type="text"
          className="grow"
          value={draft}
          placeholder={placeholder}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") {
              e.preventDefault();
              add();
            }
          }}
        />
        <button type="button" className="btn small" onClick={add} disabled={!draft.trim()}>
          Agregar
        </button>
      </div>
    </div>
  );
}

export default function ProgressPage() {
  const [songs, setSongs] = useState<Song[]>([]);
  const [songId, setSongId] = useState<number | null>(null);
  const [progress, setProgress] = useState<Progress | null>(null);
  const [sessions, setSessions] = useState<SessionOut[] | null>(null);
  const [profile, setProfile] = useState<Profile | null>(null);
  const [savedProfile, setSavedProfile] = useState("");
  const [profileState, setProfileState] = useState<"idle" | "saving" | "saved">("idle");
  const [error, setError] = useState("");

  const loadAll = useCallback(async () => {
    setError("");
    try {
      const [s, ss, p] = await Promise.all([api.listSongs(), api.listSessions({ limit: 50 }), api.getProfile()]);
      setSongs(s);
      setSessions(ss);
      setProfile(p);
      setSavedProfile(JSON.stringify(p));
    } catch (e) {
      setError(errorMessage(e));
    }
  }, []);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  useEffect(() => {
    let cancelled = false;
    api
      .progress(songId)
      .then((p) => {
        if (!cancelled) setProgress(p);
      })
      .catch((e: unknown) => {
        if (!cancelled) setError(errorMessage(e));
      });
    return () => {
      cancelled = true;
    };
  }, [songId, sessions]);

  const removeSession = async (s: SessionOut) => {
    if (!window.confirm(`¿Borrar la sesión de «${s.song_title}» del ${formatDateTime(s.started_at)}? Se borran sus ${plural(s.attempts_count, "toma", "tomas")}.`)) return;
    setError("");
    try {
      await api.deleteSession(s.id);
      setSessions(await api.listSessions({ limit: 50 }));
    } catch (e) {
      setError(errorMessage(e));
    }
  };

  const saveProfile = async () => {
    if (!profile) return;
    setProfileState("saving");
    setError("");
    try {
      const clean: Profile = { ...profile, name: profile.name.trim(), goals: profile.goals.map((g) => g.trim()).filter(Boolean), teacher_indications: profile.teacher_indications.map((g) => g.trim()).filter(Boolean) };
      const saved = await api.putProfile(clean);
      setProfile(saved);
      setSavedProfile(JSON.stringify(saved));
      setProfileState("saved");
    } catch (e) {
      setProfileState("idle");
      setError(errorMessage(e));
    }
  };

  const wipe = async () => {
    if (!window.confirm("¿Borrar TODOS tus datos? Se eliminan las grabaciones, los análisis, las sesiones, las canciones y tu perfil. No se puede deshacer.")) return;
    setError("");
    try {
      await api.deleteAllData();
      setSongId(null);
      await loadAll();
    } catch (e) {
      setError(errorMessage(e));
    }
  };

  const dims = progress ? Object.entries(progress.dimensions) : [];
  const hasData = Boolean(progress && progress.attempts_considered > 0);
  const profileDirty = profile !== null && JSON.stringify(profile) !== savedProfile;

  return (
    <main className="shell">
      <div className="page-head">
        <div>
          <h1>Tu progreso</h1>
          <p className="sub">
            {progress && hasData
              ? `${plural(progress.attempts_considered, "toma medida", "tomas medidas")} en ${plural(progress.sessions, "sesión", "sesiones")}.`
              : "Cómo vienen tus prácticas a lo largo del tiempo."}
          </p>
        </div>
        {songs.length > 0 && (
          <label className="field" style={{ minWidth: 220 }}>
            <span>Canción</span>
            <select value={songId ?? ""} onChange={(e) => setSongId(e.target.value ? Number(e.target.value) : null)}>
              <option value="">Todas las canciones</option>
              {songs.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.title}
                </option>
              ))}
            </select>
          </label>
        )}
      </div>

      <div className="stack loose">
        {error && (
          <p className="note error" role="alert">
            {error}
          </p>
        )}

        <section className="stack" aria-labelledby="dims-title">
          <h2 id="dims-title">Dimensiones</h2>
          {!progress ? (
            !error && <p className="muted small">Cargando…</p>
          ) : !hasData ? (
            <div className="empty">
              <strong>Todavía no hay mediciones</strong>
              Grabá algunas tomas y acá vas a ver cómo evolucionan tu afinación, tus finales y tu estabilidad.
              <div style={{ marginTop: 14 }}>
                <Link href="/" className="btn">
                  Ir a practicar
                </Link>
              </div>
            </div>
          ) : (
            <>
              <div className="dim-grid">
                {dims.map(([key, d]) => {
                  const last = d.series[d.series.length - 1];
                  return (
                    <article className="card dim" key={key}>
                      <div className="stack tight">
                        <div className="small muted">{d.label}</div>
                        {last ? (
                          <>
                            <div className="value">
                              {formatNumber(last.value, unitDigits(d.unit))} <small>{d.unit} en la última sesión</small>
                            </div>
                            <div>
                              <span className={`badge ${TREND_CLASS[d.trend] ?? "muted"}`}>
                                <span aria-hidden="true">{TREND_ICON[d.trend] ?? "·"}</span>
                                {TREND_LABELS[d.trend] ?? d.trend}
                              </span>
                            </div>
                            <Sparkline series={d.series} unit={d.unit} />
                            <div className="tiny faint">
                              {plural(d.sessions, "sesión", "sesiones")}
                              {d.lower_is_better ? " · menos es mejor" : ""}
                            </div>
                          </>
                        ) : (
                          <p className="small faint">Sin datos todavía{key === "afinacion" || key === "ritmo" ? ": hace falta una melodía de referencia." : "."}</p>
                        )}
                      </div>
                    </article>
                  );
                })}
              </div>
              {progress.note && <p className="tiny faint">{progress.note}</p>}
            </>
          )}
        </section>

        {hasData && progress && (
          <div className="grid-2">
            <section className="card" aria-labelledby="rec-title">
              <div className="card-head">
                <h2 id="rec-title">Dificultades que se repiten</h2>
              </div>
              {progress.recurring_difficulties.length === 0 ? (
                <p className="muted small">No aparece ninguna dificultad repetida en tus tomas.</p>
              ) : (
                <ul className="list">
                  {progress.recurring_difficulties.map((r) => (
                    <li key={r.event}>
                      <div className="grow">
                        <div className="title">{eventLabel(r.event)}</div>
                        <div className="small muted">
                          En {formatShare(r.share_of_attempts)} de las tomas ({r.attempts_with_event}) · {r.scope}
                        </div>
                      </div>
                      <div className="sharebar" role="img" aria-label={`${formatShare(r.share_of_attempts)} de las tomas`}>
                        <i style={{ width: `${Math.round(r.share_of_attempts * 100)}%` }} />
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </section>

            <section className="card" aria-labelledby="iv-title">
              <div className="card-head">
                <h2 id="iv-title">Consignas que probaste</h2>
              </div>
              {progress.interventions.length === 0 ? (
                <p className="muted small">Cuando repitas una toma después de una consigna, acá vas a ver cuáles te funcionaron.</p>
              ) : (
                <ul className="list">
                  {progress.interventions.map((iv) => {
                    const other = iv.times - iv.improved - iv.unchanged - iv.worsened;
                    return (
                      <li key={iv.intervention_id}>
                        <div className="grow">
                          <div className="title">{iv.title?.trim() || humanizeId(iv.intervention_id)}</div>
                          <div className="small muted">
                            {iv.times === 1 ? "Probada 1 vez" : `Probada ${iv.times} veces`} · mejoró {iv.improved}
                            {iv.unchanged > 0 && ` · sin cambio ${iv.unchanged}`}
                            {iv.worsened > 0 && ` · empeoró ${iv.worsened}`}
                            {other > 0 && ` · no medible ${other}`}
                          </div>
                        </div>
                        <span className={`badge ${iv.improved > 0 ? "good" : "flat"}`}>
                          {iv.improved} de {iv.times}
                        </span>
                      </li>
                    );
                  })}
                </ul>
              )}
            </section>
          </div>
        )}

        <section className="card" aria-labelledby="past-title">
          <div className="card-head">
            <h2 id="past-title">Sesiones anteriores</h2>
          </div>
          {sessions === null ? (
            !error && <p className="muted small">Cargando…</p>
          ) : sessions.length === 0 ? (
            <div className="empty">
              <strong>Sin sesiones todavía</strong>
              Tus prácticas van a quedar guardadas acá.
            </div>
          ) : (
            <ul className="list">
              {sessions
                .filter((s) => songId === null || s.song_id === songId)
                .map((s) => (
                  <li key={s.id}>
                    <div className="grow">
                      <div className="title">{s.song_title}</div>
                      <div className="small muted">
                        {formatDateTime(s.started_at)} · {plural(s.attempts_count, "toma", "tomas")}
                        {s.goal ? ` · Objetivo: ${s.goal}` : ""}
                      </div>
                    </div>
                    <div className="row" style={{ gap: 6 }}>
                      <Link href={`/practice/${s.id}`} className="btn small">
                        Abrir
                      </Link>
                      <button type="button" className="btn small ghost danger" onClick={() => void removeSession(s)}>
                        Borrar
                      </button>
                    </div>
                  </li>
                ))}
            </ul>
          )}
        </section>

        <div className="grid-2">
          <section className="card" aria-labelledby="profile-title">
            <div className="card-head">
              <h2 id="profile-title">Tu perfil</h2>
            </div>
            {profile ? (
              <form
                className="stack"
                onSubmit={(e) => {
                  e.preventDefault();
                  void saveProfile();
                }}
              >
                <label className="field">
                  <span>Nombre</span>
                  <input
                    type="text"
                    value={profile.name}
                    onChange={(e) => {
                      setProfile({ ...profile, name: e.target.value });
                      setProfileState("idle");
                    }}
                    placeholder="¿Cómo te llamás?"
                  />
                </label>
                <EditableList
                  label="Objetivos"
                  hint="Qué querés lograr con tu voz."
                  items={profile.goals}
                  placeholder="Sostener mejor las notas largas"
                  onChange={(goals) => {
                    setProfile({ ...profile, goals });
                    setProfileState("idle");
                  }}
                />
                <EditableList
                  label="Indicaciones de tu profesor o profesora"
                  hint="El profesor virtual las tiene en cuenta en sus devoluciones."
                  items={profile.teacher_indications}
                  placeholder="Cuidar el apoyo en los finales de frase"
                  onChange={(teacher_indications) => {
                    setProfile({ ...profile, teacher_indications });
                    setProfileState("idle");
                  }}
                />
                <div className="field">
                  <span>Notación de las notas</span>
                  <span className="hint">Cómo se nombran las notas en toda la app.</span>
                  <div>
                    <NotationToggle />
                  </div>
                </div>
                <div className="row">
                  <button type="submit" className="btn primary" disabled={!profileDirty || profileState === "saving"}>
                    Guardar perfil
                  </button>
                  {profileState === "saved" && !profileDirty && (
                    <span className="small muted" role="status">
                      Guardado.
                    </span>
                  )}
                </div>
              </form>
            ) : (
              !error && <p className="muted small">Cargando…</p>
            )}
          </section>

          <section className="card" aria-labelledby="privacy-title">
            <div className="card-head">
              <h2 id="privacy-title">Privacidad</h2>
            </div>
            <div className="stack">
              <p className="muted">
                Tus grabaciones y mediciones quedan en esta computadora: el servidor de la app corre acá, no en la nube. Lo único que sale es texto y mediciones (nunca audio) hacia el
                modelo de lenguaje, y solo cuando está activo el profesor conversacional. La voz y el dictado locales también funcionan en esta computadora.
              </p>
              <p className="muted">
                Podés borrar el audio de una toma (conservando sus mediciones) o la toma completa desde la pantalla de práctica, y una sesión entera desde esta página.
              </p>
              <div>
                <button type="button" className="btn danger" onClick={() => void wipe()}>
                  Borrar todos mis datos
                </button>
              </div>
            </div>
          </section>
        </div>
      </div>
    </main>
  );
}
