import { Link, useNavigate } from 'react-router'
import { api } from '../api/client'
import { useApi } from '../api/useApi'
import { dur, ago } from '../app/format'
import { SimulatedTag, StatusBadge } from '../components/experiment/StatusBadge'
import { BudgetMeter } from '../components/safety/BudgetMeter'
import { CHECK_LABEL, reason } from '../i18n/ko'

export function Dashboard() {
  const { data: o, error } = useApi(api.overview, [], 3000)
  const nav = useNavigate()
  if (error) return <div className="alert">{error}</div>
  if (!o) return <div className="muted">불러오는 중…</div>
  const rejected = Object.values(o.rejected_today).reduce((a, b) => a + b, 0)
  const r = o.last_rejected
  return (
    <>
      <div className="head">
        <div><h1>대시보드</h1><p className="muted">지금 돌고 있는 실험, 대기열, 오늘 거부된 요청과 배양체 예산입니다.</p></div>
        <Link className="btn" to="/compose">새 실험</Link>
      </div>
      <div className="kpis">
        <div className="card kpi"><div className="l">실행 중</div><div className="v">{o.counts.RUNNING ?? 0}</div>
          <div className="small muted">{o.running[0] ? `${o.running[0].template} · ${o.running[0].device_name}` : '없음'}</div></div>
        <div className="card kpi"><div className="l">대기열</div><div className="v">{o.queue.length}</div><div className="small muted">예상 대기 {dur(o.queue.wait_s)}</div></div>
        <div className="card kpi"><div className="l">오늘 거부</div><div className="v">{rejected}</div>
          <div className="small muted">{Object.entries(o.rejected_today).map(([c, n]) => `${CHECK_LABEL[c] ?? c} ${n}`).join(' · ') || '없음'}</div></div>
        <div className="card kpi"><div className="l">감사 체인</div><div className="v" style={{ color: o.chain.ok ? 'var(--ok)' : 'var(--bad)' }}>{o.chain.ok ? '정상' : '끊김'}</div>
          <div className="small muted">기록 {o.chain.entries}건{o.chain.signed ? ' · 서명됨' : ''}</div></div>
      </div>
      {r && (
        <div className="alert">
          <div><b>{r.template} 요청이 거부되었습니다</b> ({ago(r.created_at)}) · {reason(r.code)?.text}
            <div className="small">{r.error}</div></div>
          <Link className="btn sm" to={`/compose?from=${r.id}`}>수정해서 다시 제출</Link>
        </div>
      )}
      <div className="grid2">
        <section className="card">
          <h2>최근 작업</h2>
          <table>
            <thead><tr><th>작업</th><th>장비 · 배양체</th><th>상태</th><th>제출</th></tr></thead>
            <tbody>{o.recent.map((j) => (
              <tr key={j.id} className="click" onClick={() => nav(`/jobs/${j.id}`)}>
                <td><b>{j.template}</b> <span className="mono muted">{j.id.slice(-6)}</span> <SimulatedTag on={j.simulated} /></td>
                <td>{j.device_name} · {j.culture_label}</td>
                <td><StatusBadge s={j.state} />{j.state === 'RUNNING' && j.progress && <span className="small muted"> {j.progress.done}/{j.progress.total}</span>}</td>
                <td className="small muted">{ago(j.created_at)}</td>
              </tr>))}
              {o.recent.length === 0 && <tr><td colSpan={4} className="muted">아직 작업이 없습니다. 시뮬레이터로 첫 실험을 돌려 보세요.</td></tr>}
            </tbody>
          </table>
        </section>
        <div className="stack">
          <section className="card stack">
            <h2 style={{ margin: 0 }}>장비</h2>
            {o.devices.map((d) => (
              <div key={d.id} className="row between">
                <div><b>{d.name}</b> <span className="small muted">{d.driver === 'agent' ? '장비 에이전트' : '내장 시뮬레이터'}</span></div>
                <div className="row"><StatusBadge s={d.status} />{d.running_job && <span className="badge b-run">사용 중</span>}</div>
              </div>))}
          </section>
          <section className="card stack">
            <h2 style={{ margin: 0 }}>배양체 오늘 예산</h2>
            {o.cultures.map((c) => (
              <div key={c.id} className="stack" style={{ gap: 4 }}>
                <div className="row"><StatusBadge s={c.status} /><SimulatedTag on={c.simulated} />
                  <span className="small muted">건강 {c.health === null ? '—' : c.health.toFixed(2)}</span></div>
                <BudgetMeter label={c.label} used={c.budget?.used_nc ?? 0} cap={c.budget?.cap_nc ?? null} />
              </div>))}
          </section>
        </div>
      </div>
    </>
  )
}
