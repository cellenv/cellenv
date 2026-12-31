// Which stage of an experiment a run is on: node --test tests/ui/stages.test.mjs
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { STAGES, stageOf, through } from '../../web/console/src/app/stages.ts'

test('a run that does not exist yet is at the first stage', () => {
  assert.equal(stageOf(undefined), 'compose')
  assert.equal(stageOf(null), 'compose')
  assert.equal(stageOf({}), 'compose')
})

test('every state the server can give lands on a stage', () => {
  const states = ['QUEUED', 'ASSIGNED', 'RUNNING', 'REJECTED', 'COMPLETED', 'FAILED', 'CANCELLED', 'EXPIRED']
  for (const state of states) assert.ok(STAGES.includes(stageOf({ state })), state)
})

test('a refused run is back at the safety check, where the answer is', () => {
  assert.equal(stageOf({ state: 'REJECTED' }), 'check')
})

test('a run that ended, however it ended, is at the result', () => {
  for (const state of ['COMPLETED', 'FAILED', 'CANCELLED', 'EXPIRED']) {
    assert.equal(stageOf({ state }), 'result', state)
  }
})

test('waiting and running are told apart, because only one of them can be stopped', () => {
  assert.equal(stageOf({ state: 'QUEUED' }), 'queued')
  assert.equal(stageOf({ state: 'ASSIGNED' }), 'running')
  assert.equal(stageOf({ state: 'RUNNING' }), 'running')
})

test('how far along never reaches the end before the result, and never passes it', () => {
  assert.equal(through('compose'), 0.2)
  assert.equal(through('result'), 1)
  const seen = STAGES.map(through)
  assert.deepEqual(seen, [...seen].sort((a, b) => a - b))
})
