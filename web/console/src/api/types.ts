// Mirrors services/server/src/mosa_server/schemas. Keep in sync (or generate from /openapi.json later).
export type JobState = 'QUEUED' | 'RUNNING' | 'COMPLETED' | 'REJECTED' | 'FAILED'

export interface Health { status: 'ok'; version: string; backend: string }
export interface TemplateInfo { id: string; version: string }
export interface TemplateSchema extends TemplateInfo { params: Record<string, unknown>; envelope: Record<string, unknown> }
export interface JobCreate { template: string; params: Record<string, unknown> }
export interface Job {
  id: string; template: string; params: Record<string, unknown>; state: JobState
  error: string | null; output_dir: string | null; summary: Record<string, unknown> | null
}
export interface AuditCheck { job_id: string; entries: number; intact: boolean; first_bad_seq: number | null }
export interface PolicyInfo { source: string; policy: Record<string, unknown> | null }
export interface Devices { backend: string; available: string[] }
