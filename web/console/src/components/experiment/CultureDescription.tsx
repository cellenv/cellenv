import { useId, useState } from 'react'
import { api } from '../../api/client'
import type { CultureDescription as Described, Term } from '../../api/types'
import { useApi } from '../../api/useApi'
import { LANG, t } from '../../i18n'
import { TERM_KO } from '../../i18n/terms'

const FIELDS = ['species', 'cell_line', 'cell_type'] as const
const typed = (x?: Term) => (x?.name && x.id ? `${x.name} (${x.id})` : x?.name ?? x?.id ?? '')

export function DescriptionText({ d }: { d?: Described | null }) {
  return <>{FIELDS.filter((f) => d?.[f]).map((f, i) => (
    <span key={f} title={d![f]!.id ?? undefined}>{i > 0 && ' · '}{d![f]!.name ?? d![f]!.id}</span>))}</>
}

/** Species, cell line and cell type: a name, an identifier, or both. The server looks up the names it knows. */
export function DescriptionForm({ d, label, onSave }: {
  d: Described | null; label: string; onSave: (v: { species: string; cell_line: string; cell_type: string }) => void
}) {
  const [v, setV] = useState({ species: typed(d?.species), cell_line: typed(d?.cell_line), cell_type: typed(d?.cell_type) })
  const list = useId()
  const terms = useApi(api.terms, []).data       // suggestions only: any other name can still be typed
  const known = { species: terms?.species, cell_line: terms?.known_lines, cell_type: terms?.cell_type }
  const hint = { species: t('종 (예: human)', 'Species (e.g. human)'), cell_line: t('세포주 (예: KOLF2.1J (CVCL_B5P3))', 'Cell line (e.g. KOLF2.1J (CVCL_B5P3))'),
    cell_type: t('세포 종류 (예: glutamatergic neuron)', 'Cell type (e.g. glutamatergic neuron)') }
  return (
    <div className="stack" style={{ gap: 6, marginTop: 6 }}>
      {FIELDS.map((f) => <input key={f} list={`${list}${f}`} aria-label={`${label} ${hint[f]}`} placeholder={hint[f]} value={v[f]} onChange={(e) => setV({ ...v, [f]: e.target.value })} />)}
      {FIELDS.map((f) => <datalist key={f} id={`${list}${f}`}>{known[f]?.map((x) => (
        <option key={x.id} value={`${x.name} (${x.id})`}>{[LANG === 'ko' && TERM_KO[x.id], ...(x.also ?? [])].filter(Boolean).join(', ')}</option>))}</datalist>)}
      <div className="row"><button className="btn sm" onClick={() => onSave(v)}>{t('저장', 'Save')}</button></div>
    </div>
  )
}
