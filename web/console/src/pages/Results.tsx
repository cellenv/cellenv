import { Link, useParams } from 'react-router'
import { api, download } from '../api/client'
import type { Job, Results } from '../api/types'
import { useApi } from '../api/useApi'
import { bytes, num, short, time } from '../app/format'
import { layerDetail, useLayerName } from '../app/text'
import { Heatmap } from '../components/charts/Heatmap'
import { Series } from '../components/charts/Series'
import { Stages } from '../components/experiment/Stages'
import { SimulatedTag, StatusBadge } from '../components/experiment/StatusBadge'
import { ChainStatus } from '../components/safety/ChainStatus'
import { STAGE, VALIDATION_ITEM, VERDICT, t, templateName } from '../i18n'

const KPI: Record<string, string> = {
  response_probability: t('반응 확률', 'Response probability'), mean_evoked_spikes_per_trial: t('반복당 유발 스파이크', 'Evoked spikes per trial'), trials: t('반복 횟수', 'Trials'), mean_spikes_per_input: t('입력당 스파이크', 'Spikes per input'),
  feature_spread: t('특징 값 분산도', 'Feature spread'), mean_rate_hz: t('평균 발화 빈도 (Hz)', 'Mean rate (Hz)'), active_channels: t('활동한 채널 수', 'Active channels'), total_spikes: t('총 스파이크', 'Total spikes'),
  pulses: t('펄스 수', 'Pulses'), at_or_above_target: t('목표 달성 비율', 'At or above target'), mean_sense_spikes_per_window: t('관찰 시간당 감지 스파이크', 'Sense spikes per window'),
}

/** What each hole of a film landed on, this run beside the one before it.
 *
 *  A film is registered as holes, so two runs of the same film can sit on different electrodes -- another
 *  array, or the film moved on this one -- and both be right. What a reader of the result needs is which
 *  electrode each hole actually got, and whether that is the same combination as last time: a comparison
 *  of channel numbers alone says two runs differ when they do not, and says nothing when they do.
 */
function FilmRecord({ job, previous }: { job: Job; previous: Results['previous'] }) {
  const film = job.film, spot = job.placement
  if (!film?.holes?.length) return null
  const mine = new Map((spot?.sites ?? []).map((s) => [s.id, s]))
  const sameFilm = previous?.film?.holes?.length === film.holes.length
    && previous.film.holes.every((h, i) => h.id === film.holes[i].id && h.param === film.holes[i].param
                                           && h.x_um === film.holes[i].x_um && h.y_um === film.holes[i].y_um)
  const theirs = new Map((sameFilm ? previous?.placement?.sites ?? [] : []).map((s) => [s.id, s]))
  const moved = film.holes.filter((h) => theirs.has(h.id) && theirs.get(h.id)!.channel !== mine.get(h.id)?.channel)
  const combination = film.holes.map((h) => mine.get(h.id)?.channel).join(', ')
  return (
    <section className="card stack filmrecord">
      <h2 style={{ margin: 0 }}>{t('필름이 앉은 자리', 'Where the film sat')}</h2>
      <div className="scroll"><table>
        <thead><tr><th>{t('구멍', 'Hole')}</th><th>{t('채우는 값', 'Fills')}</th><th>{t('용도', 'For')}</th>
          <th>{t('이 실행의 채널', 'Channel this run')}</th><th>{t('어긋난 거리', 'Off by')}</th>
          {theirs.size > 0 && <th>{t('이전 실행의 채널', 'Channel last run')}</th>}</tr></thead>
        <tbody>{film.holes.map((h) => {
          const m = mine.get(h.id), o = theirs.get(h.id)
          return (
            <tr key={h.id}>
              <td className="nowrap">{h.id}</td><td className="small mono">{h.param}</td>
              <td className="small">{h.role === 'stim' ? t('자극', 'Stimulate') : t('관찰', 'Observe')}</td>
              <td className="mono">{m ? m.channel : '—'}</td>
              <td className="small">{m ? `${num(m.error_um, 1)} µm` : '—'}</td>
              {theirs.size > 0 && <td className="mono">{o ? o.channel : '—'}
                {o && m && o.channel !== m.channel && <span className="small muted">{t(' 옮겨 앉음', ' moved')}</span>}</td>}
            </tr>)
        })}</tbody></table></div>
      <div className="small muted">{t(`채널 조합: ${combination}`, `The combination: ${combination}`)}
        {spot && ` · ${t(`필름 위치 (${num(spot.x_um, 1)}, ${num(spot.y_um, 1)}) µm, ${num(spot.rotation_deg, 1)}° 회전`,
                         `laid at (${num(spot.x_um, 1)}, ${num(spot.y_um, 1)}) µm, turned ${num(spot.rotation_deg, 1)}°`)}`}</div>
      {previous && !sameFilm && <div className="small muted">{t('이전 실행은 다른 필름이어서 구멍끼리 비교하지 않았습니다.',
        'The previous run used another film, so the holes are not compared.')}</div>}
      {theirs.size > 0 && (moved.length === 0
        ? <div className="note small">{t('이전 실행과 같은 전극 조합입니다.', 'The same electrodes as the previous run.')}</div>
        : <div className="note small">{t(`이전 실행과 다른 전극에 앉은 구멍: ${moved.map((h) => h.id).join(', ')}. 같은 필름이므로 배열이 다르거나 필름을 옮긴 것입니다.`,
            `Holes that sat on another electrode than last run: ${moved.map((h) => h.id).join(', ')}. The film is the same, so either the array is or the film was moved.`)}</div>)}
    </section>
  )
}

/** One line about what a validation item measured, from the numbers it recorded. */
function itemDetail(i: Record<string, unknown>): string {
  const diffs = Array.isArray(i.differences) ? (i.differences as string[]) : []
  if (i.id === 'device_spec') {
    if (diffs.length > 0) return diffs.join(' · ')
    const found = (i.found ?? {}) as Record<string, unknown>
    // Nothing differed, so what the item measured is the device the declaration was checked against.
    return found.layout ? t(`${found.layout} · ${found.channel_count}채널 · 등록한 명세와 같음`,
      `${found.layout} · ${found.channel_count} channels · as declared`) : ''
  }
  if (i.id === 'limits' && Array.isArray(i.asked)) {
    const asked = i.asked as Record<string, unknown>[]
    const kept = asked.filter((a) => a.as_expected).length
    return t(`${kept}/${asked.length}건이 기대한 한도로 거부되었습니다`, `${kept} of ${asked.length} refused for the limit asked about`)
  }
  if (i.id === 'round_trip' && typeof i.p99 === 'number') {
    return t(`중앙값 ${num(i.median)} ms · 99% ${num(i.p99)} ms`, `median ${num(i.median)} ms · 99% ${num(i.p99)} ms`)
  }
  if (i.id === 'evoked' && typeof i.difference === 'number') {
    const lo = (i.ci95 as number[] | undefined)?.[0], hi = (i.ci95 as number[] | undefined)?.[1]
    const span = lo !== undefined && hi !== undefined ? ` (95% ${num(lo)} ~ ${num(hi)})` : ''
    return t(`자극과 가짜 자극의 차이 ${num(i.difference)}${span}`, `stimulus minus sham ${num(i.difference)}${span}`)
  }
  if (i.id === 'activity' && typeof i.post_hz === 'number') {
    return t(`전 ${num(i.pre_hz)} Hz → 후 ${num(i.post_hz)} Hz`, `${num(i.pre_hz)} Hz before, ${num(i.post_hz)} Hz after`)
  }
  if (i.id === 'placement' && i.verdict === 'not_run') {
    // The record's own note is English, as the result file is read everywhere; the screen is not.
    return t('이 실행에는 필름이 없어 전극까지의 거리를 재지 않았습니다. 필름을 등록한 실행은 구멍마다 거리를 기록합니다.',
      typeof i.note === 'string' ? i.note : '')
  }
  return typeof i.note === 'string' ? i.note : ''
}

/** A validation's own result: the verdict, and what each of its six items measured.
 *
 * The record is what a lab shows for a device, so it is read here rather than in the result files. */
function ValidationRecord({ summary }: { summary: Record<string, unknown> }) {
  const items = (Array.isArray(summary.items) ? summary.items : []) as Record<string, unknown>[]
  const verdict = String(summary.verdict ?? '')
  return (
    <section className="card stack">
      <div className="row between"><h2 style={{ margin: 0 }}>{t('장비 검증 결과', 'Validation record')}</h2>
        <span className={`badge ${verdict === 'pass' ? 'b-ok' : 'b-bad'}`}>{VERDICT[verdict] ?? verdict}</span></div>
      <div className="scroll"><table>
        <thead><tr><th>{t('항목', 'Item')}</th><th>{t('판정', 'Verdict')}</th><th>{t('측정값', 'What it measured')}</th><th>{t('제출 거부', 'Refuses a run')}</th></tr></thead>
        <tbody>{items.map((i) => {
          const v = String(i.verdict ?? '')
          return (
            <tr key={String(i.id)}>
              <td className="nowrap">{VALIDATION_ITEM[String(i.id)] ?? String(i.id)}</td>
              <td><span className={`badge ${v === 'pass' ? 'b-ok' : v === 'fail' ? 'b-bad' : 'b-idle'}`}>{VERDICT[v] ?? v}</span></td>
              <td className="small">{itemDetail(i)}</td>
              <td className="small muted">{i.gate ? t('예', 'yes') : t('아니요', 'no')}</td>
            </tr>)
        })}</tbody>
      </table></div>
      <div className="small muted">{t('“제출 거부”인 항목이 불합격이면 이 장비에서 실험을 제출할 수 없습니다. 다시 검증해 합격하면 풀립니다.',
        'A failed item that refuses a run blocks submissions on this device until a new validation passes.')}</div>
    </section>
  )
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
      <Stages at="result" next={{ text: t('같은 설정으로 다시 돌리거나, 결과를 내보낼 수 있습니다.', 'Run it again with the same settings, or export the result.'),
                                  to: `/compose?from=${j.id}`, label: t('같은 설정으로 새 실험', 'Reuse these settings') }} />
      <div className="head">
        <div><h1 className="row">{t('결과', 'Results')} · {templateName(j.template)} <StatusBadge s={j.state} /> <SimulatedTag on={j.simulated} /></h1>
          <p className="muted">{j.device_name} · {j.culture_label} · {time(j.started_at)} ~ {time(j.ended_at)}</p></div>
        <div className="row">
          {r.previous && <Link className="btn ghost" to={`/jobs/${r.previous.id}/results`}>{t('이전 실행 결과', 'Previous results')}</Link>}
          <Link className="btn ghost" to={`/compose?from=${j.id}`}>{t('같은 설정으로 새 실험', 'Reuse these settings')}</Link>
          <button className="btn ghost" onClick={() => download(api.bundleUrl(j.id), `${j.id}${j.simulated ? '-SIMULATED' : ''}.tar.gz`)}>{t('전체 파일 다운로드', 'Download all files')}</button>
          <Link className="btn" to={`/jobs/${j.id}/share`}>{t('공유·내보내기', 'Share or export')}</Link>
        </div>
      </div>
      {j.simulated && <div className="note">{t('시뮬레이터 데이터입니다. 실제 배양체 결과와 함께 사용하지 마세요. 다운로드한 파일 이름에도 SIMULATED가 표시됩니다.', 'Simulator data. Do not mix it with results from real cultures. Downloaded file names carry SIMULATED too.')}</div>}
      {r.summary?.spec === 'cellenv-validation/1' && <ValidationRecord summary={r.summary} />}
      <FilmRecord job={j} previous={r.previous} />
      <div className="kpis">
        {kpis.map(([k, v]) => (
          <div key={k} className="card kpi"><div className="l">{KPI[k]}</div><div className="v">{num(v)}</div>
            {typeof prev[k] === 'number' && <div className="small muted">{v === prev[k] ? t('이전 실행과 같음', 'same as the previous run') : `${t('이전 실행', 'previous run')} ${num(prev[k])} ${(v as number) > (prev[k] as number) ? '▲' : '▼'}`}</div>}</div>))}
        <div className="card kpi"><div className="l">{t('총 전하 (nC)', 'Total charge (nC)')}</div><div className="v">{num(r.manifest?.total_charge_nc ?? j.charge_nc, 1)}</div></div>
      </div>
      <div className="cols">
        <section className="card stack">
          <h2 style={{ margin: 0 }}>{t('채널 지도', 'Channel map')}</h2>
          {r.heat.values ? <Heatmap values={r.heat.values} stim={r.heat.stim_channels} array={j.provenance?.device?.array}
                                     label={t('채널별 활동', 'Activity per channel')} /> : <div className="muted small">{t('채널별로 표시할 값이 없습니다.', 'There are no values per channel.')}</div>}
          <div className="small muted">{r.heat.kind === 'evoked_spikes_per_trial' ? t('반복당 유발 스파이크', 'Evoked spikes per trial') : t('초당 스파이크', 'Spikes per second')}{r.heat.stim_channels.length > 0 && ` · ${t('주황 테두리: 자극 채널', 'orange border: stimulated channels')}`}</div>
        </section>
        {r.trials.length > 0 && <section className="card stack">
          <h2 style={{ margin: 0 }}>{t('반복별 스파이크 수', 'Spikes per trial')}</h2>
          <Series a={r.trials} b={r.previous?.trials} label={t('반복별 스파이크 수', 'Spikes per trial')} />
          <div className="small muted">{t('파랑: 현재 실행', 'Blue: this run')}{r.previous ? t(', 회색: 같은 배양체의 이전 실행', ', grey: the previous run on the same culture') : ''}</div>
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
          <div className="small muted">{t('적용한 정책', 'Policies applied')}: {j.policy.layers.map((l) => `${ln(l.kind)} ${layerDetail(l.name)}`).join(', ')} · {t('해시', 'fingerprint')} <span className="mono">{short(r.manifest?.safety?.policy.digest, 12)}</span></div>
          <div className="scroll"><table><tbody>{r.audit.map((a) => (
            <tr key={a.seq}><td className="small muted">#{a.seq}</td><td className="small nowrap">{STAGE[a.stage] ?? a.stage}</td>
              <td><StatusBadge s={a.decision} /></td><td className="small">{a.message}</td></tr>))}</tbody></table></div>
          <Link className="small" to={`/audit?job=${j.id}`}>{t('감사 로그에서 보기', 'Open in the audit log')}</Link>
        </section>
      </div>
    </>
  )
}
