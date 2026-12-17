import type { AuditCheck, Devices, Health, Job, JobCreate, PolicyInfo, TemplateInfo, TemplateSchema } from './types'

const BASE = '/api/v1'

const TOKEN_KEY = 'mosa.apiToken'

// The server asks for a token only when it is exposed beyond localhost (MOSA_API_TOKEN).
async function request<T>(path: string, init?: RequestInit, retried = false): Promise<T> {
  const token = localStorage.getItem(TOKEN_KEY)
  const headers: Record<string, string> = { 'Content-Type': 'application/json' }
  if (token) headers.Authorization = `Bearer ${token}`
  const res = await fetch(BASE + path, { ...init, headers })
  if (res.status === 401 && !retried) {
    const entered = window.prompt('이 서버는 API 토큰이 필요합니다. 토큰을 입력하세요.')
    if (entered) { localStorage.setItem(TOKEN_KEY, entered); return request<T>(path, init, true) }
  }
  if (!res.ok) throw new Error(`${res.status} ${await res.text()}`)
  return res.json() as Promise<T>
}

export const api = {
  health: () => request<Health>('/health'),
  ready: () => request<{ ready: boolean; checks: Record<string, boolean>; schema_version: number }>('/ready'),
  templates: () => request<TemplateInfo[]>('/templates'),
  template: (id: string) => request<TemplateSchema>(`/templates/${id}`),
  jobs: () => request<Job[]>('/jobs'),
  job: (id: string) => request<Job>(`/jobs/${id}`),
  submit: (body: JobCreate) => request<Job>('/jobs', { method: 'POST', body: JSON.stringify(body) }),
  manifest: (id: string) => request<Record<string, unknown>>(`/jobs/${id}/manifest`),
  verifyAudit: (id: string) => request<AuditCheck>(`/audit/${id}/verify`),
  policy: () => request<PolicyInfo>('/policy'),
  devices: () => request<Devices>('/devices'),
}
