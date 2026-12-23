import { useState } from 'react'
import { Link, useParams } from 'react-router'
import { api, download } from '../api/client'
import type { CultureDescription, Job, ShareFigure, ShareReview } from '../api/types'
import { useApi } from '../api/useApi'
import { num, short } from '../app/format'
import { SimulatedTag, StatusBadge } from '../components/experiment/StatusBadge'
import { LANG, LOCALE, TEMPLATE_TITLE, t } from '../i18n'

const NAME: Record<string, string> = {
  total_charge_nc: t('허용한 전하', 'Charge admitted'), delivered_charge_nc: t('장비가 확인한 전하', 'Charge the device confirmed'),
  unconfirmed: t('확인되지 않은 펄스', 'Unconfirmed pulses'), failed: t('실패한 펄스', 'Failed pulses'), denied: t('거부한 펄스', 'Denied pulses'),
  health: t('시작할 때의 건강 점수', 'Health score at the start'), policy_digest: t('적용한 정책', 'Policy in force'),
  mean_evoked_spikes_per_trial: t('반복당 유발 스파이크', 'Evoked spikes per trial'), response_probability: t('반응 확률', 'Response probability'),
}
const HOW: Record<string, string> = {
  total_charge_nc: t('감사 기록의 허용된 펄스마다 전하를 더한 값입니다.', 'The charge of every admitted pulse in the audit log, added up.'),
  delivered_charge_nc: t('허용된 펄스 가운데 장비가 전달했다고 보고한 것만 더한 값입니다.', 'Only the admitted pulses that the device reported delivering.'),
  unconfirmed: t('허용했지만 전달도 실패도 보고되지 않은 펄스 수입니다.', 'Pulses that were admitted and never reported as delivered or failed.'),
  failed: t('장비가 전달하지 못했다고 보고한 펄스 수입니다.', 'Pulses the device reported it could not deliver.'),
  denied: t('안전 검사가 막은 펄스 수입니다.', 'Pulses the safety check stopped.'),
  health: t('감사 기록의 첫 줄에 남은 값입니다. 한도를 줄일지가 이 값으로 정해졌습니다.', 'From the first entry of the audit log. It decided whether the limits were lowered.'),
  policy_digest: t('저장된 한도(policy.json)에서 다시 계산한 지문입니다.', 'The fingerprint worked out again from the stored limits (policy.json).'),
  mean_evoked_spikes_per_trial: t('반복마다 기록된 스파이크 수의 평균입니다.', 'The mean of the spike counts recorded for each trial.'),
  response_probability: t('스파이크가 하나라도 나온 반복의 비율입니다.', 'The share of trials with at least one spike.'),
}
const LICENCES: [string, string][] = [
  ['', t('아직 정하지 않음', 'Not decided yet')], ['https://spdx.org/licenses/CC-BY-4.0', 'CC BY 4.0'], ['https://spdx.org/licenses/CC0-1.0', 'CC0 1.0'],
  ['https://spdx.org/licenses/CC-BY-NC-4.0', 'CC BY-NC 4.0'], ['other', t('다른 라이선스 (주소 입력)', 'Another licence (give its address)')],
]
const MISSING: Record<string, string> = { species: t('종', 'species'), cell_line: t('세포주', 'cell line'), cell_type: t('세포 종류', 'cell type') }

const shown = (f: ShareFigure, v = f.stated) => f.key === 'policy_digest' ? short(String(v), 12) : `${typeof v === 'number' ? v.toLocaleString(LOCALE, { maximumFractionDigits: 3 }) : num(v)}${f.unit ? ` ${f.unit}` : ''}`

/** The run told in sentences where every number can be opened, then what to settle before it leaves the lab. */
export function Share() {
  const { id = '' } = useParams()
  const job = useApi(() => api.job(id), [id])
  const { data: r, error } = useApi(() => api.share(id), [id])
  const [open, setOpen] = useState('total_charge_nc')
  if (error || job.error) return <div className="alert">{error ?? job.error}</div>
  if (!r || !job.data) return <div className="muted">{t('불러오는 중…', 'Loading…')}</div>
  const j = job.data
  const picked = r.figures.find((f) => f.key === open) ?? r.figures[0]
  return (
    <>
      <div className="crumb"><Link to="/jobs">{t('작업', 'Jobs')}</Link> / <Link to={`/jobs/${id}`}>{id}</Link> / <Link to={`/jobs/${id}/results`}>{t('결과', 'Results')}</Link> / {t('공유', 'Share')}</div>
      <div className="head">
        <div><h1 className="row">{t('공유·내보내기', 'Share or export')} · {j.template} <StatusBadge s={j.state} /> <SimulatedTag on={r.simulated} /></h1>
          <p className="muted">{t('숫자를 누르면 그 숫자가 어느 기록에서 나왔는지 볼 수 있습니다.', 'Select a number to see the records it comes from.')}</p></div>
      </div>
      {r.problems.length > 0 && <div className="alert" style={{ display: 'block' }}><b>{t('이 결과는 자기 기록과 맞지 않아 내보낼 수 없습니다.', 'This result does not match its own records, so it cannot be exported.')}</b>
        <ul style={{ margin: '6px 0 0', paddingLeft: 18 }}>{r.problems.map((p) => <li key={p} className="mono">{p}</li>)}</ul></div>}
      <div className="grid2">
        <section className="card stack">
          <div className="row between"><h2 style={{ margin: 0 }}>{t('이 실행을 설명하는 글', 'What this run says')}</h2><Copy text={plain(j, r)} /></div>
          <Story j={j} r={r} open={picked?.key} onOpen={setOpen} />
        </section>
        {picked ? <Evidence f={picked} id={id} chain={r.chain} /> : <aside className="card muted">{t('감사 기록이 없어 숫자를 확인할 수 없습니다.', 'There is no audit log to check the numbers against.')}</aside>}
      </div>
      <Export j={j} r={r} />
    </>
  )
}

/** With the year and the time zone: this text is read elsewhere, and later. */
const when = (ts: number | null) => ts ? new Date(ts * 1000).toLocaleString(LOCALE, { dateStyle: 'long', timeStyle: 'long' }) : '—'

type Part = string | ShareFigure
/** The same sentences for the screen (numbers can be opened) and for the clipboard. */
function sentences(j: Job, r: ShareReview): Part[][] {
  const f = (k: string) => r.figures.find((x) => x.key === k)
  const p = j.params, n = (k: string) => (Array.isArray(p[k]) ? (p[k] as unknown[]).length : null)
  const channels = n('channels') ?? n('input_channels')
  const out: Part[][] = []
  const with_ = (...parts: (Part | undefined)[]) => { if (parts.every((x) => x !== undefined)) out.push(parts as Part[]) }
  const title = `${TEMPLATE_TITLE[j.template] ?? j.template} (${j.template} ${j.template_version})`
  if (r.simulated) out.push([t('시뮬레이터에서 실행했습니다. 살아 있는 배양체는 쓰지 않았습니다.', 'This was run on a simulator. No living culture was involved.')])
  out.push([t(`${when(j.started_at)}에 ${j.device_name}의 배양체 ${j.culture_label}에서 ${title} 템플릿을 실행했습니다.`, `The template ${title} was run on culture ${j.culture_label} on ${j.device_name}, starting ${when(j.started_at)}.`)])
  const dish = j.manifest?.culture as CultureDescription | undefined
  const what = [dish?.species, dish?.cell_line, dish?.cell_type].filter((x) => x?.name ?? x?.id).map((x) => (x!.name && x!.id ? `${x!.name} (${x!.id})` : x!.name ?? x!.id)).join(', ')
  if (what) out.push([t(`배양체 설명: ${what}.`, `The culture: ${what}.`)])
  if (r.pulses && channels && typeof p.amplitude_ua === 'number') out.push([t(`${channels}개 채널에 ${num(p.amplitude_ua)} µA, ${num(p.width_us)} µs 펄스를 ${r.pulses.toLocaleString(LOCALE)}번 허용했습니다.`, `${r.pulses.toLocaleString(LOCALE)} pulses of ${num(p.amplitude_ua)} µA and ${num(p.width_us)} µs were admitted, on ${channels} channels.`)])
  if (r.pulses) {
    with_(t('허용한 전하는 모두 ', 'The charge admitted was '), f('total_charge_nc'), t('이고, 장비는 그중 ', ', and the device confirmed delivering '), f('delivered_charge_nc'), t('를 전달했다고 확인했습니다.', '.'))
    with_(t('확인되지 않은 펄스 ', 'Unconfirmed pulses: '), f('unconfirmed'), t('개, 실패한 펄스 ', '. Failed pulses: '), f('failed'), t('개, 안전 검사가 거부한 펄스 ', '. Pulses denied by the safety check: '), f('denied'), t('개입니다.', '.'))
  }
  with_(t('시작할 때 건강 점수는 ', 'The health score at the start was '), f('health'), t('였습니다.', '.'))
  with_(t('적용한 정책의 지문은 ', 'The policy in force has the fingerprint '), f('policy_digest'), t('입니다.', '.'))
  with_(t('반복당 평균 ', 'A mean of '), f('mean_evoked_spikes_per_trial'), t('개의 스파이크가 나왔고, 반응 확률은 ', ' spikes followed each trial, and the response probability was '), f('response_probability'), t('입니다.', '.'))
  if (j.state !== 'COMPLETED') out.push([t(`이 실행은 끝까지 가지 못했습니다: ${j.error ?? j.state}`, `This run did not finish: ${j.error ?? j.state}`)])
  return out
}
const plain = (j: Job, r: ShareReview) => `${sentences(j, r).map((s) => s.map((x) => (typeof x === 'string' ? x : x.key === 'policy_digest' ? String(x.stated) : shown(x))).join('')).join(' ')} (${j.id})`

function Story({ j, r, open, onOpen }: { j: Job; r: ShareReview; open?: string; onOpen: (k: string) => void }) {
  return <div className="story" lang={LANG}>{sentences(j, r).map((s, i) => (
    <p key={i}>{s.map((x, k) => typeof x === 'string' ? <span key={k}>{x}</span> : (
      <button key={k} type="button" className={`fig ${x.ok ? '' : 'bad'}`} aria-pressed={x.key === open} onClick={() => onOpen(x.key)}>{shown(x)}</button>))}</p>))}</div>
}

function Copy({ text }: { text: string }) {
  const [done, setDone] = useState<boolean | null>(null)
  return <button type="button" className="btn sm ghost" onClick={() => {
    // The clipboard is missing on plain http from another machine, which is how a lab often opens this.
    (navigator.clipboard?.writeText(text) ?? Promise.reject()).then(() => setDone(true), () => setDone(false))
  }}>{done === null ? t('글 복사', 'Copy text') : done ? t('복사했습니다', 'Copied') : t('복사할 수 없습니다. 직접 선택하세요', 'Cannot copy here. Select the text')}</button>
}

function Evidence({ f, id, chain }: { f: ShareFigure; id: string; chain: ShareReview['chain'] }) {
  return (
    <aside className="card stack" aria-live="polite">
      <div className="row between"><h2 style={{ margin: 0 }}>{NAME[f.key] ?? f.key}</h2><span className={`badge ${f.ok ? 'b-ok' : 'b-bad'}`}>{f.ok ? t('기록과 일치', 'Matches') : t('기록과 다름', 'Differs')}</span></div>
      <div style={{ fontSize: 24, fontWeight: 800, overflowWrap: 'anywhere' }}>{shown(f)}</div>
      <p style={{ margin: 0 }}>{HOW[f.key]}</p>
      <ol className="trace">
        <li><b>{t('결과에 적힌 값', 'Stated in the result')}</b><span className="mono">{f.stated_in}</span><span>{shown(f)}</span></li>
        <li><b>{t('다시 센 값', 'Counted again')}</b><span className="mono">{f.counted_from}</span><span className={f.ok ? '' : 'tl-low'}>{f.counted === null ? '—' : shown(f, f.counted)}</span></li>
        <li><b>{t(`근거 기록 ${f.entries.toLocaleString(LOCALE)}줄`, `${f.entries.toLocaleString(LOCALE)} entries behind it`)}</b>
          {f.sample.length === 0 && <span className="small muted">{t('해당하는 기록이 없어 0입니다.', 'There are none, so it is 0.')}</span>}
          {f.sample.map((e, i) => <span key={i} style={{ display: 'contents' }}>
            {i === f.sample.length - 1 && f.entries > f.sample.length && <span className="small muted">⋮</span>}
            <code>{line(e)}</code></span>)}</li>
        {chain && f.counted_from === 'audit.jsonl' && <li><b>{chain.ok ? t('해시 체인이 온전함', 'Hash chain intact') : t('해시 체인이 끊김', 'Hash chain broken')}</b><span className="small muted">{t(`${chain.entries.toLocaleString(LOCALE)}줄, 끝 값`, `${chain.entries.toLocaleString(LOCALE)} entries, ending in`)} <span className="mono">{short(chain.head, 12)}</span></span></li>}
      </ol>
      <a className="small" href={api.fileUrl(id, f.counted_from)} onClick={(e) => { e.preventDefault(); download(api.fileUrl(id, f.counted_from), f.counted_from) }}>{t(`${f.counted_from} 전체 받기`, `Download all of ${f.counted_from}`)}</a>
    </aside>
  )
}

/** One log entry on one line: what identifies it and what it says, without the two long hashes. */
function line(e: Record<string, unknown>): string {
  const { prev: _p, hash, kind, seq, policy: _q, ...rest } = e
  const body = Object.entries(rest).map(([k, v]) => `${k}=${Array.isArray(v) ? `[${v.join(',')}]` : String(v)}`).join(' ')
  return `${seq !== undefined ? `#${seq} ` : ''}${kind} ${body}${typeof hash === 'string' ? ` · ${hash.slice(0, 8)}` : ''}`
}

function Export({ j, r }: { j: Job; r: ShareReview }) {
  const [choice, setChoice] = useState('')
  const [url, setUrl] = useState('')
  const [authors, setAuthors] = useState('')
  const [err, setErr] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const licence = choice === 'other' ? url.trim() : choice
  const people = authors.split('\n').map((a) => a.trim()).filter(Boolean)
  const good = r.files.filter((f) => f.ok).length, same = r.figures.filter((f) => f.ok).length
  const item = (ok: boolean | null, title: string, note?: React.ReactNode) => (
    <li><span className={`badge ${ok === null ? 'b-idle' : ok ? 'b-ok' : 'b-bad'}`}>{ok === null ? t('비어 있음', 'Not stated') : ok ? t('확인', 'OK') : t('문제', 'Problem')}</span><div><b>{title}</b>{note && <div className="small muted">{note}</div>}</div></li>)
  async function save() {
    setBusy(true); setErr(null)
    try { await download(api.crateUrl(j.id, licence, people), `${j.id}${r.simulated ? '-SIMULATED' : ''}.crate.zip`) } catch (e) { setErr((e as Error).message) } finally { setBusy(false) }
  }
  return (
    <section className="card stack">
      <h2 style={{ margin: 0 }}>{t('내보내기 전 점검', 'Before it leaves the lab')}</h2>
      <div className="cols">
        <ul className="ready">
          {item(good === r.files.length, t(`파일 ${good}/${r.files.length}개가 체크섬과 일치`, `${good} of ${r.files.length} files match their checksum`))}
          {r.chain && item(r.chain.ok, r.chain.ok ? t('펄스 감사 체인이 온전함', 'The pulse audit chain is intact') : t('펄스 감사 체인이 끊김', 'The pulse audit chain is broken'))}
          {r.figures.length > 0 && item(same === r.figures.length, t(`숫자 ${same}/${r.figures.length}개를 기록에서 다시 세어 확인`, `${same} of ${r.figures.length} numbers counted again from the records`))}
          {r.missing.length > 0
            ? item(null, t(`배양체 설명: ${r.missing.map((m) => MISSING[m]).join(', ')}`, `About the culture: ${r.missing.map((m) => MISSING[m]).join(', ')}`), <>{t('이미 끝난 실행에는 더할 수 없습니다. 다음 실행부터 남도록', 'It cannot be added to a finished run. For the next ones,')} <Link to="/lab">{t('배양체·장비에서 적어 두세요', 'describe it under Cultures and devices')}</Link>.</>)
            : item(true, t('배양체의 종, 세포주, 세포 종류가 적혀 있음', 'Species, cell line and cell type are stated'))}
          {item(licence ? true : null, licence ? t('라이선스를 적음', 'A licence is given') : t('라이선스', 'Licence'), !licence && t('정하지 않으면 "라이선스 없음"이라고 적혀 나갑니다. 받은 사람은 다시 쓸 수 없습니다.', 'Without one the export says so, and nobody may reuse the data.'))}
          {item(people.length ? true : null, people.length ? t(`저자 ${people.length}명`, `${people.length} author(s)`) : t('저자', 'Authors'))}
        </ul>
        <div className="stack">
          <label className="field">{t('라이선스', 'Licence')}
            <select value={choice} onChange={(e) => setChoice(e.target.value)}>{LICENCES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></label>
          {choice === 'other' && <label className="field">{t('라이선스 주소', 'Address of the licence')}<input type="url" placeholder="https://" value={url} onChange={(e) => setUrl(e.target.value)} /></label>}
          <label className="field">{t('저자 (한 줄에 한 명, ORCID는 괄호 안에)', 'Authors (one per line, ORCID iD in brackets)')}
            <textarea rows={3} placeholder="Ada Lovelace (0000-0002-1825-0097)" value={authors} onChange={(e) => setAuthors(e.target.value)} /></label>
          {err && <div className="alert">{err}</div>}
          <div className="row"><button type="button" className="btn" disabled={busy || r.problems.length > 0 || (choice === 'other' && !licence)} onClick={save}>{t('RO-Crate 내려받기', 'Download RO-Crate')}</button></div>
          <div className="small muted">{t('RO-Crate는 연구 데이터 저장소가 읽는 형식입니다. 결과 파일 전부와 그 설명이 zip 하나에 들어갑니다. 내려받기만 하며 어디에도 올리지 않습니다.', 'RO-Crate is a format research data repositories read: all result files and a description of them in one zip. This only downloads it; nothing is uploaded anywhere.')}
            {r.simulated && ` ${t('시뮬레이터 데이터라고 표시되어 나갑니다.', 'It is marked as simulator data.')}`}</div>
        </div>
      </div>
    </section>
  )
}
