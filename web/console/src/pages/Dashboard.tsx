import { Link, useNavigate } from 'react-router'
import { api } from '../api/client'
import { useApi } from '../api/useApi'
import { dur, ago } from '../app/format'
import { SimulatedTag, StatusBadge } from '../components/experiment/StatusBadge'
import { BudgetMeter } from '../components/safety/BudgetMeter'
import { CHECK_LABEL, reason, t } from '../i18n'

export function Dashboard() {
  const { data: o, error } = useApi(api.overview, [], 3000)
  const nav = useNavigate()
  if (error) return <div className="alert">{error}</div>
  if (!o) return <div className="muted">{t('불러오는 중…', 'Loading…')}</div>
  const rejected = Object.values(o.rejected_today).reduce((a, b) => a + b, 0)
  const r = o.last_rejected
  return (
    <>
      <div className="head">
        <div><h1>{t('대시보드', 'Dashboard')}</h1><p className="muted">{t('지금 돌고 있는 실험, 대기열, 오늘 거부된 요청과 배양체 예산입니다.', 'Experiments running now, the queue, requests rejected today and culture budgets.')}</p></div>
        <Link className="btn" to="/compose">{t('새 실험', 'New experiment')}</Link>
      </div>
      <div className="kpis">
        <div className="card kpi"><div className="l">{t('실행 중', 'Running')}</div><div className="v">{o.counts.RUNNING ?? 0}</div>
          <div className="small muted">{o.running[0] ? `${o.running[0].template} · ${o.running[0].device_name}` : t('없음', 'none')}</div></div>
        <div className="card kpi"><div className="l">{t('대기열', 'Queue')}</div><div className="v">{o.queue.length}</div><div className="small muted">{t('예상 대기', 'Expected wait')} {dur(o.queue.wait_s)}</div></div>
        <div className="card kpi"><div className="l">{t('오늘 거부', 'Rejected today')}</div><div className="v">{rejected}</div>
          <div className="small muted">{Object.entries(o.rejected_today).map(([c, n]) => `${CHECK_LABEL[c] ?? c} ${n}`).join(' · ') || t('없음', 'none')}</div></div>
        <div className="card kpi"><div className="l">{t('감사 체인', 'Audit chain')}</div><div className="v" style={{ color: o.chain.ok ? 'var(--ok)' : 'var(--bad)' }}>{o.chain.ok ? t('정상', 'Intact') : t('끊김', 'Broken')}</div>
          <div className="small muted">{t('기록', 'Entries')} {o.chain.entries}{o.chain.signed ? ` · ${t('서명됨', 'signed')}` : ''}</div></div>
      </div>
      {r && (
        <div className="alert">
          <div><b>{t(`${r.template} 요청이 거부되었습니다`, `${r.template} was rejected`)}</b> ({ago(r.created_at)}) · {reason(r.code)?.text}
            <div className="small">{r.error}</div></div>
          <Link className="btn sm" to={`/compose?from=${r.id}`}>{t('수정해서 다시 제출', 'Fix and resubmit')}</Link>
        </div>
      )}
      <div className="grid2">
        <section className="card">
          <h2>{t('최근 작업', 'Recent jobs')}</h2>
          <table>
            <thead><tr><th>{t('작업', 'Job')}</th><th>{t('장비 · 배양체', 'Device · culture')}</th><th>{t('상태', 'State')}</th><th>{t('제출', 'Submitted')}</th></tr></thead>
            <tbody>{o.recent.map((j) => (
              <tr key={j.id} className="click" onClick={() => nav(`/jobs/${j.id}`)}>
                <td><b>{j.template}</b> <span className="mono muted">{j.id.slice(-6)}</span> <SimulatedTag on={j.simulated} /></td>
                <td>{j.device_name} · {j.culture_label}</td>
                <td><StatusBadge s={j.state} />{j.state === 'RUNNING' && j.progress && <span className="small muted"> {j.progress.done}/{j.progress.total}</span>}</td>
                <td className="small muted">{ago(j.created_at)}</td>
              </tr>))}
              {o.recent.length === 0 && <tr><td colSpan={4} className="muted">{t('아직 작업이 없습니다. 시뮬레이터로 첫 실험을 돌려 보세요.', 'No jobs yet. Run your first experiment on the simulator.')}</td></tr>}
            </tbody>
          </table>
        </section>
        <div className="stack">
          <section className="card stack">
            <h2 style={{ margin: 0 }}>{t('장비', 'Devices')}</h2>
            {o.devices.map((d) => (
              <div key={d.id} className="row between">
                <div><b>{d.name}</b> <span className="small muted">{d.driver === 'agent' ? t('장비 에이전트', 'Device agent') : t('내장 시뮬레이터', 'Built-in simulator')}</span></div>
                <div className="row"><StatusBadge s={d.status} />{d.running_job && <span className="badge b-run">{t('사용 중', 'In use')}</span>}</div>
              </div>))}
          </section>
          <section className="card stack">
            <h2 style={{ margin: 0 }}>{t('배양체 오늘 예산', 'Culture budgets today')}</h2>
            {o.cultures.map((c) => (
              <div key={c.id} className="stack" style={{ gap: 4 }}>
                <div className="row"><StatusBadge s={c.status} /><SimulatedTag on={c.simulated} />
                  <span className="small muted">{t('건강', 'Health')} {c.health === null ? '—' : c.health.toFixed(2)}</span>
                  <Link className="small" to={`/compose?${new URLSearchParams({ culture: c.label, device: o.devices.find((d) => d.id === c.device_id)?.name ?? '' })}`}>{t('작업대에서 열기', 'Open in the workbench')}</Link></div>
                <BudgetMeter label={c.label} used={c.budget?.used_nc ?? 0} cap={c.budget?.cap_nc ?? null} />
              </div>))}
          </section>
        </div>
      </div>
    </>
  )
}
