import { Link, useParams } from 'react-router'
import { api, download } from '../api/client'
import { useApi } from '../api/useApi'
import { bytes, num, short, time } from '../app/format'
import { layerDetail, useLayerName } from '../app/text'
import { Heatmap } from '../components/charts/Heatmap'
import { Series } from '../components/charts/Series'
import { SimulatedTag, StatusBadge } from '../components/experiment/StatusBadge'
import { ChainStatus } from '../components/safety/ChainStatus'
import { STAGE, t, templateName } from '../i18n'

const KPI: Record<string, string> = {
  response_probability: t('반응 확률', 'Response probability'), mean_evoked_spikes_per_trial: t('반복당 유발 스파이크', 'Evoked spikes per trial'), trials: t('반복 횟수', 'Trials'), mean_spikes_per_input: t('입력당 스파이크', 'Spikes per input'),
  feature_spread: t('특징 값의 퍼짐', 'Feature spread'), mean_rate_hz: t('평균 발화 빈도 (Hz)', 'Mean rate (Hz)'), active_channels: t('활동한 채널 수', 'Active channels'), total_spikes: t('총 스파이크', 'Total spikes'),
  pulses: t('펄스 수', 'Pulses'), at_or_above_target: t('목표를 채운 비율', 'At or above target'), mean_sense_spikes_per_window: t('관찰 시간당 감지 스파이크', 'Sense spikes per window'),
}

export function Results() {
  const { id = '' } = useParams()
  const ln = useLayerName()
  const { data: r, error } = useApi(() => api.results(id), [id])
  if (error) return <div className="alert">{error}</div>
  if (!r) return <div className="muted">{t('불러오는 중…', 'Loading…')}</div>
  const j = r.job
  const kpis = Object.entries(r.summary ?? {}).filter(([k, v]) => KPI[k] && typeof v === 'number')
  const prev = r.previous?.summary ?? {}
  return (
    <>
      <div className="crumb"><Link to="/jobs">{t('실행 기록', 'Runs')}</Link> / <Link to={`/jobs/${j.id}`}>{j.id}</Link> / {t('결과', 'Results')}</div>
      <div className="head">
        <div><h1 className="row">{t('결과', 'Results')} · {templateName(j.template)} <StatusBadge s={j.state} /> <SimulatedTag on={j.simulated} /></h1>
          <p className="muted">{j.device_name} · {j.culture_label} · {time(j.started_at)} ~ {time(j.ended_at)}</p></div>
        <div className="row">
          {r.previous && <Link className="btn ghost" to={`/jobs/${r.previous.id}/results`}>{t('이전 실행 결과', 'Previous results')}</Link>}
          <Link className="btn ghost" to={`/compose?from=${j.id}`}>{t('이 설정으로 새 실험', 'Reuse these settings')}</Link>
          <button className="btn ghost" onClick={() => download(api.bundleUrl(j.id), `${j.id}${j.simulated ? '-SIMULATED' : ''}.tar.gz`)}>{t('전체 파일 내려받기', 'Download all files')}</button>
          <Link className="btn" to={`/jobs/${j.id}/share`}>{t('공유·내보내기', 'Share or export')}</Link>
        </div>
      </div>
      {j.simulated && <div className="note">{t('시뮬레이터 데이터입니다. 실제 배양체 결과와 섞어 쓰지 마세요. 내려받은 파일 이름에도 SIMULATED가 붙습니다.', 'Simulator data. Do not mix it with results from real cultures. Downloaded file names carry SIMULATED too.')}</div>}
      <div className="kpis">
        {kpis.map(([k, v]) => (
          <div key={k} className="card kpi"><div className="l">{KPI[k]}</div><div className="v">{num(v)}</div>
            {typeof prev[k] === 'number' && <div className="small muted">{v === prev[k] ? t('이전 실행과 같음', 'same as the previous run') : `${t('이전 실행', 'previous run')} ${num(prev[k])} ${(v as number) > (prev[k] as number) ? '▲' : '▼'}`}</div>}</div>))}
        <div className="card kpi"><div className="l">{t('총 전하 (nC)', 'Total charge (nC)')}</div><div className="v">{num(r.manifest?.total_charge_nc ?? j.charge_nc, 1)}</div></div>
      </div>
      <div className="cols">
        <section className="card stack">
          <h2 style={{ margin: 0 }}>{t('채널 지도', 'Channel map')}</h2>
          {r.heat.values ? <Heatmap values={r.heat.values} stim={r.heat.stim_channels} label={t('채널별 활동', 'Activity per channel')} /> : <div className="muted small">{t('채널별로 표시할 값이 없습니다.', 'There are no values per channel.')}</div>}
          <div className="small muted">{r.heat.kind === 'evoked_spikes_per_trial' ? t('반복당 유발 스파이크', 'Evoked spikes per trial') : t('초당 스파이크', 'Spikes per second')}{r.heat.stim_channels.length > 0 && ` · ${t('주황 테두리는 자극한 채널', 'orange border: stimulated channels')}`}</div>
        </section>
        {r.trials.length > 0 && <section className="card stack">
          <h2 style={{ margin: 0 }}>{t('반복별 스파이크 수', 'Spikes per trial')}</h2>
          <Series a={r.trials} b={r.previous?.trials} label={t('반복별 스파이크 수', 'Spikes per trial')} />
          <div className="small muted">{t('파란 선은 이번 실행', 'Blue: this run')}{r.previous ? t(', 회색 선은 같은 배양체의 이전 실행입니다.', ', grey: the previous run on the same culture') : t('입니다.', '')}</div>
        </section>}
      </div>
      <div className="cols">
        <section className="card">
          <h2>{t('결과 파일', 'Result files')}</h2>
          <div className="scroll"><table><thead><tr><th>{t('이름', 'Name')}</th><th>{t('크기', 'Size')}</th><th>sha256</th></tr></thead>
            <tbody>{r.manifest?.files.map((f) => (
              <tr key={f.name}><td><a href={api.fileUrl(j.id, f.name)} onClick={(e) => { e.preventDefault(); download(api.fileUrl(j.id, f.name), f.name) }}>{f.name}</a></td><td className="small nowrap">{bytes(f.bytes)}</td>
                <td className="mono">{short(f.sha256, 12)}</td></tr>))}</tbody></table></div>
        </section>
        <section className="card stack">
          <h2 style={{ margin: 0 }}>{t('안전 기록', 'Safety record')}</h2>
          {r.job_chain && <><ChainStatus c={r.job_chain} />
            <div className="small">{t(`허용한 펄스 ${num(r.job_chain.allowed)}개, 거부한 펄스 ${num(r.job_chain.denied)}개`, `${num(r.job_chain.allowed)} pulses admitted, ${num(r.job_chain.denied)} denied`)}</div></>}
          <div className="small muted">{t('적용한 정책', 'Policies applied')}: {j.policy.layers.map((l) => `${ln(l.kind)} ${layerDetail(l.name)}`).join(', ')} · {t('지문', 'fingerprint')} <span className="mono">{short(r.manifest?.safety?.policy.digest, 12)}</span></div>
          <div className="scroll"><table><tbody>{r.audit.map((a) => (
            <tr key={a.seq}><td className="small muted">#{a.seq}</td><td className="small nowrap">{STAGE[a.stage] ?? a.stage}</td>
              <td><StatusBadge s={a.decision} /></td><td className="small">{a.message}</td></tr>))}</tbody></table></div>
          <Link className="small" to={`/audit?job=${j.id}`}>{t('감사 로그에서 보기', 'Open in the audit log')}</Link>
        </section>
      </div>
    </>
  )
}
