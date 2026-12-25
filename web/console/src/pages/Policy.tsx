import { useState } from 'react'
import { api } from '../api/client'
import type { PolicyDiff } from '../api/types'
import { useApi } from '../api/useApi'
import { LIMIT_UNIT, num, short, time } from '../app/format'
import { useMe } from '../app/Layout'
import { StatusBadge } from '../components/experiment/StatusBadge'
import { PolicyStackView } from '../components/safety/PolicyStackView'
import { ITEM, t, templateName } from '../i18n'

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
  const act = (f: typeof api.approve) => f(id, note).then(onDone, (e: Error) => setErr(e.message))
  return (
    <section className="card stack" style={{ borderColor: '#B9CBEF' }}>
      <div className="row between"><h2 style={{ margin: 0 }}>{scopeName(d.policy.scope)} {d.policy.version}</h2><StatusBadge s="pending" /></div>
      <div className="small">{t(`${d.policy.proposer_name} 님이 제안`, `Proposed by ${d.policy.proposer_name}`)} · {time(d.policy.created_at)} · {t('이유', 'reason')}: {d.policy.reason}</div>
      <table><thead><tr><th>{t('항목', 'Limit')}</th><th>{t('지금', 'Now')}</th><th>{t('바꿀 값', 'Proposed')}</th></tr></thead>
        <tbody>{d.changes.map((c) => <tr key={c.field}><td>{ITEM[c.field] ?? c.field} {LIMIT_UNIT[c.field] && <span className="small muted">({LIMIT_UNIT[c.field]})</span>}</td><td>{num(c.before)}</td><td><b>{num(c.after)}</b></td></tr>)}</tbody></table>
      <div className="small muted">{t(`승인하면 그 뒤에 제출하는 실험부터 적용됩니다. 대기 중인 실행 ${d.queued_jobs}건은 제출 당시의 정책을 따릅니다.`, `Runs already queued (${d.queued_jobs}) keep the policy they were submitted with. The new policy applies to submissions after approval.`)}</div>
      {err && <div className="alert">{err}</div>}
      {own && <div className="note">{t('본인이 제안한 변경은 다른 사람이 승인해야 합니다.', 'You cannot approve your own proposal (two-person rule).')}</div>}
      {mayApprove ? (
        <div className="row">
          <input placeholder={t('메모 (선택)', 'Note (optional)')} value={note} onChange={(e) => setNote(e.target.value)} style={{ flex: 1 }} />
          <button className="btn danger" onClick={() => act(api.reject)}>{t('반려', 'Reject')}</button>
          <button className="btn" onClick={() => act(api.approve)}>{t('승인', 'Approve')}</button>
        </div>) : !own && <div className="small muted">{t('승인자나 관리자가 결정합니다.', 'An approver or admin decides.')}</div>}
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
    try { await api.propose(scope, draft!, why); setDraft(null); setAdding(false); setScope('lab'); setWhy(''); setErr(null); pol.reload() } catch (e) { setErr((e as Error).message) }
  }

  return (
    <>
      <div className="head"><div><h1>{t('안전 정책', 'Safety policy')}</h1>
        <p className="muted">{t('장비, 연구실, 프로젝트, 템플릿의 한도 가운데 가장 엄격한 값이 적용됩니다. 한도를 바꾸려면 변경을 제안하고 다른 사람의 승인을 받아야 합니다.', 'Device, lab, project and template limits stack and the strictest value wins. To change one, propose it; it applies once someone else approves it.')}</p></div></div>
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
              <select aria-label={t('바꿀 정책', 'Policy to change')} value={adding ? 'new' : scope} onChange={(e) => { setAdding(e.target.value === 'new'); setScope(e.target.value === 'new' ? 'project:' : e.target.value) }}>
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
              <label className="field">{t('이유', 'Reason')}<input value={why} onChange={(e) => setWhy(e.target.value)} placeholder={t('바꾸는 이유 (승인자에게 보입니다)', 'Why (the approver sees this)')} /></label>
              {err && <div className="alert">{err}</div>}
              <div className="row"><button className="btn ghost" onClick={() => setDraft(null)}>{t('취소', 'Cancel')}</button>
                <button className="btn" disabled={!why} onClick={propose}>{t('승인 요청', 'Request approval')}</button></div>
            </>)}
        </section>
        <section className="card">
          <h2>{t('변경 기록', 'History')}</h2>
          <div className="scroll"><table><thead><tr><th>{t('범위', 'Scope')}</th><th>{t('버전', 'Version')}</th><th>{t('상태', 'Status')}</th><th>{t('제안한 사람', 'Proposed by')}</th><th>{t('결정한 사람', 'Decided by')}</th><th>{t('이유', 'Reason')}</th><th>{t('지문', 'Fingerprint')}</th></tr></thead>
            <tbody>{pol.data?.items.map((p) => (
              <tr key={p.id}><td className="nowrap">{scopeName(p.scope)}</td><td className="nowrap">{p.version}</td><td><StatusBadge s={p.status} /></td>
                <td className="small nowrap">{p.proposer_name}</td><td className="small nowrap">{p.decider_name ?? '—'}</td><td className="small" style={{ minWidth: 110 }}>{p.reason}</td>
                <td className="mono">{short(p.digest)}</td></tr>))}</tbody></table></div>
        </section>
    </>
  )
}
