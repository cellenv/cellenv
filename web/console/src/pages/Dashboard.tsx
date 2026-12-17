import { Link } from 'react-router'
import { api } from '../api/client'
import { useApi } from '../api/useApi'
import { JobTable } from '../components/JobTable'

export function Dashboard() {
  const { data: jobs } = useApi(api.jobs, [], 2000)
  const { data: devices } = useApi(api.devices)
  const count = (s: string) => jobs?.filter(j => j.state === s).length ?? 0
  return (
    <>
      <header className="head"><h1>대시보드</h1><Link className="btn" to="/compose">새 실험 작성</Link></header>
      <section className="kpis">
        {[['실행 중', count('RUNNING')], ['대기열', count('QUEUED')], ['완료', count('COMPLETED')], ['거부', count('REJECTED')]].map(([l, v]) => (
          <div className="card" key={l}><div className="muted small">{l}</div><div className="kpi">{v}</div></div>
        ))}
      </section>
      <section className="card"><h2>최근 작업</h2><JobTable jobs={(jobs ?? []).slice(0, 8)} /></section>
      <section className="card"><h2>장비</h2>
        <p>현재 백엔드 <b>{devices?.backend}</b> · 설치된 백엔드: {devices?.available.join(', ')}</p>
      </section>
    </>
  )
}
