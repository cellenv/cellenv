// The width x amplitude plane of a pulse, and which part of it the limits in force leave open.
// It is a drawing aid. The server's jobs:validate decides, and the page shows its answer beside the drawing.
import type { Stack, TimelineRun, Validation } from '../api/types'

export interface Space {
  layers: { kind: string; amplitude: number; width: number }[]
  amplitude: number; amplitudeSource: string[]; width: number; step: number
  /** nC per µA·µs for the run as written (channels, trials and all), from the server's own estimate. Null when unknown. */
  perArea: number | null
  runLeft: number | null; dayLeft: number | null
  /** The drawing is sized to the limits people work against. A device that allows far more is named, not drawn. */
  xMax: number; yMax: number
}
export interface Point { width: number; amplitude: number }
export type Bound = 'amplitude' | 'width' | 'run' | 'day'

const value = (s: Stack, item: string) => s.rows.find((r) => r.item === item)

export function space(stack: Stack, seen: { v: Validation; at: Point } | null, now: Point): Space | null {
  const a = value(stack, 'max_amplitude_ua'), w = value(stack, 'max_width_us')
  if (typeof a?.effective !== 'number' || typeof w?.effective !== 'number') return null
  const layers = stack.layers.map((l, i) => ({ kind: l.kind, amplitude: Number(a.layers[i]), width: Number(w.layers[i]) }))
  const est = seen?.v.estimate, area = seen ? seen.at.amplitude * seen.at.width : 0
  const budget = seen?.v.budget
  const run = value(stack, 'max_charge_per_run_nc')?.effective
  const near = layers.filter((l) => l.kind !== 'device')
  const reach = near.length ? near : layers
  return {
    layers, amplitude: a.effective, amplitudeSource: a.source, width: w.effective,
    step: Number(value(stack, 'width_step_us')?.effective ?? 20),
    perArea: est && area > 0 && est.charge_nc > 0 ? est.charge_nc / area : null,
    runLeft: typeof run === 'number' ? run : null,
    dayLeft: budget && budget.cap_nc !== null ? Math.max(0, budget.cap_nc - budget.used_nc) : null,
    xMax: Math.max(1.2 * Math.max(...reach.map((l) => l.width)), now.width), yMax: Math.max(1.25 * Math.max(...reach.map((l) => l.amplitude)), now.amplitude),
  }
}

/** The largest amplitude allowed at this width, and what stops it there. */
export function ceiling(s: Space, width: number): { amplitude: number; by: Bound } {
  let out: { amplitude: number; by: Bound } = { amplitude: s.amplitude, by: 'amplitude' }
  if (s.perArea) for (const [by, left] of [['run', s.runLeft], ['day', s.dayLeft]] as const) {
    if (left === null) continue
    const a = left / (s.perArea * width)
    if (a < out.amplitude) out = { amplitude: a, by }
  }
  return out
}

export function blockedBy(s: Space, p: Point): Bound | null {
  if (p.width > s.width) return 'width'
  const c = ceiling(s, p.width)
  return p.amplitude > c.amplitude + 1e-9 ? c.by : null
}

/** The allowed point closest to p, measured in fractions of the drawing. Null when nothing is allowed. */
export function nearest(s: Space, p: Point): Point | null {
  let best: Point | null = null, dist = Infinity
  for (let w = s.step; w <= s.width; w += s.step) {
    const top = Math.floor(ceiling(s, w).amplitude * 100 + 1e-6) / 100   // rounded down, so it stays inside
    const a = Math.min(p.amplitude, top)
    if (a <= 0) continue
    const d = ((w - p.width) / s.xMax) ** 2 + ((a - p.amplitude) / s.yMax) ** 2
    if (d < dist) { best = { width: w, amplitude: a }; dist = d }
  }
  return best
}

/** Earlier runs of a template that say where they were, one entry per place. */
export function places(runs: TimelineRun[]): { at: Point; runs: TimelineRun[] }[] {
  const by = new Map<string, { at: Point; runs: TimelineRun[] }>()
  for (const r of runs) {
    if (r.amplitude_ua === null || r.width_us === null) continue
    const k = `${r.width_us}/${r.amplitude_ua}`
    const e = by.get(k) ?? { at: { width: r.width_us, amplitude: r.amplitude_ua }, runs: [] }
    e.runs.push(r)
    by.set(k, e)
  }
  return [...by.values()]
}
