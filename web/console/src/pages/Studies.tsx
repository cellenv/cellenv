import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router'
import { api, download } from '../api/client'
import type { AnalysisNote, Study, StudyApprovalState } from '../api/types'
import { useApi } from '../api/useApi'
import { time } from '../app/format'
import { useMe } from '../app/Layout'
import { StatusBadge } from '../components/experiment/StatusBadge'
import { Copy } from '../components/Copy'
import { t, templateName, problem } from '../i18n'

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

/** A caveat in the reader's language. The server writes English, so the note's code carries the meaning
 *  and the English text is the fallback for a code this console does not know yet. */
function noteText(n: AnalysisNote, groupColumn: string): string {
  const v = n.values ?? {}
  const group = groupColumn === 'culture_id' ? '배양체' : groupColumn
  switch (n.code) {
    case 'one_group':
      return t(`모든 실행이 ${group} 하나에서 수행되었습니다. 이 결과는 해당 배양체에만 적용되며, 다른 배양체로 일반화할 수 없습니다.`,
               n.text)
    case 'no_group_recorded':
      return t(`${group} 기록이 있는 실행이 없어 배양체 항 없이 계산했습니다. 군 간 차이와 배양체 간 차이를 구분할 수 없습니다.`,
               n.text)
    case 'unrecorded_runs_dropped':
      return t(`${group} 기록이 없는 실행 ${v.runs}건을 제외했습니다. 배양체를 알 수 없는 실행은 기록이 있는 실행과 함께 분석할 수 없습니다.`,
               n.text)
    case 'runs_unfinished':
      return t(`완료되지 않은 실행 ${v.runs}건을 제외했습니다.`, n.text)
    case 'single_run_arm':
      return t(`${v.arms} 군은 실행이 1건뿐이어서 추정값이 측정 1회에만 근거합니다.`, n.text)
    case 'arms_confounded':
      return t(`군마다 배양체가 1개뿐이어서 추정값과 관계없이 군의 효과와 배양체의 효과를 구분할 수 없습니다.`, n.text)
    case 'no_spread':
      return t(`군 안의 모든 실행이 같은 값을 기록해 비교할 편차가 없습니다. 추정값은 유효하지만 신뢰구간과 p값은 계산하지 않았습니다.`,
               n.text)
    case 'group_spread_at_edge':
      return t(`배양체 간 편차가 탐색 범위의 한계에 도달했습니다. 비율은 정확한 수치가 아니라 큰 값이라는 의미로만 해석하세요.`, n.text)
    default:
      return n.text
  }
}

/** The fit, in the units of the response: each arm, then each difference from the control arm.
 *  Runs that share a culture are not counted as separate cultures, so the interval is the honest one. */
function Analysis({ id, control }: { id: string; control: string | null }) {
  const a = useApi(() => api.studyAnalysis(id), [id])
  if (a.error) return <div className="alert">{a.error}</div>
  if (!a.data) return <div className="small muted">{t('계산하는 중…', 'Fitting…')}</div>
  const f = a.data
  const num = (v: number | null) => (v === null ? '–' : Math.abs(v) >= 100 || v === 0 ? v.toFixed(1) : v.toPrecision(3))
  const ci = (lo: number | null, hi: number | null) => (lo === null || hi === null ? '–' : `[${num(lo)}, ${num(hi)}]`)
  return (
    <div className="stack" style={{ gap: 6 }}>
      <div className="small muted">
        {`${f.response} ~ ${f.fixed}${f.group_term ? ` + (1|${f.group})` : ''}`} ·{' '}
        {f.groups_recorded
          ? t(`실행 ${f.n}건, 배양체 ${f.groups}개`,
              `${f.n} runs on ${f.groups} ${f.groups === 1 ? 'culture' : 'cultures'}`)
          : t(`실행 ${f.n}건, 배양체 기록 없음`, `${f.n} runs, no culture recorded`)} ·{' '}
        {f.group_term
          ? t(`배양체 간 편차 ${num(f.sigma_u)}, 실행 간 ${num(f.sigma_e)} (ICC ${f.icc!.toFixed(2)})`,
              `between cultures ${num(f.sigma_u)}, within ${num(f.sigma_e)} (ICC ${f.icc!.toFixed(2)})`)
          : t(`배양체 간 편차 추정 안 함, 실행 간 ${num(f.sigma_e)}`,
              `between cultures not estimated, within ${num(f.sigma_e)}`)}
      </div>
      <div className="scroll"><table>
        <thead><tr><th>{t('군', 'Arm')}</th><th>{t('실행', 'Runs')}</th><th>{t('추정값', 'Estimate')}</th><th>{t('95% 구간', '95% CI')}</th></tr></thead>
        <tbody>{f.levels.map((l) => (
          <tr key={l}><td><b>{l}</b>{l === (control ?? f.reference) && <span className="small muted"> · {t('기준', 'reference')}</span>}</td>
            <td className="mono">{f.runs_per_level[l] ?? 0}</td>
            <td className="mono">{num(f.means[l][0])}</td>
            <td className="mono small">{ci(f.means[l][1], f.means[l][2])}</td></tr>))}
        </tbody></table></div>
      <div className="scroll"><table>
        <thead><tr><th>{t('차이', 'Difference')}</th><th>{t('추정값', 'Estimate')}</th><th>{t('95% 구간', '95% CI')}</th><th>p</th><th>{t('자유도', 'df')}</th></tr></thead>
        <tbody>{f.contrasts.map((c) => (
          <tr key={c.name}><td>{c.name}</td><td className="mono">{num(c.estimate)}</td>
            <td className="mono small">{ci(c.ci_low, c.ci_high)}</td>
            <td className="mono">{c.p === null ? '–' : c.p < 0.001 ? '<0.001' : c.p.toFixed(3)}</td>
            <td className="mono small">{c.df.toFixed(0)} · {c.basis === 'between' ? t('배양체 기준', 'by cultures') : t('실행 기준', 'by runs')}</td></tr>))}
        </tbody></table></div>
      {f.notes.map((n) => <div key={n.code + n.text} className="note small">{noteText(n, f.group)}</div>)}
      <div className="small muted">{t('탐색용 분석입니다. 논문용 분석을 대체하지 않습니다.',
        'For screening. It does not replace the analysis a paper needs.')}</div>
    </div>
  )
}

/** The approval a study runs under. Said plainly, because a reader's first question is whether it still
 *  covers the runs being submitted today. */
function Approval({ a }: { a: StudyApprovalState }) {
  const soon = a.days_left !== null && !a.expired && a.days_left <= 30
  const when = a.expires_on === null
    ? t(`${a.approved_on} 승인, 만료일 없음`, `approved ${a.approved_on}, no end date`)
    : a.expired
      ? t(`${a.expires_on} 만료, 새 실행을 제출할 수 없습니다`, `expired on ${a.expires_on}; no new runs are accepted`)
      : t(`${a.expires_on}까지 (${a.days_left}일 남음)`, `until ${a.expires_on} (${a.days_left} days left)`)
  // One sentence in one block: an alert that wraps its parts to the edges of the card reads as three
  // fragments joined by middots.
  return (
    <div className={a.expired ? 'alert small' : soon ? 'note small warn' : 'small muted'}>
      <div className="stack" style={{ gap: 2 }}>
        <span><b>{t('승인', 'Approval')}</b> {a.authority} · <span className="mono">{a.protocol_id}</span> · {when}</span>
        {a.scope_note && <span className="small">{a.scope_note}</span>}
      </div>
    </div>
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
  const act = (p: Promise<unknown>) => p.then(() => { setErr(null); setClosing(false); setNote(''); onChange() }, (e: Error) => setErr(problem(e)))

  return (
    <section className="card stack">
      <div className="row between">
        <div><h2 style={{ margin: 0 }}>{s.title}</h2>
          <div className="small muted">{templateName(s.template)}@{s.template_version} · {t(`${s.registered_by_name} 님이 사전등록`, `Preregistered by ${s.registered_by_name}`)} · {time(s.registered_at)}</div></div>
        <span className={`badge ${s.status === 'closed' ? 'b-idle' : s.complete ? 'b-ok' : 'b-run'}`}>
          {s.status === 'closed' ? t('종료', 'Closed') : s.complete ? t('계획 횟수 완료', 'Planned runs done') : t('진행 중', 'Running')}</span>
      </div>
      <div className="stack" style={{ gap: 4 }}>
        <span><b>{t('질문', 'Question')}</b> {s.question}</span>
        <span><b>{t('가설', 'Hypothesis')}</b> {s.hypothesis}</span>
        {s.notes && <span className="small muted">{s.notes}</span>}
      </div>
      {s.approval && <Approval a={s.approval} />}
      <div className="scroll"><table><thead><tr><th>{t('군', 'Arm')}</th><th>{t('변경 값', 'Changes')}</th><th>{t('진행', 'Progress')}</th></tr></thead>
        <tbody>{s.arms.map((a) => <ArmBar key={a.name} a={a} />)}</tbody></table></div>
      <div className="small muted row" style={{ gap: 8 }}>
        <span>{t('고정 값', 'Fixed for every arm')}: <span className="mono">{Object.entries(s.params).map(([k, v]) => `${k}=${JSON.stringify(v)}`).join(' ') || '–'}</span></span>
        {s.film && <span>{t('필름', 'Film')}: <span className="mono">{s.film.holes.map((h) => `${h.id} ${h.param} ${h.role} (${h.x_um}, ${h.y_um})`).join(' · ')}</span>
          {' '}<span className="muted">{t('채널 번호는 실행할 때 필름을 놓은 자리에서 정해집니다.', 'The channel numbers are decided by where a run lays the film.')}</span></span>}
        <span>{t('등록 해시', 'Fingerprint')} <span className="mono">{s.digest.slice(0, 12)}</span><Copy text={s.digest} label={t('복사', 'Copy')} /></span>
      </div>
      {err && <div className="alert">{err}</div>}
      {s.status === 'open' && !s.complete && me?.can.includes('submit') && s.approval?.expired && (
        <div className="small muted">{t('승인이 만료되어 새 실행을 제출할 수 없습니다. 갱신된 승인으로 새 연구를 등록하세요.',
          'No new run can be submitted under an approval that has run out: register the study that follows the renewal.')}</div>)}
      {/* A filmed study decides the holes and not the channel numbers, so a run under it has to say where
          the film sits. There is no array to lay it on here, so the run is written at the workbench, which
          has one, and this card sends the operator there with the study already loaded. */}
      {s.status === 'open' && !s.complete && !s.approval?.expired && me?.can.includes('submit') && s.film && (
        <div className="row">
          <Link className="btn" to={`/compose?study=${s.id}`}>{t('작업대에서 필름을 놓고 제출', 'Lay the film at the workbench')}</Link>
          <span className="small muted">{t('필름을 놓은 자리가 전극 번호를 정합니다. 군은 서버가 배정합니다.',
            'Where the film is laid decides the channel numbers. The server assigns the arm.')}</span>
        </div>
      )}
      {s.status === 'open' && !s.complete && !s.approval?.expired && me?.can.includes('submit') && !s.film && (
        <form className="row" onSubmit={(e) => { e.preventDefault(); act(api.submit({ study: s.id, template: s.template, culture: culture || undefined })) }}>
          <select value={culture} onChange={(e) => setCulture(e.target.value)} aria-label={t('배양체', 'Culture')}>
            <option value="">{t('배양체 자동 선택', 'Pick automatically')}</option>
            {(cultures.data ?? []).filter((c) => c.status === 'active').map((c) => <option key={c.id} value={c.id}>{c.label}</option>)}
          </select>
          <button className="btn">{t('다음 실행 제출', 'Submit the next run')}</button>
          <span className="small muted">{t('군은 서버가 배정합니다.', 'The server assigns the arm.')}</span>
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
          <span className="muted">{t('전체 실행 표 다운로드', 'Download all runs as a table')}:</span>
          <button className="btn sm ghost" onClick={() => download(api.studyLakeUrl(s.id, 'parquet'), `${s.id}-lake.zip`).catch((e: Error) => setErr(problem(e)))}>Parquet</button>
          <button className="btn sm ghost" onClick={() => download(api.studyLakeUrl(s.id, 'csv'), `${s.id}-lake.zip`).catch((e: Error) => setErr(problem(e)))}>CSV</button>
          <span className="muted">{t('실행·반복·채널 표와 등록 내용이 포함됩니다.', 'Includes runs, trials, channels and the registration.')}</span>
        </div>)}
      {s.completed > 1 && (
        <details><summary className="muted">{t('군 간 차이 보기', 'Compare the arms')}</summary>
          <Analysis id={s.id} control={s.control} /></details>)}
      {s.status === 'closed'
        ? <div className="note small">{t(`${s.closed_by_name} 님이 종료: ${s.close_note}`, `Closed by ${s.closed_by_name}: ${s.close_note}`)}</div>
        : mine && (closing
          ? <form className="row" onSubmit={(e) => { e.preventDefault(); act(api.closeStudy(s.id, note.trim())) }}>
              <input value={note} maxLength={500} onChange={(e) => setNote(e.target.value)} style={{ flex: 1 }}
                placeholder={t('종료 사유', 'Reason for closing')} aria-label={t('종료 사유', 'Reason for closing')} />
              <button className="btn danger sm" disabled={!note.trim()}>{t('종료', 'Close')}</button>
              <button type="button" className="btn sm ghost" onClick={() => setClosing(false)}>{t('취소', 'Cancel')}</button>
            </form>
          : <div><button className="btn sm ghost" onClick={() => setClosing(true)}>{t('연구 종료', 'Close this study')}</button></div>)}
    </section>
  )
}

const EMPTY_ARM = { name: '', params: '{}', planned_n: 10 }
const EMPTY_HOLE = { id: '', param: '', role: 'stim' as string, x_um: '0', y_um: '0' }

/** A channel parameter of a template, and whether it is stimulated or listened to. */
type Chan = { param: string; role: 'stim' | 'observe' }

/** The holes a study fixes, with no array under them.
 *
 *  A study registers a film rather than channel numbers so the same plan runs on an array numbered
 *  differently, and that is exactly why nothing here is laid on a device: the numbers are decided when a
 *  run says where the film sits. So this asks only for the holes -- what each one fills and where it sits
 *  in micrometres -- and the picture belongs on the workbench, where there is an array to draw it against.
 */
function HoleTable({ holes, setHoles, params }:
  { holes: typeof EMPTY_HOLE[]; setHoles: (h: typeof EMPTY_HOLE[]) => void; params: Chan[] }) {
  const set = (i: number, k: keyof typeof EMPTY_HOLE, v: string) =>
    setHoles(holes.map((h, j) => (i === j ? { ...h, [k]: v } : h)))
  // What a parameter is for is the template's own answer, so picking the parameter answers it: a hole in
  // `sense_channels` is a hole that listens, and one left saying "stimulate" is a registration that every
  // run under it would refuse. The field stays, because a template may not say.
  const pick = (i: number, param: string) => {
    const role = params.find((c) => c.param === param)?.role
    setHoles(holes.map((h, j) => (i === j ? { ...h, param, role: role ?? h.role } : h)))
  }
  // Names are the film's own, and a name that is already taken is refused at registration. Removing the
  // second of three holes and adding one must not call it `h2` again.
  const nextId = () => {
    const taken = new Set(holes.map((h) => h.id))
    for (let n = holes.length + 1; ; n++) if (!taken.has(`h${n}`)) return `h${n}`
  }
  return (
    <fieldset className="stack" style={{ gap: 6, minWidth: 0 }}>
      <legend className="small muted">{t('필름 (선택) — 채널 번호 대신 구멍을 등록합니다',
        'A film (optional) — registers holes instead of channel numbers')}</legend>
      <p className="small muted">{t('구멍을 등록하면 채널 번호는 실행할 때 필름을 놓은 자리에서 정해집니다. 배열이 다른 장비에서도 같은 등록으로 돌아갑니다.',
        'With holes registered, the channel numbers are decided by where a run lays the film. The same registration runs on a device whose array is numbered differently.')}</p>
      {holes.length > 0 && (
        <div className="scroll"><table><thead><tr>
          <th>{t('구멍', 'Hole')}</th><th>{t('채우는 값', 'Fills')}</th><th>{t('용도', 'For')}</th>
          <th>x (µm)</th><th>y (µm)</th><th /></tr></thead>
          <tbody>{holes.map((h, i) => (
            <tr key={i}>
              <td><input required maxLength={40} value={h.id} onChange={(e) => set(i, 'id', e.target.value)}
                aria-label={t(`${i + 1}번째 구멍 이름`, `Hole ${i + 1} name`)} style={{ width: 90 }} /></td>
              <td><select required value={h.param} onChange={(e) => pick(i, e.target.value)}
                aria-label={t(`${i + 1}번째 구멍이 채우는 값`, `What hole ${i + 1} fills`)}>
                <option value="">{t('고르세요', 'Pick one')}</option>
                {params.map((c) => <option key={c.param} value={c.param}>{c.param}</option>)}
              </select></td>
              <td><select value={h.role} onChange={(e) => set(i, 'role', e.target.value)}
                aria-label={t(`${i + 1}번째 구멍 용도`, `What hole ${i + 1} is for`)}>
                <option value="stim">{t('자극', 'Stimulate')}</option>
                <option value="observe">{t('관찰', 'Observe')}</option>
              </select></td>
              <td><input required type="number" step="any" value={h.x_um} style={{ width: 90 }} className="mono"
                onChange={(e) => set(i, 'x_um', e.target.value)} aria-label={t(`${i + 1}번째 구멍 x`, `Hole ${i + 1} x`)} /></td>
              <td><input required type="number" step="any" value={h.y_um} style={{ width: 90 }} className="mono"
                onChange={(e) => set(i, 'y_um', e.target.value)} aria-label={t(`${i + 1}번째 구멍 y`, `Hole ${i + 1} y`)} /></td>
              <td><button type="button" className="btn sm ghost" onClick={() => setHoles(holes.filter((_, j) => j !== i))}>
                {t('삭제', 'Remove')}</button></td>
            </tr>))}
          </tbody></table></div>
      )}
      <div className="row"><button type="button" className="btn sm ghost"
        onClick={() => setHoles([...holes, { ...EMPTY_HOLE, id: nextId(), param: params[0]?.param ?? '',
                                             role: params[0]?.role ?? 'stim' }])}>
        {t('구멍 추가', 'Add a hole')}</button></div>
    </fieldset>
  )
}

/** Registering fixes the protocol, so the form asks for all of it at once and nothing can be edited later. */
function Register({ onDone }: { onDone: () => void }) {
  const templates = useApi(api.templates, [])
  const [f, setF] = useState({ title: '', question: '', hypothesis: '', template: 'stim_response', params: '{}', notes: '' })
  const [ap, setAp] = useState({ authority: '', protocol_id: '', approved_on: '', expires_on: '', scope_note: '' })
  const setA = (k: keyof typeof ap) => (e: { target: { value: string } }) => setAp({ ...ap, [k]: e.target.value })
  const anyApproval = Object.values(ap).some((v) => v.trim() !== '')
  const [arms, setArms] = useState([{ ...EMPTY_ARM, name: 'control' }, { ...EMPTY_ARM, name: 'treatment' }])
  const [holes, setHoles] = useState<typeof EMPTY_HOLE[]>([])
  const chanParams = useMemo<Chan[]>(
    () => ((templates.data ?? []).find((tp) => tp.id === f.template)?.channel_params ?? [])
      .map((c) => ({ param: c.param, role: c.role })),
    [templates.data, f.template])
  // A film names the template's channel parameters, so holes left over from another template would fill
  // parameters it does not have. Picking a template starts the film again rather than carrying one over.
  useEffect(() => { setHoles([]) }, [f.template])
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
        film: holes.length
          ? { holes: holes.map((h) => ({ id: h.id.trim(), param: h.param, role: h.role,
                                         x_um: Number(h.x_um), y_um: Number(h.y_um) })) }
          : null,
        // Anything filled in means the study has an approval. Dropping it because one box is empty would
        // register a study that silently has none, and nothing in a study can be changed afterwards.
        approval: anyApproval
          ? { authority: ap.authority.trim(), protocol_id: ap.protocol_id.trim(), approved_on: ap.approved_on,
              expires_on: ap.expires_on || null, scope_note: ap.scope_note.trim() || null }
          : null,
      })
      onDone()
    } catch (e) {
      setErr(e instanceof SyntaxError ? t('파라미터는 JSON 형식으로 입력하세요.', 'Parameters must be valid JSON.') : problem(e))
    }
  }

  return (
    <form className="card stack" onSubmit={save}>
      <h2 style={{ margin: 0 }}>{t('연구 사전등록', 'Preregister a study')}</h2>
      <p className="small muted">{t('등록한 프로토콜은 해시로 고정되며 변경할 수 없습니다. 다른 프로토콜은 새 연구로 등록하세요.',
        'Registering fixes the protocol in a digest. Nothing changes afterwards; a different protocol is a new study.')}</p>
      <input required maxLength={120} value={f.title} onChange={set('title')} placeholder={t('제목', 'Title')} aria-label={t('제목', 'Title')} />
      <textarea required maxLength={2000} rows={2} value={f.question} onChange={set('question')} placeholder={t('연구 질문', 'The question')} aria-label={t('질문', 'Question')} />
      <textarea required maxLength={2000} rows={2} value={f.hypothesis} onChange={set('hypothesis')} placeholder={t('예상 결과', 'The hypothesis')} aria-label={t('가설', 'Hypothesis')} />
      <div className="row">
        <select value={f.template} onChange={set('template')} aria-label={t('템플릿', 'Template')}>
          {(templates.data ?? []).map((tp) => <option key={tp.id} value={tp.id}>{templateName(tp.id)}</option>)}
        </select>
        <input value={f.params} onChange={set('params')} style={{ flex: 1 }} className="mono"
          placeholder={t('모든 군에 고정할 파라미터 (JSON)', 'Parameters fixed for every arm (JSON)')}
          aria-label={t('고정 파라미터', 'Fixed parameters')} />
      </div>
      <div className="scroll"><table><thead><tr><th>{t('군 이름', 'Arm')}</th><th>{t('군별 변경 값 (JSON)', 'Values changed in this arm (JSON)')}</th><th>{t('계획 횟수', 'Planned runs')}</th><th>{t('대조군', 'Control')}</th></tr></thead>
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
      <HoleTable holes={holes} setHoles={setHoles} params={chanParams} />
      <div className="row">
        <button type="button" className="btn sm ghost" onClick={() => setArms([...arms, { ...EMPTY_ARM }])}>{t('군 추가', 'Add an arm')}</button>
        {arms.length > 2 && <button type="button" className="btn sm ghost" onClick={() => setArms(arms.slice(0, -1))}>{t('마지막 군 삭제', 'Remove the last arm')}</button>}
      </div>
      <fieldset className="stack" style={{ gap: 6 }}>
        <legend className="small muted">{t('윤리 승인 (IRB) — 등록 해시에 포함됩니다', 'Ethics approval (IRB) — included in the fingerprint')}</legend>
        <div className="row">
          <input maxLength={120} value={ap.authority} onChange={setA('authority')} style={{ flex: 1 }} required={anyApproval}
            placeholder={t('승인 기관', 'The board')} aria-label={t('승인 기관', 'Approving board')} />
          <input maxLength={64} value={ap.protocol_id} onChange={setA('protocol_id')} className="mono" required={anyApproval}
            placeholder={t('승인 번호', 'Approval number')} aria-label={t('승인 번호', 'Approval number')} />
        </div>
        <div className="row">
          <label className="small muted row" style={{ gap: 6 }}>{t('승인일', 'Approved on')}
            <input type="date" value={ap.approved_on} onChange={setA('approved_on')} required={anyApproval}
              aria-label={t('승인일', 'Approved on')} /></label>
          <label className="small muted row" style={{ gap: 6 }}>{t('만료일 (없으면 비워 두세요)', 'Expires on (leave empty if it does not)')}
            <input type="date" value={ap.expires_on} onChange={setA('expires_on')} aria-label={t('만료일', 'Expires on')} /></label>
        </div>
        <input maxLength={500} value={ap.scope_note} onChange={setA('scope_note')}
          placeholder={t('승인 범위 (선택)', 'What it covers (optional)')} aria-label={t('승인 범위', 'Scope of the approval')} />
      </fieldset>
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
        <div><h1 className="in-bar">{t('연구', 'Studies')}</h1>
          <p className="muted">{t('실행 전에 질문, 가설, 프로토콜, 군별 계획 횟수를 등록합니다. 실행별 군 배정은 서버가 수행합니다.',
            'The question, the hypothesis, the protocol and how many runs each arm plans for, registered before the first run. The server decides which arm each run is.')}</p></div>
        {me?.can.includes('submit') && !adding && <button className="btn" onClick={() => setAdding(true)}>{t('연구 사전등록', 'Preregister a study')}</button>}
      </div>
      {studies.error && <div className="alert">{studies.error}</div>}
      {adding && <Register onDone={() => { setAdding(false); studies.reload() }} />}
      {items.length === 0 && !adding && <div className="card muted">{t('등록된 연구가 없습니다.', 'No study has been registered yet.')}</div>}
      {items.map((s) => <StudyCard key={s.id} s={s} onChange={studies.reload} />)}
    </>
  )
}
