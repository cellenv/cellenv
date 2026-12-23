import { Link, useParams } from 'react-router'
import { api, download } from '../api/client'
import { useApi } from '../api/useApi'
import { num, short, time } from '../app/format'
import { Heatmap } from '../components/charts/Heatmap'
import { Series } from '../components/charts/Series'
import { SimulatedTag, StatusBadge } from '../components/experiment/StatusBadge'
import { ChainStatus } from '../components/safety/ChainStatus'
import { STAGE, t } from '../i18n'

const KPI: Record<string, string> = {
  response_probability: t('반응 확률', 'Response probability'), mean_evoked_spikes_per_trial: t('반복당 유발 스파이크', 'Evoked spikes per trial'), trials: t('반복', 'Trials'), mean_spikes_per_input: t('입력당 스파이크', 'Spikes per input'),
  feature_spread: t('특징 분산', 'Feature spread'), mean_rate_hz: t('평균 발화율 (Hz)', 'Mean rate (Hz)'), active_channels: t('활성 채널', 'Active channels'), total_spikes: t('총 스파이크', 'Total spikes'),
  pulses: t('펄스', 'Pulses'), at_or_above_target: t('목표 이상 비율', 'At or above target'), mean_sense_spikes_per_window: t('창당 감지 스파이크', 'Sense spikes per window'),
}

export function Results() {
  const { id = '' } = useParams()
  const { data: r, error } = useApi(() => api.results(id), [id])
  if (error) return <div className="alert">{error}</div>
  if (!r) return <div className="muted">{t('불러오는 중…', 'Loading…')}</div>
  const j = r.job
  const kpis = Object.entries(r.summary ?? {}).filter(([k, v]) => KPI[k] && typeof v === 'number')
  const prev = r.previous?.summary ?? {}
  return (
    <>
      <div className="crumb"><Link to="/jobs">{t('작업', 'Jobs')}</Link> / <Link to={`/jobs/${j.id}`}>{j.id}</Link> / {t('결과', 'Results')}</div>
      <div className="head">
        <div><h1 className="row">{t('결과', 'Results')} · {j.template} <StatusBadge s={j.state} /> <SimulatedTag on={j.simulated} /></h1>
          <p className="muted">{j.device_name} · {j.culture_label} · {time(j.started_at)} ~ {time(j.ended_at)}</p></div>
        <div className="row">
          {r.previous && <Link className="btn ghost" to={`/jobs/${r.previous.id}/results`}>{t('이전 실행 보기', 'Previous run')}</Link>}
          <Link className="btn ghost" to={`/compose?from=${j.id}`}>{t('같은 설정으로 다시', 'Run again')}</Link>
          <button className="btn ghost" onClick={() => download(api.bundleUrl(j.id), `${j.id}${j.simulated ? '-SIMULATED' : ''}.tar.gz`)}>{t('번들 다운로드', 'Download bundle')}</button>
          <Link className="btn" to={`/jobs/${j.id}/share`}>{t('공유·내보내기', 'Share or export')}</Link>
        </div>
      </div>
      {j.simulated && <div className="note">{t('시뮬레이터 데이터입니다. 실제 배양체 결과와 섞어 쓰지 마세요. 다운로드 파일 이름에도 SIMULATED가 붙습니다.', 'Simulator data. Do not mix it with results from real cultures. Downloaded file names carry SIMULATED too.')}</div>}
      <div className="kpis">
        {kpis.map(([k, v]) => (
          <div key={k} className="card kpi"><div className="l">{KPI[k]}</div><div className="v">{num(v)}</div>
            {typeof prev[k] === 'number' && <div className="small muted">{t('이전', 'previous')} {num(prev[k])} ({(v as number) >= (prev[k] as number) ? '▲' : '▼'})</div>}</div>))}
        <div className="card kpi"><div className="l">{t('총 전하', 'Total charge')}</div><div className="v">{num(r.manifest?.total_charge_nc ?? j.charge_nc, 1)}</div><div className="small muted">nC</div></div>
      </div>
      <div className="cols">
        <section className="card stack">
          <h2 style={{ margin: 0 }}>{t('채널 지도', 'Channel map')}</h2>
          {r.heat.values ? <Heatmap values={r.heat.values} stim={r.heat.stim_channels} label={t('채널별 활동', 'Activity per channel')} /> : <div className="muted small">{t('채널별 값 없음', 'No values per channel')}</div>}
          <div className="small muted">{r.heat.kind === 'evoked_spikes_per_trial' ? t('반복당 유발 스파이크', 'Evoked spikes per trial') : t('초당 스파이크', 'Spikes per second')} · {t('주황 테두리: 자극 채널', 'orange border: stimulated channels')}</div>
        </section>
        <section className="card stack">
          <h2 style={{ margin: 0 }}>{t('반복별 비교', 'Per-trial comparison')}</h2>
          <Series a={r.trials} b={r.previous?.trials} label={t('반복별 스파이크 수', 'Spikes per trial')} />
          <div className="small muted">{t('파랑: 이번 실행', 'blue: this run')}{r.previous ? ` · ${t('회색: 같은 배양체의 이전 실행', 'grey: the previous run on the same culture')}` : ''}</div>
        </section>
      </div>
      <div className="cols">
        <section className="card">
          <h2>{t('파일 (manifest)', 'Files (manifest)')}</h2>
          <table><thead><tr><th>{t('이름', 'Name')}</th><th>{t('크기', 'Size')}</th><th>sha256</th></tr></thead>
            <tbody>{r.manifest?.files.map((f) => (
              <tr key={f.name}><td><a href={api.fileUrl(j.id, f.name)} onClick={(e) => { e.preventDefault(); download(api.fileUrl(j.id, f.name), f.name) }}>{f.name}</a></td><td className="small">{(f.bytes / 1024).toFixed(1)} KB</td>
                <td className="mono">{short(f.sha256, 12)}</td></tr>))}</tbody></table>
        </section>
        <section className="card stack">
          <h2 style={{ margin: 0 }}>{t('안전 기록', 'Safety record')}</h2>
          {r.job_chain && <><ChainStatus c={r.job_chain} />
            <div className="small">{t('펄스 허용', 'Pulses admitted')} {r.job_chain.allowed} · {t('거부', 'denied')} {r.job_chain.denied}</div></>}
          <div className="small muted">{t('정책', 'Policy')} {r.manifest?.safety?.policy.id} {r.manifest?.safety?.policy.version} · digest <span className="mono">{short(r.manifest?.safety?.policy.digest, 12)}</span></div>
          <table><tbody>{r.audit.map((a) => (
            <tr key={a.seq}><td className="small muted">#{a.seq}</td><td className="small">{STAGE[a.stage] ?? a.stage}</td>
              <td><StatusBadge s={a.decision} /></td><td className="small">{a.message}</td></tr>))}</tbody></table>
          <Link className="small" to={`/audit?job=${j.id}`}>{t('감사 로그에서 보기', 'Open in the audit log')}</Link>
        </section>
      </div>
    </>
  )
}
