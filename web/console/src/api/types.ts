// Shapes returned by cellenv-server /api/v1 (services/server). Kept by hand; proto/v1 has the JSON schemas.
export type JobState = 'QUEUED' | 'ASSIGNED' | 'RUNNING' | 'COMPLETED' | 'FAILED' | 'REJECTED' | 'CANCELLED'

export interface Me { id: string; name: string; role: 'researcher' | 'approver' | 'operator' | 'admin'; can: string[]; lab: string }

export interface TemplateInfo {
  id: string; version: string; title: string; description: string; stimulates: boolean
  estimated_duration_s: number | null; channels: { param: 'channels' | 'input_channels'; min: number | null; max: number | null } | null
  // Every channel parameter, with what it is for: a hole has a purpose and the schema cannot tell the two
  // apart, so the server says which parameter is stimulated and which is listened to.
  channel_params: { param: string; role: 'stim' | 'observe'; min: number | null; max: number | null }[] | null
  params: { properties: Record<string, ParamSchema>; required?: string[] }
  envelope: Record<string, unknown> | null
}
export interface ParamSchema {
  type?: string; title?: string; description?: string; default?: unknown; minimum?: number; maximum?: number
  exclusiveMinimum?: number; exclusiveMaximum?: number; enum?: unknown[]; items?: ParamSchema; anyOf?: ParamSchema[]
  minItems?: number; maxItems?: number
}

/** The geometry of an array: where each site sits, in micrometres. */
export interface ArrayGeom { name?: string | null; pitch_um?: number | null; electrodes: { channel: number; x_um: number; y_um: number }[] }
export interface Device {
  id: string; name: string; kind: string; driver: 'inproc' | 'agent'; enabled: boolean
  status: 'online' | 'unreachable' | 'never_connected' | 'disabled'; last_seen: number | null
  agent_version: string | null; templates: Record<string, string> | null; running_job: string | null
  queue?: { position: number; ahead: number; wait_s: number; score?: number | null }
  /** What the device said it is at its last handshake, and what the lab declared it is. */
  info?: Record<string, unknown> | null
  declared?: { layout?: string; channel_count?: number; calls?: string[] } & Record<string, unknown> | null
  /** Where this device's sites sit, as an agent read them or as the named array has them. */
  array?: ArrayGeom | null
  /** The validation record that still stands for this device, as the server reads it. */
  validation?: { job_id: string; verdict: string; measured_at: number | null; digest: string | null
    round_trip_p99_ms: number | null; items: string[] } | null
}
export interface Term { name: string | null; id: string | null }
export interface CultureDescription { species?: Term; cell_line?: Term; cell_type?: Term }
/** A template held on a culture because a run of it left the culture much less active. */
export interface Hold { template: string; job_id: string; pre_hz: number; post_hz: number; created_at: number }
export interface Culture {
  id: string; label: string; device_id: string; plated_at: number | null; health: number | null
  status: 'active' | 'resting' | 'degraded' | 'retired'; simulated: boolean; rest_until: number; notes: string | null
  description: CultureDescription | null
  budget?: { used_nc: number; cap_nc: number | null; pct: number | null }
  history?: { ts: number; health: number; job_id: string | null }[]
  holds?: Hold[]
}
/** One run on a culture's timeline. `charge_nc` is what was admitted; without a result there is only `planned_nc`. */
export interface TimelineRun {
  id: string; template: string; state: JobState; code: string | null; started_at: number; ended_at: number | null; project: string | null
  amplitude_ua: number | null; width_us: number | null
  charge_nc: number | null; planned_nc: number | null; delivered_nc: number | null; unconfirmed: number | null; denied: number | null; health?: number | null
}
/** A UTC day, which is the day the daily budget counts by. The cap is null on a past day without a run. */
export interface TimelineDay {
  day: string; charge_nc: number; cap_nc: number | null; full_cap_nc: number | null; health: number | null; runs: TimelineRun[]
}
export interface CultureTimeline {
  culture: Pick<Culture, 'id' | 'label' | 'device_id' | 'health' | 'status' | 'simulated' | 'plated_at' | 'description'>
  resets_at: number; days: TimelineDay[]
}

export interface Check {
  code: string; ok: boolean; value: unknown; limit: unknown; unit: string; source: string[]; message: string
  blocked?: number[]; selected?: number[]; blocked_by_policy?: number[]; step?: number; scale?: number
}
export interface Fix { param: string; value: unknown }
export interface Validation {
  allowed: boolean; denied: string[]; checks: Check[]; spec_errors: string[]
  template: { id: string; version: string }
  device: { id: string; name: string; status: string; kind: string }
  culture: { id: string; label: string; health: number | null; status: string }
  layers: { kind: string; name: string; digest: string }[]
  policy: { id: string; version: string; digest: string } | null
  estimate: { pulses: number; charge_nc: number; duration_s: number } | null
  budget: { culture: string; used_nc: number; added_nc: number; cap_nc: number | null } | null
  queue?: { position: number; ahead: number; wait_s: number; score?: number | null }
  fixes: Record<string, Fix>
}

export interface JobEvent { seq: number; ts: number; kind: string; data: Record<string, unknown> }
export interface Job {
  id: string; template: string; template_version: string; params: Record<string, unknown>
  device_id: string; device_name: string | null; culture_id: string; culture_label: string | null; project: string | null
  state: JobState; code: string | null; error: string | null; simulated: boolean; cancel_requested: boolean
  estimate_s: number | null; charge_nc: number | null; progress: { phase: string; done: number; total: number } | null
  created_by: string; created_at: number; assigned_at: number | null; acked_at: number | null
  started_at: number | null; ended_at: number | null; lease_until: number | null
  summary: Record<string, unknown> | null; manifest: Manifest | null
  policy: { digest: string | null; layers: { kind: string; name: string; digest: string }[]; denied: string[] }
  queue?: { position: number; wait_s: number; culture_rest_s?: number; held?: boolean; score?: number | null }
  events?: JobEvent[]
  provenance?: Provenance | null
  /** The film this run was submitted with, and where it sat, when it was submitted with one. */
  film?: { holes: { id: string; param: string; role: 'stim' | 'observe'; x_um: number; y_um: number
                    rotation_deg?: number }[] } | null
  placement?: { x_um: number; y_um: number; rotation_deg: number
                moved?: Record<string, { dx_um: number; dy_um: number }>
                sites?: { id: string; channel: number; error_um: number }[] } | null
  study_id: string | null; arm: string | null
}
/** A preregistered study: what was planned, and what each arm has been given and finished. */
export interface Study {
  id: string; title: string; question: string; hypothesis: string
  template: string; template_version: string; params: Record<string, unknown>
  arms: StudyArm[]; control: string | null; digest: string; status: 'open' | 'closed'; notes: string | null
  approval: StudyApprovalState | null
  /** The holes this study registered in place of channel numbers, where it registered any. */
  film: { holes: { id: string; param: string; role: 'stim' | 'observe'; x_um: number; y_um: number }[] } | null
  registered_by: string; registered_by_name: string; registered_at: number
  closed_at: number | null; closed_by_name: string | null; close_note: string | null
  planned: number; assigned: number; completed: number; complete: boolean
  runs?: { id: string; arm: string | null; state: JobState; code: string | null; culture_id: string | null; created_at: number; ended_at: number | null }[]
}
/** The ethics approval a study runs under, with where it stands today. `days_left` is null where the
 *  approval has no end date; 0 means it covers today and nothing after. */
export interface StudyApprovalState {
  authority: string; protocol_id: string; approved_on: string; expires_on: string | null
  scope_note: string | null; expired: boolean; days_left: number | null
}

/** A random-intercept fit over a study's finished runs: cultures are not treated as independent runs. */
export interface StudyAnalysis {
  spec: string; response: string; group: string; fixed: string; covariates: string[]
  reference: string; levels: string[]; n: number; groups: number
  groups_recorded: boolean; group_term: boolean
  runs_per_level: Record<string, number>
  /** sigma_u and icc are null where the fit had no culture term: not estimated, not zero. */
  sigma_u: number | null; sigma_e: number; icc: number | null; loglik_reml: number | null
  means: Record<string, [number, number | null, number | null]>
  contrasts: Effect[]; coefficients: Effect[]
  dropped: number; notes: AnalysisNote[]
  study: { id: string; title: string; digest: string; runs: number }
}
/** A caveat on the fit. `code` is what to say it by; `text` is the English the server wrote. */
export interface AnalysisNote { code: string; text: string; values: Record<string, string> }
export interface Effect {
  name: string; estimate: number; se: number; df: number
  /** null where it is not defined: no degrees of freedom left, or runs that recorded the same number. */
  t: number | null; p: number | null; ci_low: number | null; ci_high: number | null
  basis: 'between' | 'within'
}
export interface StudyArm {
  name: string; params: Record<string, unknown>; planned_n: number
  assigned: number; completed: number; remaining: number; is_control: boolean
}
/** Fixed when the job is assigned: what research analysis needs on every run. */
export interface Provenance {
  culture: { id: string; label: string; health: number | null; div_days: number | null; description?: CultureDescription | null }
  stimulation_before_nc: { today: number; yesterday: number }
  device: { id: string; name: string; kind: string | null; driver: string | null; backend: string | null
    agent_version: string | null
    /** The array as it stood when this run was assigned, which is how the run is drawn ever after. */
    array?: ArrayGeom | null }
  template: { id: string; version: string }
  study?: { id: string; arm: string | null; digest: string | null }
  policy_digest: string | null
  server_version: string
}
export interface Manifest {
  format: string; state: string; files: { name: string; bytes: number; sha256: string }[]
  total_charge_nc?: number; safety?: { policy: { id: string; version: string; digest: string }; audit_head: string; denied?: number }
  [k: string]: unknown
}
export interface ChainStatus { ok: boolean; broken_at: number | null; entries: number; head: string | null; signed: boolean; checked_at?: number
  /** The copy of the last hash kept outside the database; absent or null when none is set up. */
  witness?: { ok: boolean; error?: string | null } | null }
export interface AuditEntry {
  seq: number; ts: number; stage: string; job_id: string | null; culture_id: string | null
  decision: 'pass' | 'deny' | 'record'; code: string | null; message: string; hash: string; data?: Record<string, unknown>
}
export interface Results {
  job: Job; summary: Record<string, unknown> | null; manifest: Manifest | null
  baseline_pre: Record<string, unknown> | null; baseline_post: Record<string, unknown> | null
  heat: { values: number[] | null; kind: string; stim_channels: number[] }
  trials: number[]
  previous: { id: string; summary: Record<string, unknown> | null; trials: number[]
              film?: Job['film']; placement?: Job['placement'] } | null
  audit: AuditEntry[]; job_chain: (ChainStatus & { allowed: number; denied: number }) | null
}

/** One pulse a run asked for. A denied one may carry a value that was not a number, which is why it was denied. */
export interface Pulse {
  t_s: number | string | null; outcome: 'delivered' | 'failed' | 'unconfirmed' | 'denied'; code: string | null
  channels: (number | string)[]; amplitude_ua: number | string | null; width_us: number | string | null; charge_nc: number | null
}
/** A run's pulses in order, and the limits in force. `limits` is null when the run's own policy cannot be told. */
export interface PulseLog { job_id: string; day_before_nc: number | null; limits: Record<string, number | null> | null; total: number; pulses: Pulse[] }

/** A run checked before it is shared: each number as stated, and counted again from the run's own records. */
export interface ShareFigure {
  key: string; unit: string; stated: number | string; counted: number | string | null; ok: boolean
  stated_in: string; counted_from: string; entries: number; sample: Record<string, unknown>[]
}
export interface ShareReview {
  job_id: string; state: string; simulated: boolean; pulses: number; figures: ShareFigure[]
  files: { name: string; bytes: number; sha256: string; ok: boolean }[]
  problems: string[]; missing: string[]; chain: ChainStatus | null
}

export interface Overview {
  counts: Partial<Record<JobState, number>>; running: Job[]; queue: { length: number; wait_s: number }
  rejected_today: Record<string, number>; cultures: Culture[]; devices: Device[]; recent: Job[]
  last_rejected: Job | null; chain: ChainStatus
}

export interface PolicyVersion {
  id: string; scope: string; name: string; version: string; body: Record<string, unknown>; digest: string
  status: 'pending' | 'approved' | 'rejected' | 'superseded'; proposed_by: string; proposer_name?: string; reason: string
  decided_by: string | null; decider_name?: string; decision_note: string | null; created_at: number; decided_at: number | null
}
export interface PolicyDiff {
  policy: PolicyVersion; against: PolicyVersion | null
  changes: { field: string; before: unknown; after: unknown }[]; queued_jobs: number
}
export interface StackRow { item: string; unit: string; layers: (unknown | null)[]; effective: unknown; source: string[] }
export interface Stack { layers: { kind: string; name: string; digest: string }[]; rows: StackRow[]; effective: Record<string, unknown> }

/** What the words of a result mean (`cellenv terms --json`), and how they relate. */
export interface Concept {
  name: string; definition: string; term?: { id: string; name?: string; match?: 'close' | 'related' }
  vocabulary?: string; one_of?: string[]; fields: string[]
}
export interface Relation { from: string; to: string; name: string; near?: { id: string; name: string } }
export interface NamedTerm { name: string; id: string; also?: string[]; broader?: string; species?: string }
export interface Vocabulary {
  prefixes: Record<string, string>; sources: Record<string, { version: string }>
  species: NamedTerm[]; cell_type: NamedTerm[]; known_lines: NamedTerm[]
  concepts: Record<string, Concept>; relations: Relation[]
  fields: Record<string, Record<string, { unit?: string }>>
  // By identifier: the definition of a public term as its ontology words it, and of the terms Cellenv defines.
  said: Record<string, string>; own: Record<string, { definition: string }>
}
