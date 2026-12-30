/** The windows of a run, as the server sent them, turned into what three pictures need.
 *
 * A run reports every recording as it happens: the spikes each electrode saw, how long the device took to
 * answer beyond the recording itself, and whether a pulse was delivered since the window before. Three
 * pictures are drawn from that -- the electrodes, the totals and the round trip -- and they have to share
 * one clock, or a reader comparing them is comparing three guesses at one.
 */

export interface Window {
  n: number
  start_s: number
  end_s: number
  counts: number[]
  spikes: number
  round_trip_ms: number
  stimulated: boolean
}

/** The window events of a run, oldest first and without the duplicates a replayed stream can bring. */
export function windowsOf(events: { kind: string; data: Record<string, unknown> }[]): Window[] {
  const by = new Map<number, Window>()
  for (const e of events) {
    if (e.kind !== 'window') continue
    const d = e.data
    const counts = Array.isArray(d.counts) ? d.counts.map((c) => Number(c) || 0) : []
    const n = Number(d.n)
    if (!Number.isFinite(n)) continue
    by.set(n, {
      n,
      start_s: Number(d.start_s) || 0,
      end_s: Number(d.end_s) || 0,
      counts,
      spikes: Number(d.spikes ?? counts.reduce((a, b) => a + b, 0)) || 0,
      round_trip_ms: Number(d.round_trip_ms) || 0,
      stimulated: d.stimulated === true,
    })
  }
  return [...by.values()].sort((a, b) => a.n - b.n)
}

/** The clock the three pictures share: from the first window's start to the last one's end. */
export function clockOf(windows: Window[]): { from: number; to: number; span: number } {
  if (windows.length === 0) return { from: 0, to: 0, span: 0 }
  const from = windows[0].start_s
  const to = Math.max(...windows.map((w) => w.end_s))
  return { from, to, span: Math.max(to - from, 1e-9) }
}

/** Where a window sits on that clock, as fractions of its width: left edge and width, never past the end. */
export function spanOf(w: Window, clock: { from: number; span: number }): { left: number; width: number } {
  const left = (w.start_s - clock.from) / clock.span
  const width = Math.max((w.end_s - w.start_s) / clock.span, 0.004)   // a one-millisecond window is still visible
  return { left: Math.min(Math.max(left, 0), 1), width: Math.min(width, 1 - Math.min(Math.max(left, 0), 1)) }
}

/** The electrodes worth drawing a row for: those that saw a spike, plus the stimulated ones. */
export function rowsOf(windows: Window[], stim: number[] = [], most = 24): number[] {
  const seen = new Map<number, number>()
  for (const w of windows) w.counts.forEach((c, ch) => { if (c > 0) seen.set(ch, (seen.get(ch) ?? 0) + c) })
  for (const ch of stim) if (!seen.has(ch)) seen.set(ch, 0)
  // The busiest first, so a long array shows what happened rather than its first rows; the stimulated
  // electrodes are always kept, because a stimulated electrode that saw nothing is worth seeing.
  const ranked = [...seen.entries()].sort((a, b) => (stim.includes(b[0]) ? 1 : 0) - (stim.includes(a[0]) ? 1 : 0)
    || b[1] - a[1] || a[0] - b[0])
  return ranked.slice(0, most).map(([ch]) => ch).sort((a, b) => a - b)
}

/** The most spikes any one electrode saw in any one window, which is what the shading is measured against. */
export function hottest(windows: Window[], rows: number[]): number {
  let most = 0
  for (const w of windows) for (const ch of rows) most = Math.max(most, w.counts[ch] ?? 0)
  return most
}
