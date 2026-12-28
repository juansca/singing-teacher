/**
 * Tipos del contrato HTTP del backend (escritos a mano; fuente de verdad:
 * docs/openapi.json, backend/vocalcoach/api/schemas.py, acoustics/schema.py,
 * acoustics/compare.py, agent/reply.py y progress/skill_model.py).
 *
 * Las fechas llegan como ISO 8601 en UTC *sin* zona horaria: usar `parseApiDate`.
 */

// ------------------------------------------------------------------ general

export interface Health {
  status: string;
  teacher_mode: "llm" | "basic";
  llm_model: string | null;
  engine: Record<string, unknown>;
  analysis_schema_version: string;
  skills: string[];
}

export interface Profile {
  name: string;
  goals: string[];
  teacher_indications: string[];
  preferences: Record<string, unknown>;
}

// ------------------------------------------------------- canciones y fragmentos

export interface FragmentIn {
  label: string;
  /** Segundos en el video. */
  start_s: number;
  end_s: number;
}

export interface Fragment extends FragmentIn {
  id: number;
  song_id: number;
  has_reference: boolean;
  reference_source: string | null;
  attempts_count: number;
}

export interface SongIn {
  title: string;
  youtube_url: string;
}

export interface Song {
  id: number;
  title: string;
  youtube_url: string;
  /** Vacío si la canción no tiene video. */
  video_id: string;
  created_at: string;
  fragments: Fragment[];
  sessions_count: number;
  last_practiced: string | null;
}

// --------------------------------------------------------- melodía de referencia

export interface RefNote {
  /** Segundos desde el inicio del fragmento. */
  start_s: number;
  end_s: number;
  midi: number;
  name?: string | null;
}

export interface Reference {
  fragment_id: number;
  /** "manual" | "midi" | "musicxml" | "grabación" */
  source: string;
  notes: RefNote[];
}

export interface ReferenceTextIn {
  text: string;
  bpm?: number | null;
  offset_s?: number;
  transpose?: number;
}

// --------------------------------------------------------------------- sesiones

export interface SessionOut {
  id: number;
  song_id: number;
  song_title: string;
  goal: string;
  notes: string;
  started_at: string;
  attempts_count: number;
}

export interface AttemptOut {
  id: number;
  session_id: number;
  fragment_id: number;
  fragment_label: string;
  created_at: string;
  playback_offset_s: number | null;
  has_audio: boolean;
  has_reference: boolean;
  quality: QualityLevel | string;
  /** `Summary` serializado sin los campos nulos. */
  summary: Partial<Summary>;
  event_counts: Partial<Record<EventType, number>>;
}

export interface AttemptDetail {
  attempt: AttemptOut;
  analysis: VocalAnalysis;
}

export interface InterventionTarget {
  metric: string;
  scope: "note" | "phrase" | "global";
  ref_index?: number | null;
  note_index?: number | null;
  phrase_index?: number | null;
  goal?: "toward_zero" | "decrease" | "increase" | null;
  min_change?: number | null;
}

export interface Intervention {
  id: number;
  session_id: number;
  fragment_id: number;
  source_attempt_id: number;
  skill_id: string;
  catalog_id: string;
  event_type: string;
  where: string;
  instruction: string;
  target: InterventionTarget;
  /** "active" | "evaluated" | "abandoned" */
  status: string;
  verdict: string;
  result: Partial<Evaluation>;
  evaluated_attempt_id: number | null;
  created_at: string;
}

export type MessageRole = "user" | "teacher" | "event";

export interface Message {
  id: number;
  session_id: number;
  role: MessageRole | string;
  content: string;
  attempt_id: number | null;
  /** Para `role: "teacher"` es un `TeacherPayload`; vacío en los demás. */
  payload: Partial<TeacherPayload>;
  created_at: string;
}

export interface SessionDetail {
  session: SessionOut;
  song: Song;
  messages: Message[];
  attempts: AttemptOut[];
  interventions: Intervention[];
}

export interface TeacherTurn {
  user_message: Message | null;
  message: Message;
  interventions: Intervention[];
}

// --------------------------------------------------------- respuesta del profesor

export interface Highlight {
  attempt_id: number;
  start_s: number;
  end_s: number;
  label: string;
}

export interface Observation {
  /** Id de evento (e3), nota (n4) o frase (p1); o comparison/evaluation/summary/history/profile. */
  source: string;
  attempt_id: number;
  statement: string;
}

export interface Hypothesis {
  statement: string;
  alternatives: string[];
}

export interface NextStep {
  type: "repeat" | "modified" | "advance" | "rerecord" | "talk" | "none";
  instruction: string;
  will_measure: string;
}

export interface TeacherReply {
  message: string;
  highlights: Highlight[];
  observations: Observation[];
  hypotheses: Hypothesis[];
  principle: string;
  next_step: NextStep;
  skills_used: string[];
}

export interface ToolCall {
  tool: string;
  args: Record<string, unknown>;
  error: boolean;
}

export type Verdict = "mejoró" | "sin_cambio" | "empeoró" | "no_medible";

export interface MetricChange {
  metric: string;
  unit: string;
  /** 'global', 'frase N' o la nota (p. ej. 'E4 (n4)'). */
  where: string;
  before: number | null;
  after: number | null;
  change: number | null;
  /** Cambio mínimo considerado real (ruido de medición). */
  threshold: number;
  verdict: Verdict;
}

/** Veredicto objetivo de la intervención anterior (se serializa sin campos nulos). */
export interface Evaluation {
  verdict: Verdict;
  target: InterventionTarget;
  result?: MetricChange;
  reason: string;
  side_effects: MetricChange[];
  also_improved: MetricChange[];
  intervention_id?: number;
  catalog_id?: string;
  instruction?: string;
  before_attempt_id?: number;
  after_attempt_id?: number;
}

export interface TeacherPayload {
  reply: TeacherReply;
  mode: "llm" | "basic";
  fallback_note: string;
  grounding_warnings: string[];
  tools: ToolCall[];
  intervention_ids: number[];
  evaluation: Evaluation | null;
}

// ------------------------------------------------------------ análisis acústico

export type QualityLevel = "alta" | "media" | "baja";
export type DeviationBasis = "reference" | "nearest_semitone";

export interface SignalQuality {
  snr_db: number | null;
  clipping_fraction: number;
  voiced_fraction: number;
  mean_voicing_prob: number;
  level: QualityLevel;
  warnings: string[];
}

export interface Vibrato {
  present: boolean;
  rate_hz: number | null;
  /** Semi-amplitud (±) de la oscilación. */
  extent_cents: number | null;
  regularity: number | null;
}

export interface NoteEnergy {
  mean_db: number;
  slope_db_per_s: number;
  end_drop_db: number;
}

export interface NoteBrightness {
  centroid_hz: number;
  centroid_slope_hz_per_s: number;
  hf_ratio: number;
}

export interface NoteTiming {
  /** Inicio cantado menos inicio de referencia (+ = tarde). */
  onset_dev_s: number | null;
  duration_ratio: number;
}

export interface NoteAnalysis {
  id: string;
  index: number;
  phrase_id: string;
  start_s: number;
  end_s: number;
  duration_s: number;
  ref_index: number | null;
  target_midi: number | null;
  target_name: string | null;
  pitch_hz: number | null;
  pitch_midi: number | null;
  pitch_name: string | null;
  deviation_basis: DeviationBasis;
  core_cents: number | null;
  onset_cents: number | null;
  end_cents: number | null;
  drift_cents_per_s: number | null;
  drift_total_cents: number | null;
  stability_cents: number | null;
  fast_variation_cents: number | null;
  settle_time_s: number | null;
  vibrato: Vibrato | null;
  energy: NoteEnergy | null;
  brightness: NoteBrightness | null;
  timing: NoteTiming | null;
  voiced_coverage: number;
  confidence: number;
  /** Incluye `fuera_de_la_toma` (la nota de la referencia no entró en la grabación) y `fuera_de_rango`. */
  flags: string[];
}

export type EventType =
  | "pitch_deviation"
  | "wrong_note"
  | "end_drift"
  | "onset_glide"
  | "instability"
  | "vibrato"
  | "energy_decay"
  | "timing_deviation"
  | "note_missing"
  | "low_confidence"
  | "phrase_tendency"
  | "progressive_drift";

export type EventDirection = "flat" | "sharp" | "falling" | "rising" | "early" | "late" | "from_below" | "from_above";

export interface AnalysisEvent {
  id: string;
  type: EventType;
  note_id: string | null;
  phrase_id: string | null;
  start_s: number;
  end_s: number;
  direction: EventDirection | null;
  /** 0..1 según magnitud medida (no importancia pedagógica). */
  severity: number;
  confidence: number;
  possibly_expressive: boolean;
  evidence: Record<string, unknown>;
  description: string;
}

export interface PhraseAnalysis {
  id: string;
  index: number;
  start_s: number;
  end_s: number;
  note_ids: string[];
  mean_signed_cents: number | null;
  mean_abs_cents: number | null;
  energy_start_db: number | null;
  energy_peak_db: number | null;
  energy_end_db: number | null;
  final_note_id: string | null;
}

export interface ReferenceInfo {
  available: boolean;
  source: string | null;
  n_notes: number;
  notes_matched: number;
  /** Transporte detectado entre lo cantado y la referencia (p. ej. -12 = una octava abajo). */
  transposition_semitones: number | null;
  /** Latencia global estimada entre reproducción y grabación. */
  time_offset_s: number | null;
  note: string;
  /** Qué tan bien calza lo cantado con la referencia (campo nuevo, opcional). */
  fit?: "buena" | "dudosa" | null;
  fit_error_semitones?: number | null;
}

export interface Summary {
  duration_s: number;
  n_notes: number;
  n_phrases: number;
  pitch_range: string[] | null;
  mean_signed_cents: number | null;
  mean_abs_cents: number | null;
  median_abs_cents: number | null;
  p90_abs_cents: number | null;
  pct_within_25_cents: number | null;
  pct_within_50_cents: number | null;
  onset_mean_cents: number | null;
  ending_mean_drift_cents: number | null;
  sustained_notes: number;
  sustained_stability_cents: number | null;
  onset_timing_std_s: number | null;
  tuning_offset_cents: number | null;
  reliable_notes: number;
}

/** Nota de la referencia ya ubicada en el tiempo de la toma y transportada. */
export interface ReferenceBar {
  start_s: number;
  end_s: number;
  midi: number;
  name: string;
}

export interface Contour {
  fps: number;
  t: number[];
  /** `null` = sin voz. */
  midi: (number | null)[];
  rms_db: number[];
  voiced_prob: number[];
}

export interface VocalAnalysis {
  schema_version: string;
  analysis_id: string;
  engine: Record<string, unknown>;
  quality: SignalQuality;
  reference: ReferenceInfo;
  summary: Summary;
  phrases: PhraseAnalysis[];
  notes: NoteAnalysis[];
  events: AnalysisEvent[];
  contour: Contour;
  reference_track: ReferenceBar[];
}

// ------------------------------------------------------------------ comparación

export interface NoteChange {
  label: string;
  before_id: string;
  after_id: string;
  changes: MetricChange[];
}

export interface AttemptComparison {
  before_id: string;
  after_id: string;
  comparable: boolean;
  note: string;
  summary: MetricChange[];
  notes: NoteChange[];
  events_resolved: string[];
  events_persisting: string[];
  events_new: string[];
  unmatched_before: string[];
  unmatched_after: string[];
}

// ------------------------------------------------------------------------- voz

export interface VoiceStatus {
  tts: { engine: string; package_installed: boolean; voice: string; ready: boolean; installed_voices: string[] };
  stt: { engine: string; package_installed: boolean; model: string; ready: boolean };
  /** Hay una descarga de voz/modelo en curso. */
  downloading: boolean;
  error: string;
  /** Instrucciones para instalar la voz local cuando faltan los paquetes. */
  install_hint: string;
}

export interface Transcription {
  text: string;
  duration_s: number;
  no_speech: boolean;
}

// --------------------------------------------------------------------- progreso

export interface ProgressPoint {
  session_id: number;
  /** AAAA-MM-DD */
  date: string;
  song: string;
  value: number;
  attempts: number;
}

export type Trend = "mejorando" | "empeorando" | "estable" | "datos insuficientes";

export interface ProgressDimension {
  label: string;
  unit: string;
  lower_is_better: boolean;
  series: ProgressPoint[];
  trend: Trend | string;
  sessions: number;
}

export interface RecurringDifficulty {
  event: EventType | string;
  attempts_with_event: number;
  /** 0..1 */
  share_of_attempts: number;
  by_song: Record<string, number>;
  scope: string;
}

export interface InterventionStats {
  /** Id de catálogo de la consigna. */
  intervention_id: string;
  /** Nombre legible de la consigna (campo nuevo, opcional). */
  title?: string | null;
  times: number;
  improved: number;
  unchanged: number;
  worsened: number;
}

export interface Progress {
  attempts_considered: number;
  sessions: number;
  dimensions: Record<string, ProgressDimension>;
  recurring_difficulties: RecurringDifficulty[];
  interventions: InterventionStats[];
  note: string;
}
