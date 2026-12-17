export function dur(s: number | null | undefined): string {
  if (s === null || s === undefined) return '—'
  s = Math.round(s)
  if (s < 60) return `${s}초`
  const m = Math.floor(s / 60), r = s % 60
  if (m < 60) return r ? `${m}분 ${r}초` : `${m}분`
  return `${Math.floor(m / 60)}시간 ${m % 60}분`
}
export function time(ts: number | null | undefined): string {
  if (!ts) return '—'
  return new Date(ts * 1000).toLocaleString('ko-KR', { month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit', second: '2-digit' })
}
export function ago(ts: number | null | undefined): string {
  if (!ts) return '—'
  const s = Date.now() / 1000 - ts
  if (s < 60) return '방금'
  if (s < 3600) return `${Math.floor(s / 60)}분 전`
  if (s < 86400) return `${Math.floor(s / 3600)}시간 전`
  return `${Math.floor(s / 86400)}일 전`
}
export const short = (h: string | null | undefined, n = 8) => (h ? `${h.slice(0, n)}…` : '—')
export function num(v: unknown, d = 2): string {
  if (typeof v === 'number') return Number.isInteger(v) ? String(v) : v.toFixed(d)
  if (Array.isArray(v)) return v.length ? v.join(', ') : '없음'
  if (v === null || v === undefined) return '—'
  return String(v)
}

export const unit = (u: string) => (u === 'uA' ? 'µA' : u === 'us' ? 'µs' : u === 'nC' ? 'nC' : u === 'ch' ? '개' : u)
