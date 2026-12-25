import { LOCALE, t } from '../i18n'
export function dur(s: number | null | undefined): string {
  if (s === null || s === undefined) return '—'
  s = Math.round(s)
  if (s < 60) return t(`${s}초`, `${s} s`)
  const m = Math.floor(s / 60), r = s % 60
  if (m < 60) return r ? t(`${m}분 ${r}초`, `${m} min ${r} s`) : t(`${m}분`, `${m} min`)
  return t(`${Math.floor(m / 60)}시간 ${m % 60}분`, `${Math.floor(m / 60)} h ${m % 60} min`)
}
export function time(ts: number | null | undefined): string {
  if (!ts) return '—'
  return new Date(ts * 1000).toLocaleString(LOCALE, { month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit', second: '2-digit' })
}
export function ago(ts: number | null | undefined): string {
  if (!ts) return '—'
  const s = Date.now() / 1000 - ts
  if (s < 60) return t('방금', 'just now')
  if (s < 3600) return t(`${Math.floor(s / 60)}분 전`, `${Math.floor(s / 60)} min ago`)
  if (s < 86400) return t(`${Math.floor(s / 3600)}시간 전`, `${Math.floor(s / 3600)} h ago`)
  return t(`${Math.floor(s / 86400)}일 전`, `${Math.floor(s / 86400)} d ago`)
}
export const short = (h: string | null | undefined, n = 8) => (h ? `${h.slice(0, n)}…` : '—')
export function num(v: unknown, d = 2): string {
  if (typeof v === 'number') return v.toLocaleString(LOCALE, { maximumFractionDigits: d })
  if (Array.isArray(v)) return v.length ? v.join(', ') : t('없음', 'none')
  if (v === null || v === undefined) return '—'
  return String(v)
}

export const bytes = (n: number) => (n < 1024 ? `${n} B` : `${num(n / 1024, 1)} KB`)

/** Units of the template parameters and of the policy limits. */
export const PARAM_UNIT: Record<string, string> = { amplitude_ua: 'µA', width_us: 'µs', iti_s: t('초', 's'), window_ms: 'ms', baseline_s: t('초', 's'), duration_s: t('초', 's'),
  stim_window_ms: 'ms', rest_ms: 'ms', trials: t('회', '') }
export const LIMIT_UNIT: Record<string, string> = { max_amplitude_ua: 'µA', max_width_us: 'µs', width_step_us: 'µs', max_pulses_per_channel_per_s: 'Hz',
  max_charge_per_run_nc: 'nC', max_charge_per_culture_day_nc: 'nC' }

export const unit = (u: string) => (u === 'uA' ? 'µA' : u === 'us' ? 'µs' : u === 'nC' ? 'nC' : u === 'ch' ? t('개', 'ch') : u)
