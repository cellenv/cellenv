import { useState } from 'react'
import { api } from '../api/client'
import type { PolicyDiff } from '../api/types'
import { useApi } from '../api/useApi'
import { num, short, time } from '../app/format'
import { useMe } from '../app/Layout'
import { StatusBadge } from '../components/experiment/StatusBadge'
import { PolicyStackView } from '../components/safety/PolicyStackView'
import { ITEM } from '../i18n/ko'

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
      <div className="row between"><h2 style={{ margin: 0 }}>승인 대기: {d.policy.name} {d.policy.version}</h2><StatusBadge s="pending" /></div>
      <div className="small">제안 {d.policy.proposer_name} · {time(d.policy.created_at)} · 사유: {d.policy.reason}</div>
      <table><thead><tr><th>항목</th><th>지금</th><th>바뀔 값</th></tr></thead>
        <tbody>{d.changes.map((c) => <tr key={c.field}><td>{ITEM[c.field] ?? c.field}</td><td>{num(c.before)}</td><td><b>{num(c.after)}</b></td></tr>)}</tbody></table>
      <div className="small muted">영향: 대기 중인 작업 {d.queued_jobs}건은 제출 때 정책으로 실행됩니다. 새 정책은 승인 뒤 제출부터 적용됩니다.</div>
      {err && <div className="alert">{err}</div>}
      {own && <div className="note">제안자 본인은 승인할 수 없습니다 (2인 확인).</div>}
      {mayApprove ? (
        <div className="row">
          <input placeholder="메모 (선택)" value={note} onChange={(e) => setNote(e.target.value)} style={{ flex: 1 }} />
          <button className="btn danger" onClick={() => act(api.reject)}>반려</button>
          <button className="btn" onClick={() => act(api.approve)}>승인</button>
        </div>) : !own && <div className="small muted">승인 권한(승인자·관리자)이 있는 사람이 결정합니다.</div>}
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
    try { await api.propose(scope, draft!, why); setDraft(null); setWhy(''); setErr(null); pol.reload() } catch (e) { setErr((e as Error).message) }
  }

  return (
    <>
      <div className="head"><div><h1>안전 정책</h1>
        <p className="muted">장비 · 연구실 · 프로젝트 · 템플릿 한도가 겹치면 가장 엄격한 값이 적용됩니다. 바꾸려면 제안하고, 다른 사람이 승인해야 적용됩니다.</p></div></div>
      {pending.map((p) => <Pending key={p.id} id={p.id} onDone={pol.reload} />)}
      <section className="card stack">
        <div className="row between">
          <h2 style={{ margin: 0 }}>적용 결과</h2>
          <div className="row">
            <select value={device} onChange={(e) => setDevice(e.target.value)}>{devices.data?.map((d) => <option key={d.id}>{d.name}</option>)}</select>
            <select value={project} onChange={(e) => setProject(e.target.value)}><option value="">프로젝트 없음</option>
              {pol.data?.projects.map((p) => <option key={p}>{p}</option>)}</select>
            <select value={template} onChange={(e) => setTemplate(e.target.value)}><option value="">템플릿 없음</option>
              {templates.data?.map((t) => <option key={t.id}>{t.id}</option>)}</select>
          </div>
        </div>
        {stack.data && <PolicyStackView stack={stack.data} />}
        {stack.error && <div className="alert">{stack.error}</div>}
      </section>
      <div className="cols">
        <section className="card stack">
          <h2 style={{ margin: 0 }}>변경 제안</h2>
          {!me?.can.includes('policy.propose') ? <div className="small muted">제안 권한이 없습니다.</div> : !draft ? (
            <div className="row">
              <select value={scope} onChange={(e) => setScope(e.target.value)}>
                <option value="lab">연구실 정책</option>
                {pol.data?.projects.map((p) => <option key={p} value={`project:${p}`}>프로젝트 {p}</option>)}
              </select>
              <input placeholder="새 프로젝트 이름" onKeyDown={(e) => { if (e.key === 'Enter') setScope(`project:${(e.target as HTMLInputElement).value}`) }} />
              <button className="btn" onClick={startDraft}>지금 값에서 시작</button>
            </div>) : (
            <>
              <div className="small muted">{scope === 'lab' ? '연구실 정책' : scope}</div>
              <div className="form">{EDITABLE.map((k) => (
                <label key={k} className="field">{ITEM[k]}
                  <input value={Array.isArray(draft[k]) ? (draft[k] as number[]).join(',') : String(draft[k] ?? '')}
                         onChange={(e) => setDraft({ ...draft, [k]: k === 'blocked_channels'
                           ? e.target.value.split(',').map((x) => x.trim()).filter(Boolean).map(Number)
                           : e.target.value === '' ? null : Number(e.target.value) })} /></label>))}</div>
              <label className="field">사유<input value={why} onChange={(e) => setWhy(e.target.value)} placeholder="왜 바꾸는지 (승인자가 봅니다)" /></label>
              {err && <div className="alert">{err}</div>}
              <div className="row"><button className="btn ghost" onClick={() => setDraft(null)}>취소</button>
                <button className="btn" disabled={!why} onClick={propose}>승인 요청</button></div>
            </>)}
        </section>
        <section className="card">
          <h2>버전 기록</h2>
          <table><thead><tr><th>범위</th><th>버전</th><th>상태</th><th>제안 · 결정</th><th>digest</th></tr></thead>
            <tbody>{pol.data?.items.map((p) => (
              <tr key={p.id}><td>{p.scope === 'lab' ? '연구실' : p.scope}</td><td>{p.version}</td><td><StatusBadge s={p.status} /></td>
                <td className="small">{p.proposer_name}{p.decider_name ? ` → ${p.decider_name}` : ''}<div className="muted">{p.reason}</div></td>
                <td className="mono">{short(p.digest)}</td></tr>))}</tbody></table>
        </section>
      </div>
    </>
  )
}
