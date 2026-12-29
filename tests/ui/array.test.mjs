// Where the console puts the sites of an array: node --test tests/ui/array.test.mjs
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { heading, pitchOf, placed, scaleBar, toward } from '../../web/console/src/app/array.ts'

const grid = (rows, cols, pitch = 200) => {
  const electrodes = []
  for (let r = 0; r < rows; r++) for (let c = 0; c < cols; c++) electrodes.push({ channel: electrodes.length, x_um: c * pitch, y_um: r * pitch })
  return { name: `grid-${rows}x${cols}`, pitch_um: pitch, electrodes }
}
// 61 sites on a hexagonal array: every other row is offset by half a pitch
const hex = () => {
  const electrodes = []
  for (let r = -4; r <= 4; r++) {
    const n = 9 - Math.abs(r)
    for (let i = 0; i < n; i++) electrodes.push({ channel: electrodes.length, x_um: (i - (n - 1) / 2) * 100, y_um: r * 86.6 })
  }
  return { name: 'hex-61', pitch_um: 100, electrodes }
}

test('a device with no geometry is not placed, and is not guessed at', () => {
  assert.equal(placed(null), null)
  assert.equal(placed({ name: 'mea-60' }), null)
  assert.equal(placed({ electrodes: [] }), null)
})

test('a square array keeps its shape, and the corners sit inside the box', () => {
  const g = placed(grid(8, 8))
  assert.equal(g.aspect, 1)
  assert.equal(g.sites.length, 64)
  assert.ok(g.sites.every((s) => s.x > 0 && s.x < 1 && s.y > 0 && s.y < 1))
  assert.deepEqual([g.sites[0].x, g.sites[0].y], [g.sites[0].y, g.sites[0].x])   // channel 0 on the diagonal
  assert.ok(g.sites[7].x > g.sites[0].x && g.sites[7].y === g.sites[0].y)        // the first row is a row
})

test('a missing corner stays missing: 60 sites, no site where the corner was', () => {
  const full = grid(8, 8).electrodes
  const corners = new Set([0, 7, 56, 63])
  const mea = { name: 'mea-60', pitch_um: 200, electrodes: full.filter((e) => !corners.has(e.channel)) }
  const g = placed(mea)
  assert.equal(g.sites.length, 60)
  const first = g.sites[0]                                                      // was channel 1, so it is not at the left edge
  assert.ok(first.x > 0.1 && first.x < 0.3)
})

test('a linear probe is laid on its side only when asked, and says so', () => {
  const probe = grid(32, 1, 50)
  assert.equal(placed(probe).turned, false)
  const g = placed(probe, { turn: true })
  assert.equal(g.turned, true)
  assert.ok(g.aspect > 3)
  assert.ok(g.sites.every((s) => Math.abs(s.y - 0.5) < 1e-9))                    // one row, across the box
})

test('a dense array hides its numbers; a sparse one does not', () => {
  assert.equal(placed(grid(16, 16, 17.5)).dense, true)
  assert.equal(placed(grid(8, 8)).dense, false)
})

test('an arrow key moves to the neighbour that lies that way', () => {
  const sites = grid(8, 8).electrodes
  assert.equal(toward(sites, 0, 1, 0), 1)                                       // right
  assert.equal(toward(sites, 0, 0, 1), 8)                                       // down, and not "plus eight" by arithmetic
  assert.equal(toward(sites, 0, -1, 0), null)                                   // nothing to the left of the first site
  assert.equal(toward(sites, 9, 0, -1), 1)
})

test('on a hexagonal array the key goes to a real neighbour, not to the next number', () => {
  const sites = hex().electrodes
  const centre = sites.find((s) => s.x_um === 0 && s.y_um === 0).channel
  const right = toward(sites, centre, 1, 0)
  const here = sites[centre], there = sites[right]
  assert.equal(there.y_um, here.y_um)
  assert.ok(Math.abs(there.x_um - here.x_um - 100) < 1e-6)
  const up = sites[toward(sites, centre, 0, -1)]
  assert.ok(up.y_um < here.y_um && Math.hypot(up.x_um - here.x_um, up.y_um - here.y_um) < 110)
})

test('a missing site is skipped, so an arrow key never lands on a hole', () => {
  const full = grid(8, 8).electrodes
  const sites = full.filter((e) => e.channel !== 1)
  assert.equal(toward(sites, 0, 1, 0), 2)
})

test('the pitch is the smallest distance between two sites', () => {
  assert.equal(pitchOf(grid(8, 8).electrodes), 200)
  assert.equal(pitchOf(grid(16, 16, 17.5).electrodes), 17.5)
  assert.equal(pitchOf([{ channel: 0, x_um: 0, y_um: 0 }]), null)
})

test('the scale bar is a round number that fits inside the picture', () => {
  assert.equal(scaleBar(1400), 250)
  assert.equal(scaleBar(262.5), 50)
  assert.equal(scaleBar(1), 10)
})

test('the box is wider than the sites, and the scale bar is measured against the box', () => {
  const g = placed(grid(8, 8))                       // 1400 um of sites, half a pitch of margin each side
  assert.equal(g.width_um, 1400)
  assert.equal(g.box_um, 1600)
  // The bar is drawn as a fraction of the box, so a quarter of the box is what a reader measures against.
  const bar = scaleBar(g.box_um)
  assert.equal(bar, 250)
  assert.ok(bar / g.box_um < 0.2)
})

test('a probe laid on its side turns the arrow keys with it', () => {
  const probe = { name: 'probe-32', pitch_um: 50, electrodes: Array.from({ length: 32 }, (_, i) => ({ channel: i, x_um: 0, y_um: i * 50 })) }
  const g = placed(probe, { turn: true })
  assert.equal(g.turned, true)
  // Drawn on its side, the array's y runs across the screen: a key to the right is a step towards channel 0.
  assert.deepEqual(heading(1, 0, true), [0, -1])
  assert.deepEqual(heading(0, 1, true), [1, 0])
  assert.deepEqual(heading(1, 0, false), [1, 0])
  const right = heading(1, 0, g.turned)
  assert.equal(toward(probe.electrodes, 5, right[0], right[1]), 4)
  const left = heading(-1, 0, g.turned)
  assert.equal(toward(probe.electrodes, 5, left[0], left[1]), 6)
  // and the site drawn to the right of channel 5 really is channel 4
  const at = (c) => g.sites.find((s) => s.channel === c)
  assert.ok(at(4).x > at(5).x && Math.abs(at(4).y - at(5).y) < 1e-9)
})
