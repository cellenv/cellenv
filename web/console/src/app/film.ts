/** A film: where the holes sit, and which electrode each one lands on.
 *
 *  The same calculation lives in `cellenv.film` on the server, and the two have to agree: the console works
 *  the sites out to draw them and sends what it drew, the server works them out again from the device's own
 *  coordinates, and a disagreement is a refused submission rather than a run on other electrodes. The cases
 *  in `tests/fixtures/film-cases.json` are read by both languages for exactly that reason.
 */
import type { Site } from './array'

export interface Hole { id: string; param: string; role: 'stim' | 'observe'; x_um: number; y_um: number }
export interface Film { holes: Hole[] }
export interface Placement { x_um: number; y_um: number; rotation_deg: number; moved?: Record<string, { dx_um: number; dy_um: number }> }
export interface Placed { id: string; channel: number; error_um: number }

/** Two electrodes this close to equally distant are a tie, and the lower channel wins. The tolerance is
 *  what keeps a turn of 37 degrees from being rounded one way here and the other way on the server. */
export const TIE_UM = 0.001

/** Where a hole ends up: its own step first, then the film's turn, then the film's position. The angle is
 *  measured in the array's own coordinates, from x towards y; a picture that draws y downwards shows that
 *  turning the other way round and should say so in words rather than negate it here. */
export function at(hole: Hole, p: Placement): [number, number] {
  const step = p.moved?.[hole.id]
  const x = hole.x_um + (step?.dx_um ?? 0), y = hole.y_um + (step?.dy_um ?? 0)
  const a = (p.rotation_deg * Math.PI) / 180
  const cos = Math.cos(a), sin = Math.sin(a)
  return [x * cos - y * sin + p.x_um, x * sin + y * cos + p.y_um]
}

/** The electrode each hole sits on, or the ids of the holes that cannot be placed. */
export function place(film: Film, p: Placement, electrodes: Site[]): { sites: Placed[] } | { refused: string[]; why: 'clash' | 'no-geometry' } {
  if (electrodes.length === 0) return { refused: film.holes.map((h) => h.id), why: 'no-geometry' }
  const sites: Placed[] = []
  const taken = new Map<number, string>()
  const clash = new Set<string>()
  for (const hole of film.holes) {
    const [hx, hy] = at(hole, p)
    let best: Site | null = null, bestD = Infinity
    for (const e of electrodes) {
      const d = Math.hypot(e.x_um - hx, e.y_um - hy)
      if (d < bestD - TIE_UM || (Math.abs(d - bestD) <= TIE_UM && best !== null && e.channel < best.channel)) {
        best = e; bestD = d
      } else if (d < bestD) bestD = d
    }
    if (best === null) continue
    const had = taken.get(best.channel)
    if (had !== undefined) { clash.add(had); clash.add(hole.id) }
    taken.set(best.channel, hole.id)
    sites.push({ id: hole.id, channel: best.channel, error_um: Math.round(bestD * 1000) / 1000 })
  }
  if (clash.size > 0) return { refused: film.holes.filter((h) => clash.has(h.id)).map((h) => h.id), why: 'clash' }
  return { sites }
}

/** The channels each parameter gets, in the film's own order, which is the order the run delivers them in. */
export function channels(film: Film, sites: Placed[]): Record<string, number[]> {
  const by = new Map(sites.map((s) => [s.id, s.channel]))
  const out: Record<string, number[]> = {}
  for (const hole of film.holes) {
    const got = by.get(hole.id)
    if (got === undefined) continue
    out[hole.param] = [...(out[hole.param] ?? []), got]
  }
  return out
}

/** The electrode each hole is nearest, several holes to one where that is the truth of it.
 *
 * `place` answers with one electrode per hole and so answers with nothing at all when two holes want the
 * same one -- which is exactly when somebody needs to see how far off the holes are and reach for the
 * button that moves the film onto the sites. This measures regardless, for the picture; whether the film
 * can be submitted is still `place`'s answer, and the server's.
 */
export function nearest(film: Film, spot: Placement, sites: Site[]): Placed[] {
  return film.holes.map((hole) => {
    const [hx, hy] = at(hole, spot)
    let best = sites[0], far = Infinity
    for (const e of sites) {
      const d = (e.x_um - hx) ** 2 + (e.y_um - hy) ** 2
      if (d < far) { far = d; best = e }
    }
    return { id: hole.id, channel: best.channel, error_um: Math.round(Math.sqrt(far) * 1000) / 1000 }
  })
}

/** A placement with one hole moved by a step given in the array's own directions.
 *
 * A hole's own step is taken before the film is turned, so a film at 37 degrees would carry a step given
 * on the screen off at 37 degrees of its own: pressing right would move the hole up and to the right. The
 * step is turned back by the film's angle first, so "right" on the screen is right on the array whatever
 * angle the film sits at.
 */
export function step(spot: Placement, hole: string, dx_um: number, dy_um: number): Placement {
  const a = (-spot.rotation_deg * Math.PI) / 180
  const cos = Math.cos(a), sin = Math.sin(a)
  const was = spot.moved?.[hole] ?? { dx_um: 0, dy_um: 0 }
  const round = (v: number) => Math.round(v * 1000) / 1000
  return { ...spot, moved: { ...spot.moved,
    [hole]: { dx_um: round(was.dx_um + dx_um * cos - dy_um * sin),
              dy_um: round(was.dy_um + dx_um * sin + dy_um * cos) } } }
}

/** Where a film should start: over an electrode near the middle of the array, not at a corner.
 *
 * A film laid at the array's origin starts on channel 0, which many policies block, and on an array whose
 * corner has no electrode -- a 60-channel MEA, a linear probe -- it starts a whole pitch out with holes
 * already clashing. Starting over the electrode nearest the middle means the first thing anybody sees is a
 * film that fits, which is also the film they will move from.
 */
export function middle(sites: Site[]): Placement {
  if (sites.length === 0) return { x_um: 0, y_um: 0, rotation_deg: 0 }
  const mx = sites.reduce((a, s) => a + s.x_um, 0) / sites.length
  const my = sites.reduce((a, s) => a + s.y_um, 0) / sites.length
  let best = sites[0], near = Infinity
  for (const s of sites) {
    const d = (s.x_um - mx) ** 2 + (s.y_um - my) ** 2
    if (d < near) { near = d; best = s }
  }
  return { x_um: best.x_um, y_um: best.y_um, rotation_deg: 0 }
}

/** The `n` electrodes a new film should sit on, as offsets from the one `middle` lays it over.
 *
 *  Laying holes out on a square grid of the array's own pitch assumes the array is a grid. A linear probe
 *  is a column: two holes a pitch apart across it land on the same electrode, so the first film anybody
 *  sees cannot be submitted. Taking the electrodes themselves -- the nearest ones to the middle, outwards
 *  -- gives a film that fits whatever shape the array is, and that is still the operator's to move.
 */
export function spread(sites: Site[], n: number): [number, number][] {
  if (sites.length === 0) return []
  const origin = middle(sites)
  const by = [...sites].sort((a, b) =>
    ((a.x_um - origin.x_um) ** 2 + (a.y_um - origin.y_um) ** 2) - ((b.x_um - origin.x_um) ** 2 + (b.y_um - origin.y_um) ** 2)
    || a.channel - b.channel)
  return by.slice(0, n).map((s) => [s.x_um - origin.x_um, s.y_um - origin.y_um])
}
