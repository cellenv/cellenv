// Which room a screen is in, and where the corridor puts an experiment: node --test tests/ui/rooms.test.mjs
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'
import { position, ROOMS, roomOf } from '../../web/console/src/app/rooms.ts'

const NOW = 1_800_000_000
const job = (state, more = {}) => ({ id: `job_${state}`, state, created_at: NOW - 60, assigned_at: null, ended_at: null, ...more })
const at = (o) => { const p = position({ running: [], recent: [], counts: {}, ...o }, NOW); return [p.stage, p.at, p.job?.id ?? null] }

test('every screen the router has is in a room', () => {
  const router = readFileSync(new URL('../../web/console/src/app/router.tsx', import.meta.url), 'utf8')
  const paths = [...router.matchAll(/path: '([a-z][^']*)'/g)].map((m) => `/${m[1]}`)
  assert.ok(paths.length >= 11)
  for (const p of paths) assert.ok(roomOf(p), `${p} is in no room`)
  for (const r of ROOMS) for (const p of r.paths) assert.ok(paths.includes(p), `${r.id} has a door to ${p}, which is no screen`)
})
test('the floor plan itself is no room, and a run is in the archive', () => {
  assert.equal(roomOf('/'), null)
  assert.equal(roomOf('/jobs/job_1/results'), 'rec')
  assert.equal(roomOf('/laboratory'), null)
})
test('a run on a device comes before one that waits', () => {
  assert.deepEqual(at({ running: [job('RUNNING')], recent: [job('QUEUED')], counts: { RUNNING: 1, QUEUED: 1 } }), ['running', 'inc', 'job_RUNNING'])
  assert.deepEqual(at({ recent: [job('QUEUED')], counts: { QUEUED: 1 } }), ['queued', 'queue', 'job_QUEUED'])
})
test('one that waits behind the newest eight still counts as waiting', () => {
  assert.deepEqual(at({ recent: [job('COMPLETED')], counts: { QUEUED: 1 } }), ['queued', 'queue', null])
})
test('a rejection stands at the check that rejected it', () => {
  assert.deepEqual(at({ recent: [job('REJECTED')] }), ['refused', 'gate', 'job_REJECTED'])
  assert.deepEqual(at({ recent: [job('REJECTED', { assigned_at: NOW - 50 })] }), ['refused-device', 'inc', 'job_REJECTED'])
})
test('a run that ended is the headline for ten minutes', () => {
  assert.deepEqual(at({ recent: [job('COMPLETED', { created_at: NOW - 9000, ended_at: NOW - 599 })] }), ['done', 'rec', 'job_COMPLETED'])
  assert.deepEqual(at({ recent: [job('COMPLETED', { created_at: NOW - 9000, ended_at: NOW - 601 })] }), ['idle', null, null])
})
