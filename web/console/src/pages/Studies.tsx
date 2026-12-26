import { useState } from 'react'
import { Link } from 'react-router'
import { api, download } from '../api/client'
import type { Study } from '../api/types'
import { useApi } from '../api/useApi'
import { time } from '../app/format'
import { useMe } from '../app/Layout'
import { StatusBadge } from '../components/experiment/StatusBadge'
import { Copy } from '../components/Copy'
import { t, templateName } from '../i18n'

/** How far each arm is: filled by what has finished, outlined by what is still running. */
function ArmBar({ a }: { a: Study['arms'][number] }) {
  const pct = (n: number) => `${Math.min(100, Math.round((100 * n) / a.planned_n))}%`
  return (
    <tr>
      <td><b>{a.name}</b>{a.is_control && <span className="small muted"> · {t('대조군', 'control')}</span>}</td>
      <td className="small mono">{Object.entries(a.params).map(([k, v]) => `${k}=${JSON.stringify(v)}`).join(' ') || '–'}</td>
      <td style={{ minWidth: 120 }}>
        <div className="meter" aria-label={t(`${a.name} 진행`, `${a.name} progress`)}>
          <div className="used" style={{ width: pct(a.completed) }} />
          <div className="add" style={{ width: pct(a.assigned - a.completed) }} />
        </div>
        <span className="small muted">{t(`완료 ${a.completed} / 계획 ${a.planned_n}`, `${a.completed} of ${a.planned_n} done`)}
          {a.assigned > a.completed && ` · ${t(`진행 ${a.assigned - a.completed}`, `${a.assigned - a.completed} running`)}`}</span>
      </td>
    </tr>
  )
}

function StudyCard({ s, onChange }: { s: Study; onChange: () => void }) {
  const me = useMe()
  const cultures = useApi(() => api.cultures(), [])
  const [culture, setCulture] = useState('')
  const [note, setNote] = useState('')
  const [err, setErr] = useState<string | null>(null)
  const [closing, setClosing] = useState(false)
  const full = useApi(() => api.study(s.id), [s.id, s.assigned])
  const mine = me?.id === s.registered_by || me?.role === 'admin'
  const act = (p: Promise<unknown>) => p.then(() => { setErr(null); setClosing(false); setNote(''); onChange() }, (e: Error) => setErr(e.message))

  return (
    <section className="card stack">
      <div className="row between">
        <div><h2 style={{ margin: 0 }}>{s.title}</h2>
          <div className="small muted">{templateName(s.template)}@{s.template_version} · {t(`${s.registered_by_name} 님이 사전등록`, `Preregistered by ${s.registered_by_name}`)} · {time(s.registered_at)}</div></div>
        <span className={`badge ${s.status === 'closed' ? 'b-idle' : s.complete ? 'b-ok' : 'b-run'}`}>
          {s.status === 'closed' ? t('종료', 'Closed') : s.complete ? t('계획만큼 완료', 'Planned runs done') : t('진행 중', 'Running')}</span>
      </div>
      <div className="stack" style={{ gap: 4 }}>
        <span><b>{t('질문', 'Question')}</b> {s.question}</span>
        <span><b>{t('가설', 'Hypothesis')}</b> {s.hypothesis}</span>
        {s.notes && <span className="small muted">{s.notes}</span>}
      </div>
      <div className="scroll"><table><thead><tr><th>{t('군', 'Arm')}</th><th>{t('바꾸는 값', 'Changes')}</th><th>{t('진행', 'Progress')}</th></tr></thead>
        <tbody>{s.arms.map((a) => <ArmBar key={a.name} a={a} />)}</tbody></table></div>
      <div className="small muted row" style={{ gap: 8 }}>
        <span>{t('고정한 값', 'Fixed for every arm')}: <span className="mono">{Object.entries(s.params).map(([k, v]) => `${k}=${JSON.stringify(v)}`).join(' ') || '–'}</span></span>
        <span>{t('등록 지문', 'Digest')} <span className="mono">{s.digest.slice(0, 12)}</span><Copy text={s.digest} label={t('복사', 'Copy')} /></span>
      </div>
      {err && <div className="alert">{err}</div>}
      {s.status === 'open' && !s.complete && me?.can.includes('submit') && (
        <form className="row" onSubmit={(e) => { e.preventDefault(); act(api.submit({ study: s.id, template: s.template, culture: culture || undefined })) }}>
          <select value={culture} onChange={(e) => setCulture(e.target.value)} aria-label={t('배양체', 'Culture')}>
            <option value="">{t('배양체 자동 선택', 'Pick a culture for me')}</option>
            {(cultures.data ?? []).filter((c) => c.status === 'active').map((c) => <option key={c.id} value={c.id}>{c.label}</option>)}
          </select>
          <button className="btn">{t('다음 실행 제출', 'Submit the next run')}</button>
          <span className="small muted">{t('군은 서버가 정합니다.', 'The server decides which arm it is.')}</span>
        </form>
      )}
      {full.data?.runs && full.data.runs.length > 0 && (
        <details><summary className="muted">{t(`실행 ${s.assigned}건`, `${s.assigned} runs`)}</summary>
          <div className="scroll"><table><thead><tr><th>{t('실행', 'Run')}</th><th>{t('군', 'Arm')}</th><th>{t('상태', 'State')}</th><th>{t('제출', 'Submitted')}</th></tr></thead>
            <tbody>{full.data.runs.map((r) => (
              <tr key={r.id}><td><Link to={`/jobs/${r.id}`} className="mono">{r.id.slice(0, 12)}</Link></td>
                <td>{r.arm}</td><td><StatusBadge s={r.state} /></td><td className="small">{time(r.created_at)}</td></tr>))}
            </tbody></table></div></details>
      )}
      {s.completed > 0 && (
        <div className="row small" style={{ gap: 8 }}>
          <span className="muted">{t('실행들을 한 표로 내려받기', 'The runs as one table')}:</span>
          <button className="btn sm ghost" onClick={() => download(api.studyLakeUrl(s.id, 'parquet'), `${s.id}-lake.zip`).catch((e: Error) => setErr(e.message))}>Parquet</button>
          <button className="btn sm ghost" onClick={() => download(api.studyLakeUrl(s.id, 'csv'), `${s.id}-lake.zip`).catch((e: Error) => setErr(e.message))}>CSV</button>
          <span className="muted">{t('실행·시행·채널 표와 등록 내용이 들어 있습니다.', 'Runs, trials and channels, with what was registered.')}</span>
        </div>)}
      {s.status === 'closed'
        ? <div className="note small">{t(`${s.closed_by_name} 님이 종료: ${s.close_note}`, `Closed by ${s.closed_by_name}: ${s.close_note}`)}</div>
        : mine && (closing
          ? <form className="row" onSubmit={(e) => { e.preventDefault(); act(api.closeStudy(s.id, note.trim())) }}>
              <input value={note} maxLength={500} onChange={(e) => setNote(e.target.value)} style={{ flex: 1 }}
                placeholder={t('종료하는 이유', 'Why it is closed')} aria-label={t('종료 사유', 'Reason for closing')} />
              <button className="btn danger sm" disabled={!note.trim()}>{t('종료', 'Close')}</button>
              <button type="button" className="btn sm ghost" onClick={() => setClosing(false)}>{t('취소', 'Cancel')}</button>
            </form>
          : <div><button className="btn sm ghost" onClick={() => setClosing(true)}>{t('연구 종료', 'Close this study')}</button></div>)}
    </section>
  )
}

const EMPTY_ARM = { name: '', params: '{}', planned_n: 10 }

/** Registering fixes the protocol, so the form asks for all of it at once and nothing can be edited later. */
function Register({ onDone }: { onDone: () => void }) {
  const templates = useApi(api.templates, [])
  const [f, setF] = useState({ title: '', question: '', hypothesis: '', template: 'stim_response', params: '{}', notes: '' })
  const [arms, setArms] = useState([{ ...EMPTY_ARM, name: 'control' }, { ...EMPTY_ARM, name: 'treatment' }])
  const [control, setControl] = useState('control')
  const [err, setErr] = useState<string | null>(null)
  const set = (k: keyof typeof f) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value })
  const setArm = (i: number, k: keyof typeof EMPTY_ARM, v: string | number) =>
    setArms(arms.map((a, j) => (i === j ? { ...a, [k]: v } : a)))

  async function save(e: React.FormEvent) {
    e.preventDefault()
    try {
      await api.registerStudy({
        title: f.title.trim(), question: f.question.trim(), hypothesis: f.hypothesis.trim(), template: f.template,
        params: JSON.parse(f.params || '{}'),
        arms: arms.map((a) => ({ name: a.name.trim(), params: JSON.parse(a.params || '{}'), planned_n: Number(a.planned_n) })),
        control: control || null, notes: f.notes.trim() || null,
      })
      onDone()
    } catch (e) {
      setErr(e instanceof SyntaxError ? t('파라미터는 JSON이어야 합니다.', 'Parameters have to be JSON.') : (e as Error).message)
    }
  }

  return (
    <form className="card stack" onSubmit={save}>
      <h2 style={{ margin: 0 }}>{t('연구 사전등록', 'Preregister a study')}</h2>
      <p className="small muted">{t('등록하면 프로토콜이 지문으로 고정되고, 이후에는 바뀌지 않습니다. 다른 프로토콜은 새 연구로 등록합니다.',
        'Registering fixes the protocol in a digest. Nothing changes afterwards; a different protocol is a new study.')}</p>
      <input required maxLength={120} value={f.title} onChange={set('title')} placeholder={t('제목', 'Title')} aria-label={t('제목', 'Title')} />
      <textarea required maxLength={2000} rows={2} value={f.question} onChange={set('question')} placeholder={t('무엇을 묻는가', 'The question')} aria-label={t('질문', 'Question')} />
      <textarea required maxLength={2000} rows={2} value={f.hypothesis} onChange={set('hypothesis')} placeholder={t('무엇을 예상하는가', 'The hypothesis')} aria-label={t('가설', 'Hypothesis')} />
      <div className="row">
        <select value={f.template} onChange={set('template')} aria-label={t('템플릿', 'Template')}>
          {(templates.data ?? []).map((tp) => <option key={tp.id} value={tp.id}>{templateName(tp.id)}</option>)}
        </select>
        <input value={f.params} onChange={set('params')} style={{ flex: 1 }} className="mono"
          placeholder={t('모든 군에 고정할 파라미터 (JSON)', 'Parameters fixed for every arm (JSON)')}
          aria-label={t('고정 파라미터', 'Fixed parameters')} />
      </div>
      <div className="scroll"><table><thead><tr><th>{t('군 이름', 'Arm')}</th><th>{t('이 군만 바꾸는 값 (JSON)', 'What this arm changes (JSON)')}</th><th>{t('계획 횟수', 'Planned runs')}</th><th>{t('대조군', 'Control')}</th></tr></thead>
        <tbody>{arms.map((a, i) => (
          <tr key={i}>
            <td><input required maxLength={40} value={a.name} onChange={(e) => setArm(i, 'name', e.target.value)} aria-label={t(`${i + 1}번째 군 이름`, `Arm ${i + 1} name`)} /></td>
            <td><input className="mono" value={a.params} onChange={(e) => setArm(i, 'params', e.target.value)} aria-label={t(`${i + 1}번째 군 파라미터`, `Arm ${i + 1} parameters`)} /></td>
            <td><input type="number" min={1} max={10000} value={a.planned_n} style={{ width: 90 }}
              onChange={(e) => setArm(i, 'planned_n', e.target.value)} aria-label={t(`${i + 1}번째 군 계획 횟수`, `Arm ${i + 1} planned runs`)} /></td>
            <td><input type="radio" name="control" checked={control === a.name} onChange={() => setControl(a.name)}
              aria-label={t(`${a.name || i + 1}을 대조군으로`, `${a.name || i + 1} is the control arm`)} /></td>
          </tr>))}
        </tbody></table></div>
      <div className="row">
        <button type="button" className="btn sm ghost" onClick={() => setArms([...arms, { ...EMPTY_ARM }])}>{t('군 추가', 'Add an arm')}</button>
        {arms.length > 2 && <button type="button" className="btn sm ghost" onClick={() => setArms(arms.slice(0, -1))}>{t('마지막 군 삭제', 'Remove the last arm')}</button>}
      </div>
      <textarea maxLength={4000} rows={2} value={f.notes} onChange={set('notes')} placeholder={t('메모 (선택)', 'Notes (optional)')} aria-label={t('메모', 'Notes')} />
      {err && <div className="alert">{err}</div>}
      <div className="row"><button className="btn">{t('사전등록', 'Register')}</button></div>
    </form>
  )
}

export function Studies() {
  const me = useMe()
  const studies = useApi(api.studies, [], 10000)
  const [adding, setAdding] = useState(false)
  const items = studies.data ?? []

  return (
    <>
      <div className="head">
        <div><h1>{t('연구', 'Studies')}</h1>
          <p className="muted">{t('질문과 가설, 프로토콜, 군별 계획 횟수를 실행 전에 등록합니다. 실행마다 어느 군인지는 서버가 정합니다.',
            'The question, the hypothesis, the protocol and how many runs each arm plans for, registered before the first run. The server decides which arm each run is.')}</p></div>
        {me?.can.includes('submit') && !adding && <button className="btn" onClick={() => setAdding(true)}>{t('연구 사전등록', 'Preregister a study')}</button>}
      </div>
      {studies.error && <div className="alert">{studies.error}</div>}
      {adding && <Register onDone={() => { setAdding(false); studies.reload() }} />}
      {items.length === 0 && !adding && <div className="card muted">{t('아직 등록된 연구가 없습니다.', 'No study has been registered yet.')}</div>}
      {items.map((s) => <StudyCard key={s.id} s={s} onChange={studies.reload} />)}
    </>
  )
}
