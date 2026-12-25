// The vocabulary the server gives (cellenv terms), joined with one run: what the ontology page draws and lists.
// No text for people here, so tests/ui/terms.test.mjs can read it as it is.
import type { Concept, Job, Relation, ShareReview, Vocabulary } from '../api/types'

export type ConceptId = string
export interface Count { n: number | null; charge: number | null }

/** Pulses of a run, counted from its audit log by the server. Null where the run has no record of it. */
export function pulses(r: ShareReview | null): Record<string, Count> {
  const f = (k: string) => (r?.chain ? r.figures.find((x) => x.key === k) : undefined)
  const n = (k: string) => { const c = f(k)?.counted; return typeof c === 'number' ? c : null }
  const admitted = r?.chain ? r.pulses : null, denied = n('denied')
  return {
    request: { n: admitted === null || denied === null ? null : admitted + denied, charge: null },
    admitted: { n: admitted, charge: n('total_charge_nc') }, denied: { n: denied, charge: null },
    delivered: { n: f('delivered_charge_nc')?.entries ?? null, charge: n('delivered_charge_nc') },
    failed: { n: n('failed'), charge: null }, unconfirmed: { n: n('unconfirmed'), charge: null },
  }
}

const term = (x: unknown): string | null => {
  const v = x as { name?: string | null; id?: string | null } | undefined
  return v ? v.name ?? v.id ?? null : null
}
/** What this run has for a concept, as one short text. Null: the run does not say. */
export function valueOf(id: ConceptId, job: Job): string | null {
  const m = (job.manifest ?? {}) as Record<string, Record<string, unknown> | undefined>
  const policy = m.safety?.policy as { id?: string; version?: string } | undefined
  switch (id) {
    case 'run': return job.id
    case 'culture': return job.culture_label
    case 'species': case 'cell_line': case 'cell_type': return term(m.culture?.[id])
    case 'health': return typeof m.safety?.health === 'number' ? m.safety.health.toFixed(2) : null
    case 'template': return `${job.template}@${job.template_version}`
    case 'device': return job.device_name
    case 'policy': return policy?.id ? `${policy.id} ${policy.version ?? ''}`.trim() : null
    default: return null
  }
}

/** Where an identifier can be read about; null for a prefix the vocabulary does not name. */
export function address(v: Vocabulary, id: string): string | null {
  const [prefix, local] = [id.slice(0, id.indexOf(':')), id.slice(id.indexOf(':') + 1)]
  return v.prefixes[prefix] ? v.prefixes[prefix] + (prefix === 'cellenv' ? local.toLowerCase() : local) : null
}

/** The concepts and named terms that answer a search, by any of the texts given for them. */
export const matches = (query: string, texts: (string | null | undefined)[]): boolean => {
  const q = query.trim().toLocaleLowerCase()
  return !q || texts.some((x) => x?.toLocaleLowerCase().includes(q))
}

export interface Row<T> { item: T; depth: number; hit: boolean }
/** Items under what they are a kind of. A search keeps the way down to each hit. */
export function tree<T extends { id: string; broader?: string }>(items: T[], hit: (x: T) => boolean): Row<T>[] {
  const walk = (parent: string | undefined, depth: number): Row<T>[] => items.filter((x) => x.broader === parent).flatMap((x) => {
    const below = walk(x.id, depth + 1), self = hit(x)
    return self || below.length ? [{ item: x, depth, hit: self }, ...below] : []
  })
  return walk(undefined, 0)
}

export const relationsOf = (v: Vocabulary, id: ConceptId): Relation[] => v.relations.filter((r) => r.from === id || r.to === id)
export const partOf = (v: Vocabulary, id: ConceptId): string | null =>
  Object.entries(v.concepts).find(([, c]: [string, Concept]) => c.one_of?.includes(id))?.[0] ?? null
