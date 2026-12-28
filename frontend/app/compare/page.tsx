"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useMemo, useState } from "react";

import { NotationToggle, useNotation } from "@/components/NotationProvider";
import PitchCanvas from "@/components/PitchCanvas";
import type { PitchTrack } from "@/components/PitchCanvas";
import TeacherMessage from "@/components/TeacherMessage";
import { MetricChangeTable } from "@/components/Verdict";
import { api } from "@/lib/api";
import { formatTimeOfDay } from "@/lib/format";
import { errorMessage, useStoredState } from "@/lib/hooks";
import { feedbackFor, orderMessages, takeNumber } from "@/lib/session";
import { alignmentShift } from "@/lib/timing";
import type { AttemptComparison, AttemptDetail, SessionDetail } from "@/lib/types";

function alignInput(d: AttemptDetail) {
  return {
    firstReferenceStartS: d.analysis.reference_track[0]?.start_s ?? null,
    playbackOffsetS: d.attempt.playback_offset_s,
    firstNoteStartS: d.analysis.notes[0]?.start_s ?? null,
  };
}

function Group({ title, items, empty }: { title: string; items: string[]; empty: string }) {
  const { text: nt } = useNotation();
  return (
    <div>
      <h3>
        {title} ({items.length})
      </h3>
      {items.length === 0 ? (
        <p className="small faint" style={{ marginTop: 6 }}>
          {empty}
        </p>
      ) : (
        <ul>
          {items.map((t, i) => (
            <li key={i}>{nt(t)}</li>
          ))}
        </ul>
      )}
    </div>
  );
}

function Comparison() {
  const { text: nt } = useNotation();
  const params = useSearchParams();
  const beforeId = Number(params.get("before"));
  const afterId = Number(params.get("after"));
  const valid = Number.isInteger(beforeId) && Number.isInteger(afterId) && beforeId > 0 && afterId > 0 && beforeId !== afterId;

  const [before, setBefore] = useState<AttemptDetail | null>(null);
  const [after, setAfter] = useState<AttemptDetail | null>(null);
  const [cmp, setCmp] = useState<AttemptComparison | null>(null);
  const [session, setSession] = useState<SessionDetail | null>(null);
  const [error, setError] = useState("");
  const [cmpError, setCmpError] = useState("");
  const [view] = useStoredState<"simple" | "technical">("vc.view", "simple");

  useEffect(() => {
    if (!valid) return;
    let cancelled = false;
    setBefore(null);
    setAfter(null);
    setCmp(null);
    setSession(null);
    setError("");
    setCmpError("");
    Promise.all([api.getAttempt(beforeId), api.getAttempt(afterId)])
      .then(async ([b, a]) => {
        if (cancelled) return;
        setBefore(b);
        setAfter(a);
        const [c, s] = await Promise.allSettled([api.compare(beforeId, afterId), api.getSession(a.attempt.session_id)]);
        if (cancelled) return;
        if (c.status === "fulfilled") setCmp(c.value);
        else setCmpError(errorMessage(c.reason));
        if (s.status === "fulfilled") setSession({ ...s.value, messages: orderMessages(s.value.messages) });
      })
      .catch((e: unknown) => {
        if (!cancelled) setError(errorMessage(e));
      });
    return () => {
      cancelled = true;
    };
  }, [valid, beforeId, afterId]);

  const label = useCallback(
    (d: AttemptDetail, role: string) => {
      const n = session ? takeNumber(session.attempts, d.attempt.id) : 0;
      return n > 0 ? `Toma ${n} (${role})` : `Toma de las ${formatTimeOfDay(d.attempt.created_at)} (${role})`;
    },
    [session],
  );

  const tracks = useMemo<PitchTrack[]>(() => {
    if (!before || !after) return [];
    return [
      { key: `a${after.attempt.id}`, label: label(after, "después"), analysis: after.analysis, audioUrl: after.attempt.has_audio ? api.attemptAudioUrl(after.attempt.id) : null },
      {
        key: `b${before.attempt.id}`,
        label: label(before, "antes"),
        analysis: before.analysis,
        shiftS: alignmentShift(alignInput(after), alignInput(before)),
        audioUrl: before.attempt.has_audio ? api.attemptAudioUrl(before.attempt.id) : null,
      },
    ];
  }, [before, after, label]);

  if (!valid) {
    return (
      <main className="shell">
        <div className="empty">
          <strong>Elegí dos tomas para comparar</strong>
          En la pantalla de práctica, seleccioná una toma y usá «Comparar con…».
          <div style={{ marginTop: 14 }}>
            <Link href="/" className="btn">
              Ir al inicio
            </Link>
          </div>
        </div>
      </main>
    );
  }

  if (error) {
    return (
      <main className="shell">
        <div className="empty">
          <strong>No pude cargar las tomas</strong>
          {error}
          <div style={{ marginTop: 14 }}>
            <Link href="/" className="btn">
              Volver al inicio
            </Link>
          </div>
        </div>
      </main>
    );
  }

  if (!before || !after) {
    return (
      <main className="shell">
        <p className="row muted">
          <span className="spinner" aria-hidden="true" /> Cargando la comparación…
        </p>
      </main>
    );
  }

  const feedback = session ? feedbackFor(session.messages, after.attempt.id) : null;
  const noteChanges = cmp ? cmp.notes.flatMap((n) => n.changes) : [];
  const unmatched = cmp ? cmp.unmatched_before.length + cmp.unmatched_after.length : 0;

  return (
    <main className="shell">
      <div className="page-head">
        <div>
          <h1>Comparación de tomas</h1>
          <p className="sub">
            {session ? `${session.song.title} · ` : ""}
            {after.attempt.fragment_label} · {label(before, "antes")} y {label(after, "después")}
          </p>
        </div>
        <div className="row">
          <NotationToggle />
          <Link href={`/compare?before=${afterId}&after=${beforeId}`} className="btn small ghost">
            Invertir el orden
          </Link>
          <Link href={`/practice/${after.attempt.session_id}`} className="btn small">
            ← Volver a la práctica
          </Link>
        </div>
      </div>

      <div className="stack loose">
        <section className="card" aria-label="Curvas de afinación superpuestas">
          <PitchCanvas tracks={tracks} />
        </section>

        {cmpError && (
          <p className="note error" role="alert">
            {cmpError}
          </p>
        )}
        {cmp?.note && <p className="note warn">{nt(cmp.note)}</p>}

        {cmp && cmp.comparable && (
          <>
            <div className="grid-2">
              <section className="card" aria-labelledby="global-title">
                <div className="card-head">
                  <h2 id="global-title">Cambios generales</h2>
                </div>
                {cmp.summary.length === 0 ? <p className="small muted">No hay mediciones generales comparables entre estas dos tomas.</p> : <MetricChangeTable changes={cmp.summary} />}
              </section>

              <section className="card" aria-labelledby="notes-title">
                <div className="card-head">
                  <h2 id="notes-title">Cambios nota por nota</h2>
                </div>
                {noteChanges.length === 0 ? (
                  <p className="small muted">Ninguna nota cambió más que el margen de error de la medición.</p>
                ) : (
                  <MetricChangeTable changes={noteChanges} showWhere />
                )}
                {unmatched > 0 && (
                  <p className="small muted" style={{ marginTop: 12 }}>
                    Notas sin pareja en la otra toma:
                    {cmp.unmatched_before.length > 0 && ` antes: ${nt(cmp.unmatched_before.join(", "))}.`}
                    {cmp.unmatched_after.length > 0 && ` después: ${nt(cmp.unmatched_after.join(", "))}.`}
                  </p>
                )}
              </section>
            </div>

            <section className="card" aria-labelledby="events-title">
              <div className="card-head">
                <h2 id="events-title">Qué pasó con lo que se había detectado</h2>
              </div>
              <div className="cmp-groups">
                <Group title="Ya no aparece" items={cmp.events_resolved} empty="Nada se resolvió entre estas tomas." />
                <Group title="Sigue apareciendo" items={cmp.events_persisting} empty="Nada persiste." />
                <Group title="Apareció ahora" items={cmp.events_new} empty="Nada nuevo." />
              </div>
            </section>
          </>
        )}

        <section className="stack" aria-labelledby="teacher-title">
          <h2 id="teacher-title">Lo que dijo el profesor sobre la toma posterior</h2>
          {feedback ? (
            <TeacherMessage message={feedback} takeNumber={session ? takeNumber(session.attempts, after.attempt.id) : 0} technical={view === "technical"} />
          ) : (
            <p className="small muted">El profesor todavía no dio una devolución sobre esa toma. Podés pedirla desde la pantalla de práctica.</p>
          )}
        </section>
      </div>
    </main>
  );
}

export default function ComparePage() {
  return (
    <Suspense
      fallback={
        <main className="shell">
          <p className="muted">Cargando…</p>
        </main>
      }
    >
      <Comparison />
    </Suspense>
  );
}
