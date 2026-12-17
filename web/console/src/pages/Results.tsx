import { Link, useParams } from 'react-router'
import { api, download } from '../api/client'
import { useApi } from '../api/useApi'
import { num, short, time } from '../app/format'
import { Heatmap } from '../components/charts/Heatmap'
import { Series } from '../components/charts/Series'
import { SimulatedTag, StatusBadge } from '../components/experiment/StatusBadge'
import { ChainStatus } from '../components/safety/ChainStatus'
import { STAGE } from '../i18n/ko'

const KPI: Record<string, string> = {
  response_probability: '반응 확률', mean_evoked_spikes_per_trial: '반복당 유발 스파이크', trials: '반복', mean_spikes_per_input: '입력당 스파이크',
  feature_spread: '특징 분산', mean_rate_hz: '평균 발화율 (Hz)', active_channels: '활성 채널', total_spikes: '총 스파이크',
}

export function Results() {
  const { id = '' } = useParams()
  const { data: r, error } = useApi(() => api.results(id), [id])
  if (error) return <div className="alert">{error}</div>
  if (!r) return <div className="muted">불러오는 중…</div>
  const j = r.job
  const kpis = Object.entries(r.summary ?? {}).filter(([k, v]) => KPI[k] && typeof v === 'number')
  const prev = r.previous?.summary ?? {}
  return (
    <>
      <div className="crumb"><Link to="/jobs">작업</Link> / <Link to={`/jobs/${j.id}`}>{j.id}</Link> / 결과</div>
      <div className="head">
        <div><h1 className="row">결과 · {j.template} <StatusBadge s={j.state} /> <SimulatedTag on={j.simulated} /></h1>
          <p className="muted">{j.device_name} · {j.culture_label} · {time(j.started_at)} ~ {time(j.ended_at)}</p></div>
        <div className="row">
          {r.previous && <Link className="btn ghost" to={`/jobs/${r.previous.id}/results`}>이전 실행 보기</Link>}
          <Link className="btn ghost" to={`/compose?from=${j.id}`}>같은 설정으로 다시</Link>
          <button className="btn" onClick={() => download(api.bundleUrl(j.id), `${j.id}${j.simulated ? '-SIMULATED' : ''}.tar.gz`)}>번들 다운로드</button>
        </div>
      </div>
      {j.simulated && <div className="note">시뮬레이터 데이터입니다. 실제 배양체 결과와 섞어 쓰지 마세요. 다운로드 파일 이름에도 SIMULATED가 붙습니다.</div>}
      <div className="kpis">
        {kpis.map(([k, v]) => (
          <div key={k} className="card kpi"><div className="l">{KPI[k]}</div><div className="v">{num(v)}</div>
            {typeof prev[k] === 'number' && <div className="small muted">이전 {num(prev[k])} ({(v as number) >= (prev[k] as number) ? '▲' : '▼'})</div>}</div>))}
        <div className="card kpi"><div className="l">총 전하</div><div className="v">{num(r.manifest?.total_charge_nc ?? j.charge_nc, 1)}</div><div className="small muted">nC</div></div>
      </div>
      <div className="cols">
        <section className="card stack">
          <h2 style={{ margin: 0 }}>채널 지도</h2>
          {r.heat.values ? <Heatmap values={r.heat.values} stim={r.heat.stim_channels} label="채널별 활동" /> : <div className="muted small">채널별 값 없음</div>}
          <div className="small muted">{r.heat.kind === 'evoked_spikes_per_trial' ? '반복당 유발 스파이크' : '초당 스파이크'} · 주황 테두리: 자극 채널</div>
        </section>
        <section className="card stack">
          <h2 style={{ margin: 0 }}>반복별 비교</h2>
          <Series a={r.trials} b={r.previous?.trials} label="반복별 스파이크 수" />
          <div className="small muted">파랑: 이번 실행{r.previous ? ' · 회색: 같은 배양체의 이전 실행' : ''}</div>
        </section>
      </div>
      <div className="cols">
        <section className="card">
          <h2>파일 (manifest)</h2>
          <table><thead><tr><th>이름</th><th>크기</th><th>sha256</th></tr></thead>
            <tbody>{r.manifest?.files.map((f) => (
              <tr key={f.name}><td><a href={api.fileUrl(j.id, f.name)} onClick={(e) => { e.preventDefault(); download(api.fileUrl(j.id, f.name), f.name) }}>{f.name}</a></td><td className="small">{(f.bytes / 1024).toFixed(1)} KB</td>
                <td className="mono">{short(f.sha256, 12)}</td></tr>))}</tbody></table>
        </section>
        <section className="card stack">
          <h2 style={{ margin: 0 }}>안전 기록</h2>
          {r.job_chain && <><ChainStatus c={r.job_chain} />
            <div className="small">펄스 허용 {r.job_chain.allowed} · 거부 {r.job_chain.denied}</div></>}
          <div className="small muted">정책 {r.manifest?.safety?.policy.id} {r.manifest?.safety?.policy.version} · digest <span className="mono">{short(r.manifest?.safety?.policy.digest, 12)}</span></div>
          <table><tbody>{r.audit.map((a) => (
            <tr key={a.seq}><td className="small muted">#{a.seq}</td><td className="small">{STAGE[a.stage] ?? a.stage}</td>
              <td><StatusBadge s={a.decision} /></td><td className="small">{a.message}</td></tr>))}</tbody></table>
          <Link className="small" to={`/audit?job=${j.id}`}>감사 로그에서 보기</Link>
        </section>
      </div>
    </>
  )
}
