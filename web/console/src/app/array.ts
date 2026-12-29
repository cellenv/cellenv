/** Where the sites of an array sit, and how a screen places them.
 *
 *  Every picture of an array in this console -- the channel map on the workbench, the chip on the culture
 *  picture, the per-channel heatmap on a result -- used to draw eight sites to a row. On a 60-channel MEA
 *  that puts a corner where there is no electrode; on a hexagonal array it puts the centre site in a corner;
 *  on a linear probe it folds one line into eight. The geometry is the device's own, so these helpers take
 *  it and nothing else, and a device whose geometry nobody has read is drawn as a list of channel numbers
 *  rather than as a grid that would be a guess.
 */
export interface Site { channel: number; x_um: number; y_um: number }
export interface ArrayGeom { name?: string | null; pitch_um?: number | null; electrodes?: Site[] | null }

export interface Placed {
  /** Each site in the box, as a fraction of the box's width and height, with the box's own aspect. */
  sites: { channel: number; x: number; y: number }[]
  /** The box's width over its height, so a caller can keep the array's shape. */
  aspect: number
  /** How wide one site may be drawn, as a fraction of the box's width: half the pitch, in the box's scale. */
  dot: number
  /** The array's own measurements, for the scale bar. */
  pitch_um: number | null
  width_um: number
  height_um: number
  /** How many micrometres the box itself is wide, margins included: what a scale bar is a fraction of. */
  box_um: number
  /** Laid on its side, because the array is far taller than it is wide and a row reads better than a column. */
  turned: boolean
  /** Numbers are drawn only on demand: a dense array has no room for 256 of them. */
  dense: boolean
}

const PAD = 0.5                       // half a pitch of margin, so edge sites are not cut by the box

/** How wide one site may be drawn, as a fraction of the box: half a pitch, or a guess from how many there are. */
const dotOf = (pitch: number | null, w: number, n: number) =>
  (pitch ? Math.min(0.5, (pitch * 0.5) / w) : 0.5 / Math.max(2, Math.sqrt(n)))

/** The geometry of an array as a screen can place it, or null when there is none to place. */
export function placed(array: ArrayGeom | null | undefined, { turn = false } = {}): Placed | null {
  const sites = array?.electrodes
  if (!sites || sites.length === 0) return null
  const xs = sites.map((s) => s.x_um), ys = sites.map((s) => s.y_um)
  const x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys)
  const pitch = array?.pitch_um ?? pitchOf(sites)
  const pad = (pitch ?? (Math.max(x1 - x0, y1 - y0) / 8 || 1)) * PAD
  const spanX = (x1 - x0) + pad * 2, spanY = (y1 - y0) + pad * 2
  const turned = turn && spanY > spanX * 3
  const w = turned ? spanY : spanX, h = turned ? spanX : spanY
  const at = (s: Site) => {
    const u = (s.x_um - x0 + pad) / spanX, v = (s.y_um - y0 + pad) / spanY
    return turned ? { x: 1 - v, y: u } : { x: u, y: v }
  }
  return {
    sites: sites.map((s) => ({ channel: s.channel, ...at(s) })),
    aspect: w / h,
    dot: dotOf(pitch, w, sites.length),
    pitch_um: pitch, width_um: x1 - x0, height_um: y1 - y0,
    box_um: w,
    turned,
    // Numbers are dropped when a site would be drawn too small to hold one: a 16x16 array, or a probe laid
    // across the box, puts more than twenty sites in a row and a two-digit number in each is a smear.
    dense: dotOf(pitch, w, sites.length) < 0.045,
  }
}

/** The smallest distance between two sites, which is what a pitch is on any shape of array. */
export function pitchOf(sites: Site[]): number | null {
  if (sites.length < 2) return null
  let best = Infinity
  for (let i = 0; i < sites.length; i++) {
    for (let j = i + 1; j < sites.length; j++) {
      const d = Math.hypot(sites[i].x_um - sites[j].x_um, sites[i].y_um - sites[j].y_um)
      if (d > 0 && d < best) best = d
    }
  }
  return Number.isFinite(best) ? Math.round(best * 1000) / 1000 : null
}

/** The site an arrow key moves to: the nearest one that actually lies that way, not the number plus eight.
 *
 *  A direction only counts when the step is more across than along -- on a hexagonal array every neighbour is
 *  at an angle, and the one nearest the way the key points is the one a hand means.
 */
export function toward(sites: Site[], from: number, dx: number, dy: number): number | null {
  const here = sites.find((s) => s.channel === from)
  if (!here) return null
  let best: { channel: number; d: number } | null = null
  for (const s of sites) {
    if (s.channel === from) continue
    const ax = s.x_um - here.x_um, ay = s.y_um - here.y_um
    const along = ax * dx + ay * dy
    if (along <= 0) continue                                  // behind, or square to the way the key points
    const across = Math.abs(ax * dy - ay * dx)
    if (across > along) continue                              // more sideways than forwards: not that way
    const d = Math.hypot(ax, ay) + across                     // nearest, and straightest, wins
    if (best === null || d < best.d) best = { channel: s.channel, d }
  }
  return best ? best.channel : null
}

/** The way an arrow key points, in the array's own coordinates.
 *
 *  A box drawn on its side puts the array's y across the screen and its x down it, so the key a hand pressed
 *  is not the direction a site lies in. The screen's own step is translated here, once, so that the picture
 *  and the keyboard agree about which site is to the right.
 */
export function heading(dx: number, dy: number, turned: boolean): [number, number] {
  return turned ? [dy, dx === 0 ? 0 : -dx] : [dx, dy]
}

/** A round number of micrometres that fits inside the box, for the scale bar under a picture. */
export function scaleBar(width_um: number): number {
  const want = width_um / 4
  const steps = [10, 20, 25, 50, 100, 200, 250, 500, 1000, 2000, 5000]
  for (let i = steps.length - 1; i >= 0; i--) if (steps[i] <= want) return steps[i]
  return steps[0]
}
