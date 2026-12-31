// The windows of a run, as three pictures share one clock: node --test tests/ui/windows.test.mjs
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { clockOf, hottest, rowsOf, spanOf, windowsOf } from '../../web/console/src/app/windows.ts'

const ev = (n, start, end, counts, round_trip_ms = 1, stimulated = false) =>
  ({ kind: 'window', data: { n, start_s: start, end_s: end, counts, spikes: counts.reduce((a, b) => a + b, 0), round_trip_ms, stimulated } })

test('only window events are read, oldest first', () => {
  const out = windowsOf([{ kind: 'state', data: {} }, ev(2, 1, 2, [0, 1]), ev(1, 0, 1, [2, 0]), { kind: 'trial', data: {} }])
  assert.deepEqual(out.map((w) => w.n), [1, 2])
  assert.deepEqual(out.map((w) => w.spikes), [2, 1])
})

test('a replayed stream does not draw a window twice', () => {
  // the event stream replays everything past before it streams; the same window must not become two
  const out = windowsOf([ev(1, 0, 1, [1]), ev(2, 1, 2, [1]), ev(1, 0, 1, [1])])
  assert.equal(out.length, 2)
})

test('a window event without a number is not drawn at all', () => {
  assert.deepEqual(windowsOf([{ kind: 'window', data: { counts: [1] } }]), [])
})

test('the clock runs from the first window to the last, however they arrived', () => {
  const c = clockOf(windowsOf([ev(1, 10, 11, [0]), ev(2, 11, 14, [0])]))
  assert.deepEqual([c.from, c.to], [10, 14])
  assert.equal(c.span, 4)
  assert.equal(clockOf([]).span, 0)       // nothing to draw, and nothing to divide by
})

test('a window sits where its own time says, and never past the end', () => {
  const ws = windowsOf([ev(1, 0, 1, [0]), ev(2, 3, 4, [0])])
  const c = clockOf(ws)
  const a = spanOf(ws[0], c), b = spanOf(ws[1], c)
  assert.equal(a.left, 0)
  assert.equal(b.left, 0.75)
  assert.ok(b.left + b.width <= 1 + 1e-9)
})

test('a window too short to see is still drawn', () => {
  const ws = windowsOf([ev(1, 0, 0.001, [0]), ev(2, 0.001, 10, [0])])
  assert.ok(spanOf(ws[0], clockOf(ws)).width > 0)
})

test('the rows are the electrodes that saw something, plus the stimulated ones', () => {
  const ws = windowsOf([ev(1, 0, 1, [0, 5, 0, 2])])
  assert.deepEqual(rowsOf(ws, [0]), [0, 1, 3])     // channel 0 saw nothing and is kept because it was stimulated
  assert.deepEqual(rowsOf(ws), [1, 3])
})

test('a long array is cut to the busiest rows, and a stimulated electrode is never cut', () => {
  const counts = Array.from({ length: 256 }, (_, i) => i)
  const ws = windowsOf([ev(1, 0, 1, counts)])
  const rows = rowsOf(ws, [3], 10)
  assert.equal(rows.length, 10)
  assert.ok(rows.includes(3))                      // kept although 252 electrodes were busier
  assert.deepEqual(rows, [...rows].sort((a, b) => a - b))
})

test('the shading is measured against the busiest electrode in any one window', () => {
  const ws = windowsOf([ev(1, 0, 1, [1, 9]), ev(2, 1, 2, [4, 0])])
  assert.equal(hottest(ws, [0, 1]), 9)
  assert.equal(hottest(ws, [0]), 4)
  assert.equal(hottest([], [0]), 0)
})
