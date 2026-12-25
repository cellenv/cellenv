import { Link, useNavigate } from 'react-router'
import { api } from '../api/client'
import { useApi } from '../api/useApi'
import { ago, dur, num } from '../app/format'
import { Denied } from '../components/experiment/Denied'
import { SimulatedTag, StatusBadge } from '../components/experiment/StatusBadge'
import { BudgetMeter } from '../components/safety/BudgetMeter'
import { CHECK_LABEL, reason, t, templateName } from '../i18n'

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
        <div><h1>{t('대시보드', 'Dashboard')}</h1><p className="muted">{t('실행 중인 실험과 대기열, 오늘 거부된 요청, 배양체마다 남은 전하를 봅니다.', 'Experiments running now, the queue, requests rejected today and the charge left for each culture.')}</p></div>
        <Link className="btn" to="/compose">{t('새 실험', 'New experiment')}</Link>
      </div>
      <div className="kpis">
        <div className="card kpi"><div className="l">{t('실행 중', 'Running')}</div><div className="v">{o.counts.RUNNING ?? 0}</div>
          <div className="small muted">{o.running[0] ? `${templateName(o.running[0].template)} · ${o.running[0].device_name}` : t('없음', 'none')}</div></div>
        <div className="card kpi"><div className="l">{t('대기열', 'Queue')}</div><div className="v">{o.queue.length}</div><div className="small muted">{o.queue.length ? `${t('예상 대기', 'Expected wait')} ${dur(o.queue.wait_s)}` : t('없음', 'none')}</div></div>
        <div className="card kpi"><div className="l">{t('오늘 거부된 요청', 'Rejected today')}</div><div className="v">{rejected}</div>
          <div className="small muted">{Object.entries(o.rejected_today).map(([c, n]) => `${CHECK_LABEL[c] ?? c} ${n}${t('건', '')}`).join(' · ') || t('없음', 'none')}</div></div>
        <div className="card kpi"><div className="l">{t('감사 기록', 'Audit log')}</div><div className="v" style={{ color: o.chain.ok ? 'var(--ok)' : 'var(--bad)' }}>{o.chain.ok ? t('이상 없음', 'Intact') : t('끊김', 'Broken')}</div>
          <div className="small muted">{t(`${num(o.chain.entries)}건`, `${num(o.chain.entries)} entries`)}{o.chain.signed ? ` · ${t('서명됨', 'signed')}` : ''}</div></div>
      </div>
      {r && (
        <div className="alert">
          <div><b>{t(`${templateName(r.template)} 요청이 거부되었습니다`, `${templateName(r.template)} was rejected`)}</b> ({ago(r.created_at)}) · {reason(r.code)?.text}
            <Denied job={r} /></div>
          <Link className="btn sm" to={`/compose?from=${r.id}`}>{t('고쳐서 다시 제출', 'Fix and resubmit')}</Link>
        </div>
      )}
      <div className="grid2">
        <section className="card">
          <h2>{t('최근 실행', 'Recent runs')}</h2>
          <div className="scroll"><table>
            <thead><tr><th>{t('실험', 'Experiment')}</th><th>{t('장비 · 배양체', 'Device · culture')}</th><th>{t('상태', 'State')}</th><th>{t('제출', 'Submitted')}</th></tr></thead>
            <tbody>{o.recent.map((j) => (
              <tr key={j.id} className="click" onClick={() => nav(`/jobs/${j.id}`)}>
                <td><Link className="plain" to={`/jobs/${j.id}`} onClick={(e) => e.stopPropagation()}>{templateName(j.template)}</Link> <span className="mono muted opt">{j.id.slice(-6)}</span> <SimulatedTag on={j.simulated} /></td>
                <td className="nowrap">{j.device_name} · {j.culture_label}</td>
                <td><StatusBadge s={j.state} />{j.state === 'RUNNING' && j.progress && <span className="small muted"> {j.progress.done}/{j.progress.total}</span>}</td>
                <td className="small muted nowrap">{ago(j.created_at)}</td>
              </tr>))}
              {o.recent.length === 0 && <tr><td colSpan={4} className="muted">{t('아직 실행한 실험이 없습니다. 시뮬레이터로 첫 실험을 해 보세요.', 'Nothing has been run yet. Run your first experiment on the simulator.')}</td></tr>}
            </tbody>
          </table></div>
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
            <h2 style={{ margin: 0 }}>{t('배양체별 오늘 준 전하', 'Charge per culture today')}</h2>
            {o.cultures.map((c) => (
              <div key={c.id} className="stack" style={{ gap: 4 }}>
                <div className="row"><b>{c.label}</b><StatusBadge s={c.status} /><SimulatedTag on={c.simulated} />
                  <span className="small muted">{c.health === null ? t('건강 점수 없음', 'no health score yet') : `${t('건강 점수', 'health')} ${c.health.toFixed(2)}`}</span>
                  <Link className="small" to={`/compose?${new URLSearchParams({ culture: c.label, device: o.devices.find((d) => d.id === c.device_id)?.name ?? '' })}`}>{t('작업대에서 열기', 'Open in the workbench')}</Link></div>
                <BudgetMeter used={c.budget?.used_nc ?? 0} cap={c.budget?.cap_nc ?? null} />
              </div>))}
          </section>
        </div>
      </div>
    </>
  )
}
