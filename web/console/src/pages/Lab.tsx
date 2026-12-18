import { useState } from 'react'
import { api } from '../api/client'
import { useApi } from '../api/useApi'
import { ago, time } from '../app/format'
import { useMe } from '../app/Layout'
import { Series } from '../components/charts/Series'
import { SimulatedTag, StatusBadge } from '../components/experiment/StatusBadge'
import { BudgetMeter } from '../components/safety/BudgetMeter'
import { ROLE } from '../i18n/ko'

/** Shown once, right after creation: the server keeps only a hash. */
function Secret({ label, value, onClose }: { label: string; value: string; onClose: () => void }) {
  return (
    <div className="note stack" style={{ gap: 6 }}>
      <b>{label}</b><span className="mono" style={{ wordBreak: 'break-all' }}>{value}</span>
      <span className="small">지금만 보입니다. 서버에는 해시만 저장됩니다.</span>
      <div className="row"><button className="btn sm" onClick={() => navigator.clipboard.writeText(value)}>복사</button>
        <button className="btn sm ghost" onClick={onClose}>닫기</button></div>
    </div>
  )
}

export function Lab() {
  const me = useMe()
  const cultures = useApi(() => api.cultures(undefined, true), [], 5000)
  const devices = useApi(api.devices, [], 5000)
  const users = useApi(() => (me?.can.includes('user.manage') ? api.users() : Promise.resolve([])), [me])
  const [secret, setSecret] = useState<{ label: string; value: string } | null>(null)
  const [newCul, setNewCul] = useState({ label: '', device: 'sim-01' })
  const [newDev, setNewDev] = useState({ name: '', kind: 'cl1' })
  const [newUser, setNewUser] = useState({ name: '', role: 'researcher' })
  const [err, setErr] = useState<string | null>(null)
  const can = (a: string) => me?.can.includes(a)
  const run = (p: Promise<unknown>) => p.then(() => { setErr(null); cultures.reload(); devices.reload(); users.reload() }, (e: Error) => setErr(e.message))

  return (
    <>
      <div className="head"><div><h1>배양체·장비</h1><p className="muted">배양체 상태와 건강 점수, 장비 에이전트 연결, 사용자 관리입니다.</p></div></div>
      {err && <div className="alert">{err}</div>}
      {secret && <Secret {...secret} onClose={() => setSecret(null)} />}
      <section className="card stack">
        <h2 style={{ margin: 0 }}>배양체</h2>
        <table>
          <thead><tr><th>배양체</th><th>장비</th><th>상태</th><th>건강 (최근 14회)</th><th>오늘 예산</th><th></th></tr></thead>
          <tbody>{cultures.data?.map((c) => (
            <tr key={c.id}>
              <td><b>{c.label}</b> <SimulatedTag on={c.simulated} />{c.notes && <div className="small muted">{c.notes}</div>}</td>
              <td>{devices.data?.find((d) => d.id === c.device_id)?.name}</td>
              <td><StatusBadge s={c.status} />{c.rest_until * 1000 > Date.now() && <div className="small muted">휴식 ~{time(c.rest_until)}</div>}</td>
              <td style={{ width: 200 }}><b>{c.health === null ? '—' : c.health.toFixed(2)}</b>
                {c.history && c.history.length > 1 && <Series a={c.history.map((h) => h.health * 100)} height={50} label="건강 점수 추이" />}</td>
              <td style={{ width: 220 }}><BudgetMeter used={c.budget?.used_nc ?? 0} cap={c.budget?.cap_nc ?? null} /></td>
              <td>{can('culture.manage') && (
                <select value="" onChange={(e) => e.target.value && run(api.setCulture(c.id, e.target.value))} aria-label={`${c.label} 상태 변경`}>
                  <option value="">상태 변경</option><option value="active">활성</option><option value="resting">휴식</option>
                  <option value="degraded">상태 저하</option><option value="retired">폐기</option></select>)}</td>
            </tr>))}</tbody>
        </table>
        <div className="small muted">건강 점수 = 0.4 × 활성 채널 비율 + 0.3 × 발화율 안정성 + 0.3 × 반응성. 0.5 아래면 상태 저하로 바뀌고 한도가 줄어듭니다.</div>
        {can('culture.manage') && (
          <div className="row">
            <input placeholder="새 배양체 (예: C-08)" value={newCul.label} onChange={(e) => setNewCul({ ...newCul, label: e.target.value })} />
            <select value={newCul.device} onChange={(e) => setNewCul({ ...newCul, device: e.target.value })}>{devices.data?.map((d) => <option key={d.id}>{d.name}</option>)}</select>
            <button className="btn" disabled={!newCul.label} onClick={() => run(api.addCulture(newCul.label, newCul.device)).then(() => setNewCul({ ...newCul, label: '' }))}>등록</button>
          </div>)}
      </section>
      <div className="cols">
        <section className="card stack">
          <h2 style={{ margin: 0 }}>장비</h2>
          <table>
            <thead><tr><th>장비</th><th>연결</th><th>에이전트</th><th>대기열</th><th></th></tr></thead>
            <tbody>{devices.data?.map((d) => (
              <tr key={d.id}><td><b>{d.name}</b><div className="small muted">{d.kind} · {d.driver === 'inproc' ? '내장' : '에이전트'}</div></td>
                <td><StatusBadge s={d.status} /><div className="small muted">{d.driver === 'agent' ? ago(d.last_seen) : ''}</div></td>
                <td className="small">{d.agent_version ?? '—'}{d.templates && <div className="muted">{Object.entries(d.templates).map(([k, v]) => `${k}@${v}`).join(', ')}</div>}</td>
                <td className="small">{d.queue?.ahead ?? 0}건</td>
                <td>{can('device.manage') && d.driver === 'agent' && <button className="btn sm ghost" onClick={() => run(api.setDevice(d.id, !d.enabled))}>{d.enabled ? '사용 중지' : '사용'}</button>}</td></tr>))}</tbody>
          </table>
          {can('device.manage') && (
            <div className="row">
              <input placeholder="장비 이름 (예: CL1-A)" value={newDev.name} onChange={(e) => setNewDev({ ...newDev, name: e.target.value })} />
              <select value={newDev.kind} onChange={(e) => setNewDev({ ...newDev, kind: e.target.value })}><option value="cl1">CL1</option><option value="sim">시뮬레이터</option></select>
              <button className="btn" disabled={!newDev.name} onClick={() => api.addDevice(newDev.name, newDev.kind).then((d) => {
                setSecret({ label: `${d.name} 에이전트 토큰 (CELLENV_AGENT_TOKEN)`, value: d.token }); setNewDev({ ...newDev, name: '' }); devices.reload()
              }, (e: Error) => setErr(e.message))}>등록</button>
            </div>)}
          <div className="small muted">장비 쪽에서: <span className="mono">CELLENV_AGENT_TOKEN=… cellenv-agent-cl --gateway {location.origin}</span></div>
        </section>
        {can('user.manage') && (
          <section className="card stack">
            <h2 style={{ margin: 0 }}>사용자</h2>
            <table><thead><tr><th>이름</th><th>역할</th><th>등록</th></tr></thead>
              <tbody>{users.data?.map((u) => <tr key={u.id}><td>{u.name}</td><td>{ROLE[u.role]}</td><td className="small muted">{time(u.created_at)}</td></tr>)}</tbody></table>
            <div className="row">
              <input placeholder="이름" value={newUser.name} onChange={(e) => setNewUser({ ...newUser, name: e.target.value })} />
              <select value={newUser.role} onChange={(e) => setNewUser({ ...newUser, role: e.target.value })}>{Object.entries(ROLE).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
              <button className="btn" disabled={!newUser.name} onClick={() => api.addUser(newUser.name, newUser.role).then((u) => {
                setSecret({ label: `${u.name} API 토큰`, value: u.token }); setNewUser({ ...newUser, name: '' }); users.reload()
              }, (e: Error) => setErr(e.message))}>추가</button>
            </div>
            <div className="small muted">승인자는 정책 변경을 승인하고, 운영자는 배양체와 장비를 관리합니다. 정책은 제안자 본인이 승인할 수 없습니다.</div>
          </section>)}
      </div>
    </>
  )
}
