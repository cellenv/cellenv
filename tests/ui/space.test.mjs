// The allowed space the console draws: node --test tests/ui/space.test.mjs (Node 22.18+ reads the TypeScript as it is).
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { blockedBy, ceiling, nearest, places, space } from '../../web/console/src/app/space.ts'

const stack = (over = {}) => {
  const v = { max_amplitude_ua: 2.5, max_width_us: 400, width_step_us: 20, max_charge_per_run_nc: 4000, ...over }
  return {
    layers: [{ kind: 'device' }, { kind: 'lab' }], effective: {},
    rows: Object.entries(v).map(([item, effective]) => ({ item, effective, source: ['lab'], layers: [item === 'max_width_us' ? 1000 : 9, effective] })),
  }
}
// 4 channels, 500 trials: 2 phases x 4 x 500 / 1000 = 4 nC per µA·µs
const seen = (used = 0, cap = 20000) => ({ at: { width: 200, amplitude: 1 }, v: { estimate: { charge_nc: 800 }, budget: { used_nc: used, cap_nc: cap } } })
const at = { width: 200, amplitude: 1 }

test('without an estimate only the box is known', () => {
  const s = space(stack(), null, at)
  assert.deepEqual(ceiling(s, 400), { amplitude: 2.5, by: 'amplitude' })
  assert.equal(blockedBy(s, { width: 420, amplitude: 1 }), 'width')
})

test('the tightest charge limit bends the ceiling and is named', () => {
  const s = space(stack(), seen(), at)
  assert.deepEqual(ceiling(s, 400), { amplitude: 2.5, by: 'amplitude' })     // 4000 nC exactly: still allowed
  const late = space(stack(), seen(18000), at)                               // 2000 nC left today
  assert.deepEqual(ceiling(late, 400), { amplitude: 1.25, by: 'day' })
  assert.equal(ceiling(space(stack({ max_charge_per_run_nc: 1000 }), seen(), at), 400).by, 'run')
})

test('no daily cap leaves the day out, a spent one leaves nothing', () => {
  assert.equal(space(stack(), seen(0, null), at).dayLeft, null)
  const spent = space(stack(), seen(21000), at)
  assert.equal(spent.dayLeft, 0)
  assert.equal(nearest(spent, at), null)
})

test('the nearest point is allowed, on the width step, and is the point itself when that is allowed', () => {
  const s = space(stack(), seen(18000), at)
  assert.deepEqual(nearest(s, at), at)
  for (const p of [{ width: 400, amplitude: 2.5 }, { width: 480, amplitude: 1 }, { width: 210, amplitude: 9 }]) {
    const n = nearest(s, p)
    assert.equal(blockedBy(s, n), null)
    assert.equal(n.width % 20, 0)
  }
})

test('a policy that allows no amplitude has no nearest point', () => {
  assert.equal(nearest(space(stack({ max_amplitude_ua: 0 }), seen(), at), at), null)
})

test('a point dragged to the edge does not push the edge away', () => {
  const s = space(stack(), seen(), at)
  const again = space(stack(), seen(), { width: s.xMax, amplitude: s.yMax })
  assert.deepEqual([again.xMax, again.yMax], [s.xMax, s.yMax])
})

test('runs at the same place share a dot, and one that does not say where it was has none', () => {
  const r = (id, amplitude_ua, width_us) => ({ id, amplitude_ua, width_us })
  assert.deepEqual(places([r('a', 1, 200), r('b', 1, 200), r('c', 2, 200), r('d', null, 200)]).map((p) => p.runs.length), [2, 1])
})
