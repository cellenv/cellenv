import type {
  AuditEntry, ChainStatus, Culture, CultureTimeline, Device, Job, Me, Overview, PolicyDiff, PolicyVersion, PulseLog, Results, ShareReview, Stack, Study, StudyAnalysis, TemplateInfo, Validation, Vocabulary,
} from './types'
import { t } from '../i18n'

const BASE = '/api/v1'
const TOKEN_KEY = 'cellenv.apiToken'

export class ApiError extends Error {
  constructor(public status: number, message: string, public detail?: unknown) { super(message) }
}

export const token = {
  get: () => localStorage.getItem(TOKEN_KEY),
  set: (t: string) => localStorage.setItem(TOKEN_KEY, t),
  clear: () => localStorage.removeItem(TOKEN_KEY),
}

/** What to do on 401. The research console asks for a token; an embedding app can send people to its own sign-in. */
export const auth = {
  onUnauthorized: (): string | null => window.prompt(t('API 토큰이 필요한 서버입니다. 관리자에게 받은 토큰을 입력하세요.', 'This server needs an API token. Enter the token your admin gave you.')),
}

function headers(extra?: Record<string, string>): Record<string, string> {
  const h: Record<string, string> = { 'Content-Type': 'application/json', ...extra }
  const t = token.get()
  if (t) h.Authorization = `Bearer ${t}`
  return h
}

// The server asks for a token only when it runs with CELLENV_API_TOKEN or per-user tokens.
export async function request<T>(path: string, init: RequestInit & { extra?: Record<string, string> } = {}, retried = false): Promise<T> {
  const res = await fetch(BASE + path, { ...init, headers: headers(init.extra) })
  if (res.status === 401 && !retried) {
    const entered = auth.onUnauthorized()
    if (entered) { token.set(entered.trim()); return request<T>(path, init, true) }
  }
  if (!res.ok) {
    let body: unknown = null
    try { body = await res.json() } catch { /* not json */ }
    const d = (body as { detail?: unknown } | null)?.detail
    const msg = typeof d === 'string' ? d : (d as { message?: string } | null)?.message ?? res.statusText
    throw new ApiError(res.status, msg, d)
  }
  return res.json() as Promise<T>
}

/** Download with the API token (a plain link cannot send the Authorization header). */
export async function download(url: string, filename: string): Promise<void> {
  const res = await fetch(url, { headers: headers() })
  if (!res.ok) {
    const d = (await res.json().catch(() => null) as { detail?: { message?: string } | string } | null)?.detail
    throw new ApiError(res.status, typeof d === 'string' ? d : d?.message ?? res.statusText)
  }
  const a = document.createElement('a')
  a.href = URL.createObjectURL(await res.blob())
  a.download = filename
  a.click()
  URL.revokeObjectURL(a.href)
}

const post = <T>(path: string, body: unknown, extra?: Record<string, string>) =>
  request<T>(path, { method: 'POST', body: JSON.stringify(body), extra })
const qs = (p: Record<string, string | number | undefined | null>) => {
  const s = new URLSearchParams()
  for (const [k, v] of Object.entries(p)) if (v !== undefined && v !== null && v !== '') s.set(k, String(v))
  const out = s.toString()
  return out ? `?${out}` : ''
}

export interface JobRequest { template: string; params?: Record<string, unknown>; device?: string; culture?: string; project?: string; study?: string; arm?: string
  /** In place of channel numbers: the holes of a film, and where it was laid on the array. */
  film?: { holes: { id: string; param: string; role: string; x_um: number; y_um: number }[] }
  placement?: { x_um: number; y_um: number; rotation_deg: number; moved?: Record<string, { dx_um: number; dy_um: number }>
    sites?: { id: string; channel: number; error_um: number }[] } }
export interface StudyRequest {
  title: string; question: string; hypothesis: string; template: string
  params: Record<string, unknown>; arms: { name: string; params: Record<string, unknown>; planned_n: number }[]
  control?: string | null; notes?: string | null
  film?: { holes: { id: string; param: string; role: string; x_um: number; y_um: number }[] } | null
  approval?: { authority: string; protocol_id: string; approved_on: string; expires_on: string | null; scope_note: string | null } | null
}

let vocabulary: Promise<Vocabulary> | null = null      // it changes only with the server's version

export const api = {
  me: () => request<Me>('/me'),
  ready: () => request<{ ok: boolean; checks: Record<string, boolean> }>('/ready'),
  overview: () => request<Overview>('/overview'),
  terms: () => (vocabulary ??= request<Vocabulary>('/terms').catch((e) => { vocabulary = null; throw e })),
  templates: () => request<TemplateInfo[]>('/templates'),
  environment: () => request<{ film_error_um?: number; max_stop_s?: number }>('/environment'),
  template: (id: string) => request<TemplateInfo>(`/templates/${id}`),
  devices: () => request<Device[]>('/devices'),
  addDevice: (name: string, kind: string) => post<Device & { token: string }>('/devices', { name, kind }),
  setDevice: (id: string, enabled: boolean) => request<Device>(`/devices/${id}`, { method: 'PATCH', body: JSON.stringify({ enabled }) }),
  /** What the lab says a device is; `null` withdraws it. A validation is measured against this. */
  declareDevice: (id: string, declared: Record<string, unknown> | null) =>
    request<Device>(`/devices/${id}/declaration`, { method: 'PUT', body: JSON.stringify({ declared }) }),
  cultures: (device?: string, include_retired = false) => request<Culture[]>(`/cultures${qs({ device, include_retired: include_retired ? 'true' : '' })}`),
  timeline: (culture: string, days = 14) => request<CultureTimeline>(`/cultures/${encodeURIComponent(culture)}/timeline${qs({ days })}`),
  addCulture: (label: string, device: string, notes?: string) => post<Culture>('/cultures', { label, device, notes }),
  describeCulture: (id: string, d: { species: string; cell_line: string; cell_type: string }) =>
    request<Culture>(`/cultures/${id}/description`, { method: 'PUT', body: JSON.stringify(d) }),
  setCulture: (id: string, status: string, note = '') =>
    request<Culture>(`/cultures/${id}`, { method: 'PATCH', body: JSON.stringify({ status, note }) }),
  releaseTemplate: (id: string, template: string, note: string) =>
    request<Culture>(`/cultures/${id}/holds/${encodeURIComponent(template)}:release`, { method: 'POST', body: JSON.stringify({ note }) }),

  users: () => request<{ id: string; name: string; role: Me['role']; created_at: number }[]>('/users'),
  addUser: (name: string, role: string) => post<{ id: string; name: string; role: string; token: string }>('/users', { name, role }),

  validate: (req: JobRequest) => post<Validation>('/jobs:validate', req),
  // Each submit carries a fresh Idempotency-Key, so a retried request never creates a second job.
  submit: (req: JobRequest, key = crypto.randomUUID()) => post<Job>('/jobs', req, { 'Idempotency-Key': key }),
  jobs: (p: { state?: string; culture?: string; device?: string; template?: string; limit?: number } = {}) => request<Job[]>(`/jobs${qs(p)}`),
  job: (id: string) => request<Job>(`/jobs/${id}`),
  cancel: (id: string, reason = '') => post<Job>(`/jobs/${id}:cancel`, { reason }),
  results: (id: string) => request<Results>(`/jobs/${id}/results`),
  pulses: (id: string) => request<PulseLog>(`/jobs/${id}/pulses`),
  share: (id: string) => request<ShareReview>(`/jobs/${id}/share`),
  crateUrl: (id: string, license: string, authors: string[]) => {
    const p = new URLSearchParams(authors.map((a) => ['author', a]))
    if (license) p.set('license', license)
    return `${BASE}/jobs/${id}/crate${p.size ? `?${p}` : ''}`
  },
  fileUrl: (id: string, name: string) => `${BASE}/jobs/${id}/files/${encodeURIComponent(name)}`,
  bundleUrl: (id: string) => `${BASE}/jobs/${id}/bundle`,

  audit: (p: { q?: string; decision?: string; code?: string; stage?: string; period?: string; job?: string; limit?: number; offset?: number }) =>
    request<{ total: number; items: AuditEntry[] }>(`/audit${qs(p)}`),
  verifyAudit: () => request<ChainStatus>('/audit/verify'),
  verifyJobAudit: (id: string) => request<ChainStatus & { allowed: number; denied: number }>(`/audit/jobs/${id}/verify`),

  studies: (status?: string) => request<Study[]>(`/studies${qs({ status })}`),
  study: (id: string) => request<Study>(`/studies/${id}`),
  registerStudy: (body: StudyRequest) => post<Study>('/studies', body),
  closeStudy: (id: string, note: string) => post<Study>(`/studies/${id}:close`, { note }),
  studyLakeUrl: (id: string, format: 'parquet' | 'csv' = 'parquet') => `${BASE}/studies/${id}/lake?format=${format}`,
  studyAnalysis: (id: string) => request<StudyAnalysis>(`/studies/${id}/analysis`),

  policies: (scope?: string) => request<{ items: PolicyVersion[]; active_lab: PolicyVersion | null; projects: string[] }>(`/policies${qs({ scope })}`),
  stack: (p: { device?: string; project?: string; template?: string; culture?: string }) => request<Stack>(`/policies/stack${qs(p)}`),
  policy: (id: string) => request<PolicyDiff>(`/policies/${id}`),
  propose: (scope: string, body: Record<string, unknown>, reason: string, name?: string) => post<PolicyVersion>('/policies', { scope, body, reason, name }),
  approve: (id: string, note = '') => post<PolicyVersion>(`/policies/${id}:approve`, { note }),
  reject: (id: string, note = '') => post<PolicyVersion>(`/policies/${id}:reject`, { note }),
}

/** Live job events (server-sent events). fetch-based so the Authorization header can be sent. */
export function streamEvents(id: string, after: number, onEvent: (ev: { seq: number; ts: number; kind: string; data: Record<string, unknown> }) => void,
                             signal: AbortSignal): Promise<void> {
  return fetch(`${BASE}/jobs/${id}/events?after=${after}`, { headers: headers(), signal }).then(async (res) => {
    if (!res.body) return
    const reader = res.body.pipeThrough(new TextDecoderStream()).getReader()
    let buf = ''
    for (;;) {
      const { value, done } = await reader.read()
      if (done) return
      buf += value
      let i
      while ((i = buf.indexOf('\n\n')) >= 0) {
        const block = buf.slice(0, i); buf = buf.slice(i + 2)
        const data = block.split('\n').find((l) => l.startsWith('data: '))
        const kind = block.split('\n').find((l) => l.startsWith('event: '))?.slice(7)
        if (kind === 'end') return
        if (data && kind) onEvent(JSON.parse(data.slice(6)))
      }
    }
  }).catch((e) => { if ((e as Error).name !== 'AbortError') throw e })
}
