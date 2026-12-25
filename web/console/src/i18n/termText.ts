import type { Vocabulary } from '../api/types'
import { LANG } from '.'
import { CONCEPT_KO, RELATION_KO } from './terms'

const ko = LANG === 'ko'
export const nameOf = (v: Vocabulary, id: string) => (ko && CONCEPT_KO[id]?.[0]) || v.concepts[id].name
export const meaningOf = (v: Vocabulary, id: string) => (ko && CONCEPT_KO[id]?.[1]) || v.concepts[id].definition
export const relationName = (r: { from: string; to: string; name: string }) => (ko && RELATION_KO[`${r.from}>${r.to}`]) || r.name
/** An English name as a heading. In a sentence it stays as it is. */
export const title = (s: string) => s[0].toUpperCase() + s.slice(1)
