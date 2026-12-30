// The console places a film the same way the server does: node --test tests/ui/film.test.mjs
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'
import { at, channels, middle, nearest, place, spread, step } from '../../web/console/src/app/film.ts'

const fixture = JSON.parse(readFileSync(new URL('../fixtures/film-cases.json', import.meta.url)))
const cases = fixture.cases

const arrays = Object.fromEntries(Object.entries(fixture.arrays).map(([name, a]) => [name, a.electrodes]))

for (const c of cases) {
  test(`the server and the console agree: ${c.name}`, () => {
    const film = { holes: c.film }
    const got = place(film, { x_um: 0, y_um: 0, rotation_deg: 0, ...c.placement }, arrays[c.array])
    if (c.refused) {
      assert.deepEqual(got.refused, c.refused)
      return
    }
    assert.ok(got.sites, `expected sites, got ${JSON.stringify(got)}`)
    assert.deepEqual(got.sites.map((s) => s.id), c.sites.map((s) => s.id))
    assert.deepEqual(got.sites.map((s) => s.channel), c.sites.map((s) => s.channel))
    got.sites.forEach((s, i) => assert.ok(Math.abs(s.error_um - c.sites[i].error_um) <= 0.01,
      `${s.id}: ${s.error_um} vs ${c.sites[i].error_um}`))
  })
}

test('the holes decide the order the channels are passed in', () => {
  const film = { holes: [
    { id: 'b', param: 'input_channels', role: 'stim', x_um: 200, y_um: 0 },
    { id: 'a', param: 'input_channels', role: 'stim', x_um: 0, y_um: 0 },
    { id: 'o', param: 'sense_channels', role: 'observe', x_um: 400, y_um: 0 },
  ] }
  const got = place(film, { x_um: 0, y_um: 0, rotation_deg: 0 }, arrays['grid-8x8'])
  assert.deepEqual(channels(film, got.sites), { input_channels: [1, 0], sense_channels: [2] })
})

test('a device with no geometry takes no film', () => {
  const film = { holes: [{ id: 's1', param: 'channels', role: 'stim', x_um: 0, y_um: 0 }] }
  assert.deepEqual(place(film, { x_um: 0, y_um: 0, rotation_deg: 0 }, []), { refused: ['s1'], why: 'no-geometry' })
})

test('a refused film is still measured, so the picture can say how far off the holes are', () => {
  const { arrays } = fixture
  const sites = arrays['grid-8x8'].electrodes
  // two holes a tenth of a pitch apart want the same electrode: place refuses, nearest still answers
  const film = { holes: [{ id: 's1', param: 'channels', role: 'stim', x_um: 0, y_um: 0 },
                         { id: 's2', param: 'channels', role: 'stim', x_um: 20, y_um: 0 }] }
  const spot = { x_um: 400, y_um: 400, rotation_deg: 0 }
  const refused = place(film, spot, sites)
  assert.deepEqual(refused.refused, ['s1', 's2'])
  const near = nearest(film, spot, sites)
  assert.deepEqual(near.map((s) => s.channel), [18, 18])
  assert.deepEqual(near.map((s) => s.error_um), [0, 20])
})

test('a hole beyond the array is measured against the site on the edge', () => {
  const sites = fixture.arrays['grid-8x8'].electrodes
  const film = { holes: [{ id: 's1', param: 'channels', role: 'stim', x_um: 0, y_um: 0 }] }
  const [one] = nearest(film, { x_um: 2000, y_um: 0, rotation_deg: 0 }, sites)
  assert.equal(one.channel, 7)                 // the far end of the first row, at 1400 um
  assert.equal(one.error_um, 600)
})

test('a hole is stepped in the directions of the array, whatever angle the film sits at', () => {
  const hole = { id: 's1', param: 'channels', role: 'stim', x_um: 0, y_um: 0 }
  const film = { holes: [hole] }
  // where a hole ends up, to the nearest micrometre and without a signed zero to argue about
  const where = (spot) => at(hole, spot).map((v) => Math.round(v) + 0)
  // square on: a step to the right is a step to the right
  const flat = step({ x_um: 0, y_um: 0, rotation_deg: 0 }, 's1', 100, 0)
  assert.deepEqual(where(flat), [100, 0])
  // turned a quarter: pressing right still moves the hole right on the array, not along the film
  const turned = step({ x_um: 0, y_um: 0, rotation_deg: 90 }, 's1', 100, 0)
  assert.deepEqual(where(turned), [100, 0])
  // and at an angle nobody would choose on purpose
  const odd = step({ x_um: 0, y_um: 0, rotation_deg: 37 }, 's1', 0, 50)
  assert.deepEqual(where(odd), [0, 50])
  // steps add up rather than replacing each other
  const twice = step(step({ x_um: 0, y_um: 0, rotation_deg: 37 }, 's1', 0, 50), 's1', 0, 50)
  assert.deepEqual(where(twice), [0, 100])
  assert.equal(film.holes[0].x_um, 0)       // the film itself is never edited
})

test('a film starts over the electrode nearest the middle, not at a corner', () => {
  const grid = fixture.arrays['grid-8x8'].electrodes
  const start = middle(grid)
  // the 8x8 grid runs 0..1400 in both directions, so the middle is one of the four centre sites
  assert.ok([600, 800].includes(start.x_um) && [600, 800].includes(start.y_um), JSON.stringify(start))
  assert.equal(start.rotation_deg, 0)
  assert.ok(grid.some((e) => e.x_um === start.x_um && e.y_um === start.y_um))  // it is an electrode, not a gap
  // a hexagonal array has its centre site at the centre, and that is where a film starts
  const hex = fixture.arrays['hex-61'].electrodes
  const h = middle(hex)
  assert.ok(hex.some((e) => e.x_um === h.x_um && e.y_um === h.y_um))
  assert.deepEqual(middle([]), { x_um: 0, y_um: 0, rotation_deg: 0 })
})

test('a new film sits on the electrodes themselves, so a probe takes one hole per site', () => {
  // A linear probe is a column: holes laid on a square grid of its pitch land two on one electrode, and
  // the first film anybody sees cannot be submitted.
  const probe = Array.from({ length: 32 }, (_, i) => ({ channel: i, x_um: 0, y_um: i * 50 }))
  const seats = spread(probe, 4)
  assert.equal(new Set(seats.map(([x, y]) => `${x},${y}`)).size, 4)
  assert.ok(seats.every(([x]) => x === 0))
  const grid = []
  for (let r = 0; r < 8; r++) for (let c = 0; c < 8; c++) grid.push({ channel: r * 8 + c, x_um: c * 200, y_um: r * 200 })
  const four = spread(grid, 4)
  assert.equal(new Set(four.map(([x, y]) => `${x},${y}`)).size, 4)
  assert.ok(four.every(([x, y]) => Math.abs(x) <= 200 && Math.abs(y) <= 200))
})

test('the electrodes a new film sits on are where the film is laid, so it starts with no error', () => {
  const grid = []
  for (let r = 0; r < 8; r++) for (let c = 0; c < 8; c++) grid.push({ channel: r * 8 + c, x_um: c * 200, y_um: r * 200 })
  const spot = middle(grid)
  const holes = spread(grid, 3).map(([x, y], i) => ({ id: `s${i + 1}`, param: 'channels', role: 'stim', x_um: x, y_um: y }))
  const out = place({ holes }, spot, grid)
  assert.ok('sites' in out, 'a film made of the array itself can be placed')
  assert.deepEqual(out.sites.map((s) => s.error_um), [0, 0, 0])
})
