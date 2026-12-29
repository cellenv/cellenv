// The console places a film the same way the server does: node --test tests/ui/film.test.mjs
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'
import { channels, place } from '../../web/console/src/app/film.ts'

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
