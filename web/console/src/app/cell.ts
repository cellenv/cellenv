// A run drawn as a cell: the membrane is the policy, one stretch of it for each limit, each dot is some of the requested
// pulses, the branches are what is known about the culture. A culture is drawn as rings, one for each run it has had.
// Only geometry and counting here, so tests/ui/terms.test.mjs can read it as it is.
import type { Pulse, PulseLog, TimelineRun } from '../api/types'

export interface XY { x: number; y: number }
const RAD = Math.PI / 180
export const VIEW = { w: 944, h: 520 }
export const CELL = { x: 480, y: 262, rx: 205, ry: 160 }

/** Where each limit sits on the membrane: the middle of its stretch, in degrees clockwise from the right. The left is
 *  the gate and the right is where the branches leave. */
export const LIMITS = [
  { key: 'max_amplitude_ua', code: 'AMPLITUDE', at: -147 }, { key: 'max_width_us', code: 'WIDTH', at: -101 },
  { key: 'max_channels_per_stim', code: 'CHANNELS', at: -55 }, { key: 'max_charge_per_culture_day_nc', code: 'CULTURE_BUDGET', at: 55 },
  { key: 'max_charge_per_run_nc', code: 'RUN_BUDGET', at: 101 }, { key: 'max_pulses_per_channel_per_s', code: 'RATE', at: 147 },
] as const
const HALF = 21, GATE = 6

/** A point on the membrane, `out` px outside it. Slightly uneven, as cells are. `a` is in degrees. */
export function edge(a: number, out = 0): XY {
  const r = a * RAD, wobble = 1 + 0.018 * Math.sin(3 * r + 0.6) + 0.012 * Math.cos(5 * r)
  return { x: CELL.x + (CELL.rx * wobble + out) * Math.cos(r), y: CELL.y + (CELL.ry * wobble + out) * Math.sin(r) }
}
export function inside(p: XY): boolean {
  const e = edge(Math.atan2((p.y - CELL.y) / CELL.ry, (p.x - CELL.x) / CELL.rx) / RAD)
  return Math.hypot(p.x - CELL.x, p.y - CELL.y) <= Math.hypot(e.x - CELL.x, e.y - CELL.y)
}

export interface Lipid { out: XY; in: XY; tailOut: XY; tailIn: XY; limit: number; share: number }
/** The two rows of lipids, every `gap` px, with the gate left out. `limit` is the stretch one belongs to (-1: none) and
 *  `share` how far along it, from the gate's side: a limit half used colours the lipids up to 0.5. */
export function lipids(gap = 9.5): Lipid[] {
  const all: Lipid[] = []
  for (let a = -180 + GATE; a < 180 - GATE;) {
    const limit = LIMITS.findIndex((l) => Math.abs(a - l.at) <= HALF)
    const along = limit < 0 ? 0 : (a - LIMITS[limit].at + HALF) / (2 * HALF)
    all.push({ out: edge(a, 6.5), in: edge(a, -6.5), tailOut: edge(a, 1), tailIn: edge(a, -1), limit, share: a < 0 ? along : 1 - along })
    const p = edge(a), q = edge(a + 0.5)
    a += (gap * 0.5) / Math.hypot(p.x - q.x, p.y - q.y)
  }
  return all
}

export const line = (ps: XY[]) => ps.map((p, i) => `${i ? 'L' : 'M'}${p.x.toFixed(1)} ${p.y.toFixed(1)}`).join('')
/** The part of a turn inside the membrane that the health score fills, clockwise from the top. */
export const arc = (share: number, out: number): string => line(Array.from({ length: 121 }, (_, i) => edge(-90 + (i / 120) * share * 360, out)))

/** When each pulse was asked for. One whose clock reading was refused stands at the time of the one before it. */
export function times(ps: Pulse[]): number[] {
  let last = ps.find((p) => typeof p.t_s === 'number')?.t_s as number ?? 0
  return ps.map((p) => (last = typeof p.t_s === 'number' ? Math.max(last, p.t_s) : last))
}
/** How many of the sorted times are at or before `t`. */
export function upTo(ts: number[], t: number): number {
  let lo = 0, hi = ts.length
  while (lo < hi) { const m = (lo + hi) >> 1; if (ts[m] <= t) lo = m + 1; else hi = m }
  return lo
}

/** How close the admitted pulses had come to each limit after the first k pulses, in the order of LIMITS. Null where
 *  the records do not say: the day's charge when an earlier run that day has no result. */
export function usage(log: PulseLog): (k: number) => (number | null)[] {
  const last = new Map<number, number>()
  let ua = 0, us = 0, ch = 0, rate = 0, q = 0
  const after = [[0, 0, 0, 0, 0]]
  for (const p of log.pulses) {
    if (p.outcome !== 'denied') {
      ua = Math.max(ua, p.amplitude_ua as number); us = Math.max(us, p.width_us as number); ch = Math.max(ch, p.channels.length); q += p.charge_nc ?? 0
      for (const c of p.channels as number[]) {
        const before = last.get(c), t = p.t_s as number
        if (before !== undefined && t > before) rate = Math.max(rate, 1 / (t - before))
        last.set(c, t)
      }
    }
    after.push([ua, us, ch, rate, q])
  }
  return (k) => { const [a, w, c, r, n] = after[k]; return [a, w, c, log.day_before_nc === null ? null : log.day_before_nc + n, n, r] }
}
/** The part of a limit that is used. A limit of 0, which is what health too low for any pulse gives, is all used. */
export const shareOf = (used: number | null, limit: number | null | undefined): number | null =>
  used === null || limit === null || limit === undefined ? null : limit === 0 ? 1 : Math.min(1, used / limit)

export interface Dot { kind: Pulse['outcome']; at: XY; turn: XY; tilt: number; i: number }
const MOST = 160, ROW_OF = 13, ROWS = 3
const spot = (p: Pulse) => LIMITS.findIndex((l) => l.code === p.code)           // -1: a reason with no stretch of its own
/** The smallest of 1, 2, 5, 10, ... pulses to a dot that `fits`. */
export function perDot(fits: (per: number) => boolean): number {
  for (let ten = 1; ; ten *= 10) for (const k of [1, 2, 5]) if (fits(k * ten)) return k * ten
}

/** Admitted pulses gather inside in the order they came, the first in the middle. A denied one stops outside, at the
 *  limit that stopped it. A dot stands for up to `per` pulses of one kind and `i` is the first of them, so a kind that
 *  happened at all has a dot. `rows` is how many rows of denied dots each limit has in front of it. */
export function dots(ps: Pulse[]): { dots: Dot[]; per: number; rows: number[] } {
  const groups = new Map<string, number[]>()
  ps.forEach((p, i) => { const k = p.outcome === 'denied' ? `denied ${spot(p)}` : p.outcome; const g = groups.get(k); if (g) g.push(i); else groups.set(k, [i]) })
  const per = perDot((n) => {
    const need = [...groups].map(([k, g]) => [k, Math.ceil(g.length / n)] as const)
    return need.reduce((a, [, m]) => a + m, 0) <= MOST + 3 && need.every(([k, m]) => !k.startsWith('denied') || m <= ROW_OF * ROWS)
  })
  const firsts = (g: number[]) => g.filter((_, k) => k % per === 0)
  const out: Dot[] = [], rows = LIMITS.map(() => 0)
  const came = [...groups].filter(([k]) => !k.startsWith('denied')).flatMap(([, g]) => firsts(g)).sort((a, b) => a - b)
  came.forEach((i, n) => {
    const r = 5.5 * Math.sqrt(n + 0.5), a = n * 2.39996
    out.push({ kind: ps[i].outcome, at: { x: 372 + r * Math.cos(a), y: CELL.y + r * Math.sin(a) }, turn: edge(180), tilt: 0, i })
  })
  for (const [k, g] of groups) if (k.startsWith('denied')) {
    const s = Number(k.slice(7)), mid = s < 0 ? 180 : LIMITS[s].at
    firsts(g).forEach((i, n) => {
      const row = Math.floor(n / ROW_OF), a = mid + (n % ROW_OF % 2 ? 1 : -1) * Math.ceil((n % ROW_OF) / 2) * 3
      if (s >= 0) rows[s] = row + 1
      out.push({ kind: 'denied', at: edge(a, 18 + row * 10), turn: edge(a, 10), tilt: a + 90, i })
    })
  }
  return { dots: out, per, rows }
}

/** Pulses counted into `n` equal steps of time, for the strip above the time slider. */
export function strip(ps: Pulse[], ts: number[], n = 118): { ok: number[]; denied: number[]; top: number } {
  const ok = Array<number>(n).fill(0), denied = Array<number>(n).fill(0), t0 = ts[0], span = ts[ts.length - 1] - t0 || 1
  ps.forEach((p, i) => { (p.outcome === 'denied' ? denied : ok)[Math.min(n - 1, Math.floor(((ts[i] - t0) / span) * n))]++ })
  return { ok, denied, top: Math.max(1, ...ok, ...denied) }
}

/** Where each word is written, and the point its relations are drawn from. */
export const LABEL: Record<string, XY & { w: number }> = {
  run: { x: 0, y: 0, w: 132 }, policy: { x: 226, y: 0, w: 150 }, template: { x: 0, y: 237, w: 150 },
  health: { x: 436, y: 124, w: 96 }, culture: { x: 490, y: 237, w: 104 }, device: { x: 526, y: 328, w: 96 },
  species: { x: 768, y: 142, w: 176 }, cell_line: { x: 768, y: 237, w: 176 }, cell_type: { x: 768, y: 332, w: 176 },
}
export const ROW = 50
export const anchor = (id: string): XY | null => {
  if (id === 'request') return { x: 212, y: CELL.y }
  const l = LABEL[id]
  return l ? { x: l.x + l.w / 2, y: l.y + ROW / 2 } : null
}
/** A relation as a line between the edges of its two names, and where its own label goes. */
export function link(from: string, to: string): { a: XY; b: XY; at: XY } | null {
  const p = anchor(from), q = anchor(to)
  if (!p || !q) return null
  const cut = (id: string, c: XY, o: XY): XY => {
    const l = LABEL[id]
    if (!l) return c
    const dx = o.x - c.x, dy = o.y - c.y, k = Math.min(l.w / 2 / Math.abs(dx || 1e-9), ROW / 2 / Math.abs(dy || 1e-9), 1)
    return { x: c.x + dx * k, y: c.y + dy * k }
  }
  const a = cut(from, p, q), b = cut(to, q, p), k = to === 'request' ? 0.65 : to === 'device' ? 0.78 : 0.5
  return { a, b, at: { x: a.x + (b.x - a.x) * k, y: a.y + (b.y - a.y) * k } }
}
/** A branch from the cell body out through the membrane to one of the three descriptions. */
export const branch = (id: string): string => {
  const l = LABEL[id], y = l.y + ROW / 2, up = y - CELL.y
  return `M592 ${CELL.y + up * 0.12}C645 ${CELL.y + up * 0.2} 655 ${y - up * 0.1} ${l.x - 12} ${y}`
}
export const CHIP = { x: 449, y: 328, gap: 7.5 }

/** A culture's runs from the inside out, the oldest first. Only the last MOST_RINGS are drawn. */
export const MOST_RINGS = 14
export const DISH = { size: 440, core: 44, rim: 206 }
export interface Ring { run: TimelineRun; r: number; w: number; pitch: number }
export function rings(runs: TimelineRun[]): Ring[] {
  const last = [...runs].sort((a, b) => a.started_at - b.started_at).slice(-MOST_RINGS)
  const pitch = Math.min(22, (DISH.rim - DISH.core - 8) / Math.max(1, last.length)), top = Math.max(1e-9, ...last.map((r) => r.charge_nc ?? 0))
  return last.map((run, i) => ({ run, r: DISH.core + 8 + pitch * (i + 0.5), w: 1.5 + (pitch - 4.5) * ((run.charge_nc ?? 0) / top), pitch }))
}
export const onRing = (r: number, a: number): XY => {
  const t = a * RAD, wobble = 1 + 0.014 * Math.sin(3 * t + 0.6) + 0.008 * Math.cos(5 * t)
  return { x: DISH.size / 2 + r * wobble * Math.cos(t), y: DISH.size / 2 + r * 0.97 * wobble * Math.sin(t) }
}
export const ringPath = (r: number) => line(Array.from({ length: 121 }, (_, i) => onRing(r, i * 3))) + 'Z'
/** How well the culture was, in the steps the rings are coloured by. Null: the run does not say. */
export const wellness = (h: number | null): 'well' | 'fair' | 'low' | 'unknown' => (h === null ? 'unknown' : h >= 0.9 ? 'well' : h >= 0.8 ? 'fair' : 'low')
