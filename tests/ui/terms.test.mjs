// The ontology page's data: node --test tests/ui/terms.test.mjs (Node 22.18+ reads the TypeScript as it is).
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'
import { CELL, LABEL, LIMITS, MOST_RINGS, ROW, anchor, dots, edge, inside, link, lipids, perDot, rings, shareOf, strip, times, upTo, usage } from '../../web/console/src/app/cell.ts'
import { address, matches, partOf, pulses, tree, valueOf } from '../../web/console/src/app/terms.ts'
import { CONCEPT_KO, RELATION_KO, TERM_KO } from '../../web/console/src/i18n/terms.ts'

const v = JSON.parse(readFileSync(new URL('../../packages/cellenv-core/src/cellenv/terms.json', import.meta.url)))
const fig = (key, counted, entries = 0) => ({ key, counted, entries })
const review = (admitted, delivered, failed, unconfirmed, denied) => ({ chain: { ok: true }, pulses: admitted, figures: [
  fig('total_charge_nc', admitted * 2), fig('delivered_charge_nc', delivered * 2, delivered), fig('failed', failed), fig('unconfirmed', unconfirmed), fig('denied', denied)] })

test('everything the vocabulary has is in the picture or its sums, and has Korean', () => {
  const summed = Object.keys(pulses(null))
  const shown = new Set([...Object.keys(LABEL), ...summed, 'charge'])              // charge is written beside the sums
  assert.deepEqual(Object.keys(v.concepts).filter((k) => !shown.has(k)), [])
  assert.deepEqual([...shown].filter((k) => !(k in v.concepts)), [])
  assert.deepEqual(Object.keys(CONCEPT_KO).sort(), Object.keys(v.concepts).sort())
  assert.deepEqual(Object.keys(RELATION_KO).sort(), v.relations.map((r) => `${r.from}>${r.to}`).sort())
  assert.deepEqual(Object.keys(TERM_KO).sort(), [...v.species, ...v.cell_type].map((x) => x.id).sort())
})

const hits = (p, l, by = 0) => p.x > l.x - by && p.x < l.x + l.w + by && p.y > l.y - by && p.y < l.y + ROW + by

test('no relation is drawn through a name it is not about', () => {
  for (const r of v.relations) {
    const l = link(r.from, r.to)
    if (!anchor(r.from) || !anchor(r.to)) { assert.equal(l, null); continue }
    for (const [id, box] of Object.entries(LABEL)) if (id !== r.from && id !== r.to) for (let k = 0; k <= 1; k += 0.01)
      assert.ok(!hits({ x: l.a.x + (l.b.x - l.a.x) * k, y: l.a.y + (l.b.y - l.a.y) * k }, box), `${r.from} to ${r.to} crosses ${id}`)
  }
})

const pulse = (outcome, t_s = 0, more = {}) => ({ t_s, outcome, code: outcome === 'denied' ? 'RATE' : null, channels: [1, 2], amplitude_ua: 1, width_us: 200, charge_nc: outcome === 'denied' ? null : 0.4, ...more })
const many = (n, outcome, more) => Array.from({ length: n }, (_, i) => pulse(outcome, i, more))

test('a denied pulse stops outside at the limit that denied it, an admitted one gets in, and none hides a name', () => {
  const reasons = [...LIMITS.map((l) => l.code), 'HEALTH', 'SOMETHING_NEW']
  for (const run of [many(160, 'delivered'), many(9999, 'failed'), ...reasons.map((code) => [...many(3, 'unconfirmed'), ...many(700, 'denied', { code })])])
    for (const d of dots(run).dots) {
      assert.equal(inside(d.at), d.kind !== 'denied', JSON.stringify(d))
      for (const [id, box] of Object.entries(LABEL)) assert.ok(!hits(d.at, box, 3), `${d.kind} ${run[d.i].code} on ${id}`)
      const limit = LIMITS.find((l) => l.code === run[d.i].code)
      if (limit) assert.ok(Math.hypot(d.at.x - edge(limit.at, 20).x, d.at.y - edge(limit.at, 20).y) < 90, limit.code)
    }
  assert.ok(inside(CELL) && !inside(edge(60, 5)) && inside(edge(60, -5)))
})

test('dots stand for the counts, and one pulse out of thousands still shows', () => {
  const of = (run) => { const { dots: ds, per } = dots(run); return [per, ...['delivered', 'failed', 'unconfirmed', 'denied'].map((k) => ds.filter((d) => d.kind === k).length)] }
  assert.deepEqual(of([...many(60, 'delivered'), ...many(25, 'failed'), ...many(5, 'unconfirmed'), ...many(10, 'denied')]), [1, 60, 25, 5, 10])
  assert.deepEqual(of([...many(9998, 'delivered'), pulse('unconfirmed'), pulse('denied')]), [100, 100, 0, 1, 1])
  assert.deepEqual(of([]), [1, 0, 0, 0, 0])
  assert.deepEqual([1, 2, 3, 11].map((n) => perDot((per) => n / per <= 1)), [1, 2, 5, 20])
})

test('the dots of a moment are the pulses asked for until then', () => {
  const run = [pulse('delivered', 1), pulse('denied', 2), pulse('denied', 'nan'), pulse('delivered', 5)], ts = times(run)
  assert.deepEqual(ts, [1, 2, 2, 5])                                             // a refused clock reading takes no time of its own
  assert.deepEqual([0, 1, 2, 4.9, 5].map((t) => upTo(ts, t)), [0, 1, 3, 3, 4])
  assert.deepEqual(dots(run).dots.map((d) => d.i).sort(), [0, 1, 2, 3])
  const s = strip(run, ts, 4)
  assert.deepEqual([s.ok, s.denied, s.top], [[1, 0, 0, 1], [0, 2, 0, 0], 2])
})

test('a limit fills by what was admitted, and what is not known is not a zero', () => {
  const log = { day_before_nc: 10, limits: {}, pulses: [pulse('delivered', 1), pulse('denied', 1.01, { amplitude_ua: 99 }), pulse('failed', 1.5, { amplitude_ua: 2, channels: [1] })] }
  const by = (values) => Object.fromEntries(LIMITS.map((l, i) => [l.code, values[i]]))
  assert.deepEqual(by(usage(log)(0)), { AMPLITUDE: 0, WIDTH: 0, CHANNELS: 0, CULTURE_BUDGET: 10, RUN_BUDGET: 0, RATE: 0 })
  assert.deepEqual(by(usage(log)(3)), { AMPLITUDE: 2, WIDTH: 200, CHANNELS: 2, CULTURE_BUDGET: 10.8, RUN_BUDGET: 0.8, RATE: 2 })
  assert.equal(by(usage({ ...log, day_before_nc: null })(3)).CULTURE_BUDGET, null)
  assert.deepEqual([shareOf(1, 4), shareOf(9, 4), shareOf(0, 0), shareOf(1, null), shareOf(null, 4), shareOf(1, undefined)], [0.25, 1, 1, null, null, null])
  for (const [i] of LIMITS.entries()) {                                          // each stretch has lipids from empty to full
    const own = lipids().filter((l) => l.limit === i).map((l) => l.share)
    assert.ok(own.length >= 8 && Math.min(...own) < 0.15 && Math.max(...own) > 0.85, LIMITS[i].code)
  }
})

test('rings are the last runs, oldest inside, never overlapping, and no charge is still a ring', () => {
  const run = (i, charge_nc) => ({ id: String(i), started_at: i, charge_nc })
  const rs = rings(Array.from({ length: 30 }, (_, i) => run(29 - i, i % 3 ? i * 100 : null)))
  assert.deepEqual(rs.map((r) => r.run.id), Array.from({ length: MOST_RINGS }, (_, i) => String(30 - MOST_RINGS + i)))
  rs.forEach((r, i) => { assert.ok(r.w >= 1.5); if (i) assert.ok(r.r - r.w / 2 > rs[i - 1].r + rs[i - 1].w / 2) })
  assert.equal(rings([]).length, 0)
})

test('a run without a log says nothing, which is not zero', () => {
  assert.equal(pulses({ chain: null, pulses: 0, figures: [] }).admitted.n, null)
  assert.equal(pulses(review(0, 0, 0, 0, 0)).request.n, 0)
  const old = review(5, 5, 0, 0, 0)
  old.figures = old.figures.filter((x) => x.key !== 'failed')                      // a result from an earlier version
  assert.equal(pulses(old).failed.n, null)
})

test('a value is what the result states, and nothing is filled in', () => {
  const job = { id: 'j', template: 'x', template_version: '1', device_name: 'd', culture_label: 'C',
    manifest: { culture: { species: { name: null, id: 'NCBITaxon:9544' } }, safety: { health: 0.8, policy: { id: 'lab', version: '2' } } } }
  assert.deepEqual(['species', 'cell_line', 'health', 'policy'].map((k) => valueOf(k, job)), ['NCBITaxon:9544', null, '0.80', 'lab 2'])
  assert.equal(valueOf('health', { ...job, manifest: null }), null)
})

test('a search keeps the way down to a hit', () => {
  const rows = tree(v.cell_type, (x) => matches('HIPPO', [x.name]))
  assert.deepEqual(rows.map((r) => [r.item.name, r.hit]), [['neural cell', false], ['neuron', false], ['cerebral cortex neuron', false], ['hippocampal neuron', true]])
  assert.equal(tree(v.cell_type, () => true).length, v.cell_type.length)
})

test('addresses and parts', () => {
  assert.equal(address(v, 'CL:0000540'), 'http://purl.obolibrary.org/obo/CL_0000540')
  assert.ok(address(v, 'cellenv:AdmittedPulse').endsWith('docs/terms.md#admittedpulse'))
  assert.equal(address(v, 'what:1'), null)
  assert.equal(partOf(v, 'failed'), 'admitted')
})
