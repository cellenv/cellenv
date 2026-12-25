import { useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import { api } from '../api/client'
import type { Job, NamedTerm, PulseLog, ShareReview, Vocabulary } from '../api/types'
import { useApi } from '../api/useApi'
import { time, unit } from '../app/format'
import { type ConceptId, type Count, address, matches, partOf, pulses, relationsOf, tree, valueOf } from '../app/terms'
import { CellPicture } from '../components/culture/CellPicture'
import { CultureRings } from '../components/culture/CultureRings'
import { SimulatedTag, StatusBadge } from '../components/experiment/StatusBadge'
import { LANG, LOCALE, TEMPLATE_TITLE, t } from '../i18n'
import { TERM_KO } from '../i18n/terms'
import { meaningOf, nameOf, relationName, title } from '../i18n/termText'
import '../styles/terms.css'

const ko = LANG === 'ko'
const count = (n: number) => n.toLocaleString(LOCALE)
const nc = (n: number) => `${n.toLocaleString(LOCALE, { maximumFractionDigits: 1 })} nC`

/** What the words of a result mean: a small map for how they relate, with a run's own values on it, and a list to
 *  find one in. */
export function Terms() {
  const [q, setQ] = useSearchParams()
  const vocabulary = useApi(api.terms, [])
  const jobs = useApi(() => api.jobs({ limit: 50 }), [])
  const finished = jobs.data?.filter((j) => j.manifest) ?? []
  // "none" is the map without a run. Otherwise the run asked for, or the newest one that has pulses to show.
  const asked = q.get('job')
  const id = asked === 'none' ? null : asked ?? (finished.find((j) => j.charge_nc) ?? finished[0])?.id ?? null
  const run = useApi<{ job: Job; review: ShareReview | null; log: PulseLog | null } | null>(async () => {
    if (!id) return null
    const job = await api.job(id)
    if (!job.manifest) return { job, review: null, log: null }
    // Without a readable pulse log the numbers still stand, so only the dots and the limits are left out.
    const [review, log] = await Promise.all([api.share(id), api.pulses(id).catch(() => null)])
    return { job, review, log }
  }, [id])
  const rings = q.get('view') === 'culture'
  const cultures = useApi(() => (rings ? api.cultures(undefined, true) : Promise.resolve([])), [rings])
  const dish = !rings ? null : q.get('culture') ?? run.data?.job.culture_id ?? (!id || run.error ? cultures.data?.[0]?.id : null) ?? null
  const past = useApi(() => (dish ? api.timeline(dish, 90) : Promise.resolve(null)), [dish])
  const set = (k: string, value: string) => setQ((p) => { p.set(k, value); return p }, { replace: true })

  const v = vocabulary.data
  if (vocabulary.error) return <div className="alert">{vocabulary.error}</div>
  if (!v || !jobs.data && !jobs.error) return <div className="muted">{t('불러오는 중…', 'Loading…')}</div>
  const wanted = q.get('term') ?? 'run'
  const picked = wanted in v.concepts ? wanted : 'run'
  const now = run.data && run.data.job.id === id ? run.data : null
  const counts = pulses(now?.review ?? null)
  const pick = (k: string) => set('term', k)
  const show = (view: string, job?: string) => setQ((p) => { p.set('view', view); if (job) p.set('job', job); return p })
  const options = id && !finished.some((j) => j.id === id) && now ? [now.job, ...finished] : finished
  return (
    <>
      <div className="head">
        <div><h1>{t('온톨로지', 'Ontology')}</h1>
          <p className="muted">{rings ? t('배양체가 거친 실행을 나이테처럼 쌓았습니다. 가운데가 가장 오래된 실행입니다. 고리를 누르면 그 실행의 세포가 열립니다.', 'The runs a culture has been through, laid down like the rings of a tree with the oldest in the middle. Select a ring to open its run as a cell.')
            : t('실행 하나를 세포로 그렸습니다. 세포막은 안전 한도이고, 점은 템플릿이 요청한 펄스입니다. 이름을 누르면 뜻과 관계가 나옵니다.', 'One run, drawn as a cell. The membrane is the safety limits and the dots are the pulses the template asked for. Select a name for its meaning and relations.')}</p></div>
        {rings ? <label className="field" style={{ minWidth: 0, maxWidth: '100%' }}>{t('배양체', 'Culture')}
          <select style={{ maxWidth: '100%' }} value={dish ?? ''} onChange={(e) => set('culture', e.target.value)}>
            {cultures.data?.map((c) => <option key={c.id} value={c.id}>{c.label}</option>)}
          </select></label>
        : <label className="field" style={{ minWidth: 0, maxWidth: '100%' }}>{t('값을 표시할 실행', 'Show the values of')}
          <select style={{ maxWidth: '100%' }} value={id ?? 'none'} onChange={(e) => set('job', e.target.value)}>
            {options.map((j) => <option key={j.id} value={j.id}>{time(j.started_at ?? j.created_at)} · {TEMPLATE_TITLE[j.template] ?? j.template} · {j.culture_label}</option>)}
            <option value="none">{t('실행 없이 뜻만 보기', 'No run, meanings only')}</option>
          </select></label>}
      </div>
      <div className="tabs" role="group" aria-label={t('보기', 'View')}>
        <button type="button" className={rings ? '' : 'on'} aria-pressed={!rings} onClick={() => show('run')}>{t('실행 하나', 'One run')}</button>
        <button type="button" className={rings ? 'on' : ''} aria-pressed={rings} onClick={() => show('culture')}>{t('배양체의 이력', "A culture's history")}</button>
      </div>
      {rings ? <section className="card stack">
        {past.data?.culture.simulated && <div><SimulatedTag on /></div>}
        {past.error && <div className="alert">{past.error}</div>}
        {past.data && <CultureRings data={past.data} onRun={(job) => show('run', job)} />}
      </section> : <>
      {run.error && id && <div className="alert">{run.error}</div>}
      {now && !now.job.manifest && <div className="note">{t('아직 끝나지 않은 실행이라 결과에 적힌 값이 없습니다.', 'This run has not finished, so it has no results to show yet.')}</div>}
      {!!now?.review?.problems.length && <div className="alert">{t('이 결과는 자기 기록과 맞지 않습니다. 아래 값을 믿기 전에 공유 화면에서 확인하세요.', 'This result does not match its own records. Check the share page before relying on these values.')} <Link to={`/jobs/${now.job.id}/share`}>{t('확인하기', 'Check')}</Link></div>}
      <section className="card stack">
        <div className="row between" style={{ alignItems: 'flex-start' }}>
          <div className="cp-said" aria-live="polite"><b>{title(nameOf(v, picked))}</b> {meaningOf(v, picked)}</div>
          {now && <span className="row"><StatusBadge s={now.job.state} /><SimulatedTag on={now.job.simulated} /></span>}</div>
        <CellPicture key={now?.job.id ?? 'none'} v={v} job={now?.job ?? null} counts={counts} log={now?.log ?? null} picked={picked} onPick={pick} />
      </section>
      <Detail v={v} id={picked} job={now?.job ?? null} counts={counts} onPick={pick} />
      </>}
      <Everything v={v} onPick={(k) => { setQ((p) => { p.set('term', k); p.set('view', 'run'); return p }, { replace: true }); document.querySelector('.cp-said')?.scrollIntoView({ block: 'center' }) }} />
    </>
  )
}

/** An identifier. It opens its definition in place, so reading one does not wait for another site. */
function Outside({ v, id }: { v: Vocabulary; id: string }) {
  const url = address(v, id), own = v.own[id]?.definition, said = v.said[id] ?? own
  if (!said) return url ? <a href={url} target="_blank" rel="noreferrer"><span className="mono">{id}</span></a> : <span className="mono">{id}</span>
  return (
    <details className="tm-said"><summary className="mono">{id}</summary>
      <div className="note"><div lang="en">{said}</div>
        <div className="small muted">{own ? t('Cellenv의 정의입니다. ', 'As Cellenv defines it. ') : t('공개 온톨로지의 정의를 그대로 옮긴 것입니다. ', 'As the public ontology words it. ')}
          {url && <a href={url} target="_blank" rel="noreferrer">{t('원래 사이트에서 열기', 'Open at its source')}</a>}</div></div>
    </details>
  )
}

function Detail({ v, id, job, counts, onPick }: { v: Vocabulary; id: ConceptId; job: Job | null; counts: Record<string, Count>; onPick: (k: string) => void }) {
  const c = v.concepts[id], parent = partOf(v, id)
  const n = counts[id]
  const value = job && (n ? (n.n === null ? null : t(`${count(n.n)}개`, count(n.n)) + (n.charge !== null ? ` · ${nc(n.charge)}` : '')) : valueOf(id, job))
  const stated = id === 'species' || id === 'cell_line' || id === 'cell_type'
    ? ((job?.manifest?.culture as Record<string, { id?: string | null }> | undefined)?.[id]?.id ?? null) : null
  const to = (k: string) => <button type="button" className="tm-link" onClick={() => onPick(k)}>{nameOf(v, k)}</button>
  return (
    <aside className="card stack">
      <h2 style={{ margin: 0 }}>{title(nameOf(v, id))}</h2>
      <dl className="tm-facts">
        {job && <><dt>{t('이 실행에서', 'In this run')}</dt><dd>
          {value ? <b>{value}</b> : <span className="muted">{id === 'charge' ? t('펄스마다 감사 기록에 있음', 'per pulse, in the audit log') : t('적혀 있지 않음', 'not stated')}</span>}
          {stated && <div><Outside v={v} id={stated} /></div>}
          {n && <div><Link className="small" to={`/jobs/${job.id}/share`}>{t('근거 기록 보기', 'See the records behind it')}</Link></div>}
          {(id === 'species' || id === 'cell_line' || id === 'cell_type') && !value && <div className="small"><Link to="/lab">{t('배양체 설명 적기', 'Describe the culture')}</Link></div>}
        </dd></>}
        {c.term && <><dt>{t('용어', 'Term')}</dt><dd><Outside v={v} id={c.term.id} />
          <div className="small muted">{c.term.match === 'close' ? t(`${c.term.name}: 거의 같은 뜻입니다`, `${c.term.name}: means nearly the same`)
            : c.term.match === 'related' ? t(`${c.term.name}: 관련은 있지만 같은 뜻은 아닙니다`, `${c.term.name}: related, not the same`)
            : t('알맞은 공개 용어가 없어 Cellenv가 정의했습니다', 'Defined by Cellenv, because no ontology it uses has it')}</div></dd></>}
        {c.vocabulary && <><dt>{t('식별자', 'Identifiers')}</dt><dd>{VOCABULARY[c.vocabulary] ?? c.vocabulary}</dd></>}
        {(c.one_of || parent) && <><dt>{t('구분', 'Kinds')}</dt><dd>
          {parent && <div>{to(parent)}{t('의 한 가지', ' (one of its kinds)')}</div>}
          {c.one_of && <div>{t('다음 중 하나: ', 'each is one of: ')}{c.one_of.map((k, i) => <span key={k}>{i > 0 && ', '}{to(k)}</span>)}</div>}</dd></>}
        {relationsOf(v, id).length > 0 && <><dt>{t('관계', 'Relations')}</dt><dd><ul>{relationsOf(v, id).map((r) => (
          <li key={`${r.from}>${r.to}`}>{r.from === id ? nameOf(v, id) : to(r.from)} {ko ? '→' : relationName(r)} {r.to === id ? nameOf(v, id) : to(r.to)}{ko && <span className="muted"> ({relationName(r)})</span>}
            {r.near && <div className="small muted tm-near"> · {t('비슷한 공개 용어', 'near')} <Outside v={v} id={r.near.id} /></div>}</li>))}</ul></dd></>}
        <dt>{t('결과 파일', 'In the files')}</dt><dd><ul>{c.fields.map((f) => {
          const [file, field] = f.split('/'), u = v.fields[file]?.[field]?.unit
          return <li key={f}><span className="mono">{field}</span>{u && ` (${unit(u)})`} <span className="small muted">{file}</span></li>
        })}</ul></dd>
      </dl>
    </aside>
  )
}
const VOCABULARY: Record<string, string> = { NCBITaxon: 'NCBI Taxonomy', RRID: 'Cellosaurus (RRID)', CL: 'Cell Ontology' }

function Everything({ v, onPick }: { v: Vocabulary; onPick: (k: string) => void }) {
  const [text, setText] = useState('')
  const known = (x: NamedTerm) => matches(text, [x.name, x.id, ...(x.also ?? []), TERM_KO[x.id]])
  const concepts = Object.entries(v.concepts).filter(([k, c]) => matches(text, [nameOf(v, k), meaningOf(v, k), c.name, c.term?.id, c.term?.name, ...c.fields]))
  const types = tree(v.cell_type, known), species = v.species.filter(known), lines = v.known_lines.filter(known)
  const from = (id?: string) => { const s = v.species.find((x) => x.id === id); return s ? (ko && TERM_KO[s.id]) || s.name : '' }
  const entry = (x: NamedTerm, note?: string, depth = 0, hit = true) => (
    <li key={x.id} className={hit ? '' : 'way'}><span style={{ paddingLeft: depth * 18 }}>{(ko && TERM_KO[x.id]) || x.name}</span>
      <div>{ko && TERM_KO[x.id] && `${x.name} · `}<Outside v={v} id={x.id} />{x.also && <span className="muted"> · {x.also.join(', ')}</span>}{note && <span className="muted"> · {note}</span>}</div></li>)
  const nothing = !concepts.length && !types.length && !species.length && !lines.length
  return (
    <section className="card stack">
      <div className="row between"><h2 style={{ margin: 0 }}>{t('모든 용어', 'All terms')}</h2>
        <input type="search" value={text} onChange={(e) => setText(e.target.value)} aria-label={t('용어 찾기', 'Find a term')} placeholder={t('이름, 식별자, 결과 항목으로 찾기', 'Find by name, identifier or field')} style={{ width: 280, maxWidth: '100%' }} /></div>
      {nothing && <div className="muted">{t('찾는 용어가 없습니다.', 'No term matches.')}</div>}
      {concepts.length > 0 && <div><h3>{t('실행을 설명하는 말', 'Words a run is described with')}</h3>
        <ul className="tm-list">{concepts.map(([k]) => <li key={k}><span><button type="button" className="tm-link" onClick={() => onPick(k)}>{title(nameOf(v, k))}</button></span><span>{meaningOf(v, k)}</span></li>)}</ul></div>}
      {types.length > 0 && <div><h3>{t('이름으로 적을 수 있는 세포 종류', 'Cell types known by name')}</h3>
        <ul className="tm-list">{types.map((r) => entry(r.item, undefined, r.depth, r.hit))}</ul></div>}
      {species.length > 0 && <div><h3>{t('이름으로 적을 수 있는 종', 'Species known by name')}</h3><ul className="tm-list">{species.map((x) => entry(x))}</ul></div>}
      {lines.length > 0 && <div><h3>{t('종을 확인할 수 있는 세포주', 'Cell lines whose species is checked')}</h3><ul className="tm-list">{lines.map((x) => entry(x, from(x.species)))}</ul>
        <p className="small muted" style={{ margin: '8px 0 0' }}>{t('식별자를 함께 적었을 때 이 세포주와 맞지 않는 종은 저장되지 않습니다. 다른 세포주는 적은 그대로 남습니다.', 'With its identifier given, a species that disagrees with one of these lines is refused. Any other line is kept as typed.')}</p></div>}
    </section>
  )
}
