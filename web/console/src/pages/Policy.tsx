import { useState } from 'react'
import { api } from '../api/client'
import type { PolicyDiff } from '../api/types'
import { useApi } from '../api/useApi'
import { LIMIT_UNIT, num, short, time } from '../app/format'
import { useMe } from '../app/Layout'
import { StatusBadge } from '../components/experiment/StatusBadge'
import { PolicyStackView } from '../components/safety/PolicyStackView'
import { ITEM, t, templateName, problem } from '../i18n'

const scopeName = (s: string) => s === 'lab' ? t('연구실 정책', 'Lab policy') : t(`${s.replace('project:', '')} 프로젝트 정책`, `Project policy ${s.replace('project:', '')}`)
const EDITABLE = ['max_amplitude_ua', 'max_width_us', 'max_pulses_per_channel_per_s', 'max_channels_per_stim',
  'max_charge_per_run_nc', 'max_charge_per_culture_day_nc', 'blocked_channels']

function Pending({ id, onDone }: { id: string; onDone: () => void }) {
  const me = useMe()
  const { data: d } = useApi<PolicyDiff>(() => api.policy(id), [id])
  const [note, setNote] = useState('')
  const [err, setErr] = useState<string | null>(null)
  if (!d) return null
  const own = me?.id === d.policy.proposed_by
  const mayApprove = me?.can.includes('policy.approve') && !own
  const act = (f: typeof api.approve) => f(id, note).then(onDone, (e: Error) => setErr(problem(e)))
  return (
    <section className="card stack" style={{ borderColor: '#B9CBEF' }}>
      <div className="row between"><h2 style={{ margin: 0 }}>{scopeName(d.policy.scope)} {d.policy.version}</h2><StatusBadge s="pending" /></div>
      <div className="small">{t(`${d.policy.proposer_name} 님이 제안`, `Proposed by ${d.policy.proposer_name}`)} · {time(d.policy.created_at)} · {t('사유', 'reason')}: {d.policy.reason}</div>
      <table><thead><tr><th>{t('항목', 'Limit')}</th><th>{t('현재', 'Current')}</th><th>{t('변경 값', 'Proposed')}</th></tr></thead>
        <tbody>{d.changes.map((c) => <tr key={c.field}><td>{ITEM[c.field] ?? c.field} {LIMIT_UNIT[c.field] && <span className="small muted">({LIMIT_UNIT[c.field]})</span>}</td><td>{num(c.before)}</td><td><b>{num(c.after)}</b></td></tr>)}</tbody></table>
      <div className="small muted">{t(`승인 이후 제출하는 실험부터 적용됩니다. 대기 중인 실행 ${d.queued_jobs}건에는 제출 시점의 정책이 적용됩니다.`, `Runs already queued (${d.queued_jobs}) keep the policy they were submitted with. The new policy applies to submissions after approval.`)}</div>
      {err && <div className="alert">{err}</div>}
      {own && <div className="note">{t('본인이 제안한 변경은 직접 승인할 수 없습니다.', 'You cannot approve your own proposal (two-person rule).')}</div>}
      {mayApprove ? (
        <div className="row">
          <input placeholder={t('메모 (선택)', 'Note (optional)')} value={note} onChange={(e) => setNote(e.target.value)} style={{ flex: 1 }} />
          <button className="btn danger" onClick={() => act(api.reject)}>{t('반려', 'Reject')}</button>
          <button className="btn" onClick={() => act(api.approve)}>{t('승인', 'Approve')}</button>
        </div>) : !own && <div className="small muted">{t('승인자 또는 관리자가 결정합니다.', 'An approver or admin decides.')}</div>}
    </section>
  )
}

export function Policy() {
  const me = useMe()
  const devices = useApi(api.devices, [])
  const templates = useApi(api.templates, [])
  const pol = useApi(() => api.policies(), [])
  const [device, setDevice] = useState('sim-01')
  const [project, setProject] = useState('')
  const [template, setTemplate] = useState('')
  const stack = useApi(() => api.stack({ device, project, template }), [device, project, template, pol.data])
  const [scope, setScope] = useState('lab')
  const [adding, setAdding] = useState(false)
  const [draft, setDraft] = useState<Record<string, unknown> | null>(null)
  const [why, setWhy] = useState('')
  const [err, setErr] = useState<string | null>(null)
  const pending = pol.data?.items.filter((p) => p.status === 'pending') ?? []

  function startDraft() {
    const base = scope === 'lab' ? pol.data?.active_lab?.body
      : pol.data?.items.find((p) => p.scope === scope && p.status === 'approved')?.body ?? pol.data?.active_lab?.body
    setDraft({ ...(base ?? {}) })
  }
  async function propose() {
    try { await api.propose(scope, draft!, why); setDraft(null); setAdding(false); setScope('lab'); setWhy(''); setErr(null); pol.reload() } catch (e) { setErr(problem(e)) }
  }

  return (
    <>
      <div className="head"><div><h1 className="in-bar">{t('안전 정책', 'Safety policy')}</h1>
        <p className="muted">{t('장비, 연구실, 프로젝트, 템플릿의 한도 중 가장 엄격한 값을 적용합니다. 한도를 변경하려면 제안 후 다른 사용자의 승인이 필요합니다.', 'Device, lab, project and template limits stack and the strictest value wins. To change one, propose it; it applies once someone else approves it.')}</p></div></div>
      <section className="card" aria-label={t('검사 순서', 'Order of the checks')}>
        <h2>{t('3단계 안전 검사', 'Checked three times')}</h2>
        <ol className="checks3">
          <li><b>{t('제출 검사', 'On submission')}</b>{t('서버가 전체 자극 계획을 검사합니다. 한도를 초과하면 대기열에 등록되지 않습니다.', 'The server checks the whole stimulation plan. A run over a limit never joins the queue.')}</li>
          <li><b>{t('장비 검사', 'At the device')}</b>{t('장비 한도를 함께 적용해 다시 검사합니다. 서버는 장비 한도를 완화할 수 없습니다.', 'Checked again with the limits of the device, which the server cannot loosen.')}</li>
          <li><b>{t('펄스별 검사', 'Every pulse')}</b>{t('실행 중 모든 펄스를 검사합니다. 거부된 펄스는 장비에 전달되지 않습니다.', 'Every pulse is checked during the run. A denied one is not delivered.')}</li>
        </ol>
      </section>
      {pending.map((p) => <Pending key={p.id} id={p.id} onDone={pol.reload} />)}
      <section className="card stack">
        <div className="row between">
          <h2 style={{ margin: 0 }}>{t('적용 중인 한도', 'Limits in force')}</h2>
          <div className="row">
            <select aria-label={t('장비', 'Device')} value={device} onChange={(e) => setDevice(e.target.value)}>{devices.data?.map((d) => <option key={d.id}>{d.name}</option>)}</select>
            <select aria-label={t('프로젝트', 'Project')} value={project} onChange={(e) => setProject(e.target.value)}><option value="">{t('프로젝트 없음', 'No project')}</option>
              {pol.data?.projects.map((p) => <option key={p}>{p}</option>)}</select>
            <select aria-label={t('템플릿', 'Template')} value={template} onChange={(e) => setTemplate(e.target.value)}><option value="">{t('템플릿 없음', 'No template')}</option>
              {templates.data?.map((t) => <option key={t.id} value={t.id}>{templateName(t.id)}</option>)}</select>
          </div>
        </div>
        {stack.data && <PolicyStackView stack={stack.data} />}
        {stack.error && <div className="alert">{stack.error}</div>}
      </section>
        <section className="card stack">
          <h2 style={{ margin: 0 }}>{t('변경 제안', 'Propose a change')}</h2>
          {!me?.can.includes('policy.propose') ? <div className="small muted">{t('정책 변경을 제안할 권한이 없습니다.', 'You cannot propose changes.')}</div> : !draft ? (
            <div className="row">
              <select aria-label={t('변경할 정책', 'Policy to change')} value={adding ? 'new' : scope} onChange={(e) => { setAdding(e.target.value === 'new'); setScope(e.target.value === 'new' ? 'project:' : e.target.value) }}>
                <option value="lab">{t('연구실 정책', 'Lab policy')}</option>
                {pol.data?.projects.map((p) => <option key={p} value={`project:${p}`}>{scopeName(`project:${p}`)}</option>)}
                <option value="new">{t('새 프로젝트 정책…', 'New project policy…')}</option>
              </select>
              {adding && <input autoFocus aria-label={t('프로젝트 이름', 'Project name')} placeholder={t('프로젝트 이름', 'Project name')} value={scope.slice(8)} onChange={(e) => setScope(`project:${e.target.value.trim()}`)} />}
              <button className="btn" disabled={scope === 'project:'} onClick={startDraft}>{t('현재 값에서 시작', 'Start from current values')}</button>
            </div>) : (
            <>
              <div className="small muted">{scopeName(scope)}</div>
              <div className="form">{EDITABLE.map((k) => (
                <label key={k} className="field"><span>{ITEM[k]} {LIMIT_UNIT[k] && <span className="small muted">({LIMIT_UNIT[k]})</span>}</span>
                  <input value={Array.isArray(draft[k]) ? (draft[k] as number[]).join(',') : String(draft[k] ?? '')}
                         onChange={(e) => setDraft({ ...draft, [k]: k === 'blocked_channels'
                           ? e.target.value.split(',').map((x) => x.trim()).filter(Boolean).map(Number)
                           : e.target.value === '' ? null : Number(e.target.value) })} /></label>))}</div>
              <label className="field">{t('사유', 'Reason')}<input value={why} onChange={(e) => setWhy(e.target.value)} placeholder={t('변경 사유 (승인자에게 표시)', 'Why (the approver sees this)')} /></label>
              {err && <div className="alert">{err}</div>}
              <div className="row"><button className="btn ghost" onClick={() => setDraft(null)}>{t('취소', 'Cancel')}</button>
                <button className="btn" disabled={!why} onClick={propose}>{t('승인 요청', 'Request approval')}</button></div>
            </>)}
        </section>
        <section className="card">
          <h2>{t('변경 기록', 'History')}</h2>
          <div className="scroll"><table><thead><tr><th>{t('범위', 'Scope')}</th><th>{t('버전', 'Version')}</th><th>{t('상태', 'Status')}</th><th>{t('제안자', 'Proposed by')}</th><th>{t('결정자', 'Decided by')}</th><th>{t('사유', 'Reason')}</th><th>{t('해시', 'Fingerprint')}</th></tr></thead>
            <tbody>{pol.data?.items.map((p) => (
              <tr key={p.id}><td className="nowrap">{scopeName(p.scope)}</td><td className="nowrap">{p.version}</td><td><StatusBadge s={p.status} /></td>
                <td className="small nowrap">{p.proposer_name}</td><td className="small nowrap">{p.decider_name ?? '—'}</td><td className="small" style={{ minWidth: 110 }}>{p.reason}</td>
                <td className="mono">{short(p.digest)}</td></tr>))}</tbody></table></div>
        </section>
    </>
  )
}
