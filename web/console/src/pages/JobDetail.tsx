import { Fragment, useEffect, useRef, useState } from 'react'
import { Link, useParams } from 'react-router'
import { api, streamEvents } from '../api/client'
import type { Job, JobEvent } from '../api/types'
import { useApi } from '../api/useApi'
import { dur, num, PARAM_UNIT, short, time } from '../app/format'
import { windowsOf } from '../app/windows'
import { Bars } from '../components/charts/Series'
import { DescriptionText } from '../components/experiment/CultureDescription'
import { Denied } from '../components/experiment/Denied'
import { Stages, stageOf } from '../components/experiment/Stages'
import { Windows } from '../components/experiment/Windows'
import { SimulatedTag, StatusBadge } from '../components/experiment/StatusBadge'
import { CHOICE, PARAM, reason, STATE, t, templateName } from '../i18n'

const STEPS = [t('제출', 'Submitted'), t('사전 검사', 'Preflight'), t('대기열', 'Queue'), t('장비 검사', 'Device check'), t('실행', 'Run'), t('결과 전달', 'Result')]

function stepState(j: Job): ('done' | 'now' | 'fail' | '')[] {
  const s: ('done' | 'now' | 'fail' | '')[] = ['done', '', '', '', '', '']
  if (j.state === 'REJECTED' && !j.assigned_at) { s[1] = 'fail'; return s }
  s[1] = 'done'
  if (j.state === 'QUEUED') { s[2] = 'now'; return s }
  if (j.state === 'CANCELLED' && !j.assigned_at) { s[2] = 'fail'; return s }
  s[2] = 'done'
  if (j.state === 'ASSIGNED') { s[3] = 'now'; return s }
  if (j.state === 'REJECTED') { s[3] = 'fail'; return s }
  s[3] = 'done'
  if (j.state === 'RUNNING') { s[4] = 'now'; return s }
  s[4] = j.state === 'COMPLETED' ? 'done' : 'fail'
  s[5] = j.state === 'COMPLETED' ? 'done' : ''
  return s
}

const EVENT: Record<string, (d: Record<string, unknown>) => string> = {
  state: (d) => `${STATE[String(d.state)] ?? d.state}${d.code ? `: ${reason(String(d.code))?.text}` : ''}${d.device ? ` · ${d.device}` : ''}`,
  progress: (d) => `${d.phase === 'recording' ? t('기록', 'recording') : t('반복', 'trial')} ${d.done}/${d.total}`,
  trial: (d) => t(`반복 ${Number(d.i) + 1}회째: 스파이크 ${d.spikes}개`, `Trial ${Number(d.i) + 1}: ${d.spikes} spikes`),
  cancel_requested: (d) => t(`${d.by} 님이 중단 요청`, `${d.by} asked to stop`),
  hold: (d) => t(`배양체 활동이 ${Math.round(Number(d.drop) * 100)}% 감소해 이 배양체에서 템플릿 보류`, `Activity fell ${Math.round(Number(d.drop) * 100)}%: template held on this culture`),
  health: (d) => t(`배양체 건강 점수: ${Number(d.health).toFixed(2)}`, `Culture health score: ${Number(d.health).toFixed(2)}`),
}

function value(k: string, v: unknown): string {
  if (typeof v === 'boolean') return v ? t('예', 'yes') : t('아니요', 'no')
  if (Array.isArray(v) && v.some(Array.isArray)) return JSON.stringify(v)
  // A parameter can be an object -- the spec a lab declared for a device -- and `${v}` made that
  // `[object Object]` on the screen.
  if (v !== null && typeof v === 'object' && !Array.isArray(v)) {
    // A list of objects inside it -- the electrodes of a device spec -- is a count on the screen: sixty-one
    // rows of coordinates say nothing a reader of this page wants, and `${v}` made each `[object Object]`.
    const inline = (inner: unknown): string =>
      Array.isArray(inner)
        ? inner.some((x) => x !== null && typeof x === 'object')
          ? t(`${inner.length}개`, `${inner.length} entries`)
          : inner.join(', ')
        : String(inner)
    return Object.entries(v as Record<string, unknown>)
      .map(([key, inner]) => `${PARAM[key] ?? key}: ${inline(inner)}`)
      .join(' · ')
  }
  const u = PARAM_UNIT[k] ?? ''
  return `${typeof v === 'string' ? CHOICE[v] ?? v : num(v)}${/^[a-zµ]/i.test(u) ? ' ' : ''}${u}`
}

export function JobDetail() {
  const { id = '' } = useParams()
  const { data: job, reload, setData } = useApi(() => api.job(id), [id])
  const devices = useApi(api.devices, [], 10000)
  const [events, setEvents] = useState<JobEvent[]>([])
  const dlg = useRef<HTMLDialogElement>(null)
  const [cancelReason, setCancelReason] = useState('')

  useEffect(() => {
    const ctl = new AbortController()
    setEvents([])
    // The stream first replays every past event; refetch the job at most every 500 ms, not once per event.
    let timer: ReturnType<typeof setTimeout> | null = null
    const soon = () => { if (!timer) timer = setTimeout(() => { timer = null; reload() }, 500) }
    streamEvents(id, -1, (ev) => {
      setEvents((xs) => [...xs, ev])
      if (ev.kind === 'state' || ev.kind === 'progress' || ev.kind === 'cancel_requested' || ev.kind === 'health') soon()
    }, ctl.signal).then(() => reload(), () => {})
    return () => { ctl.abort(); if (timer) clearTimeout(timer) }
  }, [id, reload])

  if (!job) return <div className="muted">{t('불러오는 중…', 'Loading…')}</div>
  const steps = stepState(job)
  const lastTrial = [...events].reverse().find((e) => e.kind === 'trial')
  const windows = windowsOf(events)
  const counts = (lastTrial?.data.counts as number[] | undefined) ?? null
  const stim = ((job.params.channels ?? job.params.input_channels) as number[] | undefined) ?? []
  const pct = job.progress ? (100 * job.progress.done) / Math.max(job.progress.total, 1) : job.state === 'COMPLETED' ? 100 : 0
  const live = ['QUEUED', 'ASSIGNED', 'RUNNING'].includes(job.state)
  const r = reason(job.code)
  const offline = devices.data?.some((d) => d.id === job.device_id && d.status !== 'online') ?? false

  async function cancel() {
    setData(await api.cancel(id, cancelReason))
    dlg.current?.close()
  }

  return (
    <>
      <div className="crumb"><Link to="/jobs">{t('실행 기록', 'Runs')}</Link> / {job.id}</div>
      <Stages at={stageOf(job)} done={!live && !job.manifest}
              next={job.state === 'QUEUED' ? { text: offline ? t('장비가 연결되면 시작합니다.', 'It starts once the device is connected.') : t('차례가 되면 시작합니다. 할 일은 없습니다.', 'It starts when its turn comes. Nothing to do.') }
                : live ? { text: t('실행 중입니다. 중단은 언제든 누를 수 있습니다.', 'Running. Stop is always available.') }
                : job.manifest ? { text: t('결과를 확인하세요.', 'Read the results.'), to: `/jobs/${job.id}/results`, label: t('결과 보기', 'Results') }
                : job.state === 'REJECTED' ? { text: t('거부된 이유를 고쳐 다시 제출하세요.', 'Fix what it was refused for and submit again.'), to: `/compose?from=${job.id}`, label: t('같은 설정으로 새 실험', 'Reuse these settings') }
                : { text: t('이 실행은 결과 없이 끝났습니다.', 'This run ended without a result.'), to: `/compose?from=${job.id}`, label: t('같은 설정으로 새 실험', 'Reuse these settings') }} />
      <div className="head">
        <div>
          <h1 className="row">{templateName(job.template)} <StatusBadge s={job.state} /> <SimulatedTag on={job.simulated} /></h1>
          <p className="muted"><span className="mono">{job.template}@{job.template_version}</span> · {job.device_name} · {job.culture_label}{job.project ? ` · ${t('프로젝트', 'project')} ${job.project}` : ''} · {t('제출', 'submitted')} {time(job.created_at)}</p>
        </div>
        <div className="row">
          {live && <button className="btn danger" disabled={job.cancel_requested} onClick={() => dlg.current?.showModal()}>{job.cancel_requested ? t('중단 요청함', 'Stop requested') : t('중단', 'Stop')}</button>}
          <Link className="btn ghost" to={`/compose?from=${job.id}`}>{t('같은 설정으로 새 실험', 'Reuse these settings')}</Link>
          {job.manifest && <Link className="btn" to={`/jobs/${job.id}/results`}>{t('결과 보기', 'Results')}</Link>}
        </div>
      </div>

      <section className="card">
        <div className="steps">{STEPS.map((s, i) => <div key={s} className={`step ${steps[i]}`}>{i + 1}. {s}</div>)}</div>
      </section>

      {r && job.state !== 'COMPLETED' && (
        <div className="alert"><div><b>{r.text}</b> {r.fix}<Denied job={job} /></div>
          {job.state === 'REJECTED' && <Link className="btn sm" to={`/compose?from=${job.id}`}>{t('수정 후 다시 제출', 'Fix and resubmit')}</Link>}</div>
      )}

      <div className="grid2">
        <div className="stack">
          <section className="card stack">
            <div className="row between"><h2 style={{ margin: 0 }}>{t('진행', 'Progress')}</h2>
              <span className="small muted">{job.progress && `${num(job.progress.done)}/${num(job.progress.total)} · `}{t('예상 소요 시간', 'expected time')} {dur(job.estimate_s)}</span></div>
            <div className="bar" role="progressbar" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100}><div style={{ width: `${pct}%` }} /></div>
            {job.state === 'QUEUED' && job.queue && <div className="small muted">{t(`대기 순서 ${job.queue.position}번`, `Position ${job.queue.position} in the queue`)}{job.queue.score != null && job.queue.position > 1 ? ` (${t(`배양체 점수 ${job.queue.score.toFixed(2)}`, `culture score ${job.queue.score.toFixed(2)}`)})` : ''} · {offline ? t(`${job.device_name} 장비 연결 대기 중. 연결되면 시작합니다`, `${job.device_name} is not connected. The run starts once it is`) : job.queue.held ? t('템플릿 보류 중. 운영자가 해제하면 시작합니다', 'The template is on hold. The run starts once an operator releases it') : job.queue.wait_s ? t(`약 ${dur(job.queue.wait_s)} 후 시작`, `starts in about ${dur(job.queue.wait_s)}`) : t('곧 시작', 'starts soon')}{job.queue.culture_rest_s ? ` (${t(`배양체 휴식이 ${dur(job.queue.culture_rest_s)} 남음`, `culture rests ${dur(job.queue.culture_rest_s)} more`)})` : ''}</div>}
            {windows.length > 0 && (
              <><div className="small muted">{t('창마다 전극이 본 스파이크, 창별 합계, 장비의 왕복 시간', 'What each electrode saw per window, the window totals, and the device round trip')}</div>
                <Windows windows={windows} stim={stim} limit_ms={(job.params.decide_every_ms as number | null) ?? null} /></>
            )}
            {counts ? (<><div className="small muted">{t('마지막 반복의 채널별 스파이크 수 (주황: 자극 채널)', 'Spikes per channel in the last trial (orange: stimulated)')}</div><Bars values={counts} highlight={stim} /></>)
              : <div className="small muted">{job.state === 'RUNNING' ? t('첫 반복 결과를 기다리는 중입니다.', 'Waiting for the first trial.') : live ? t('실행이 시작되면 채널별 스파이크 수가 표시됩니다.', 'Spikes per channel appear here once the run starts.') : t('채널별로 표시할 기록이 없습니다.', 'There are no records per channel.')}</div>}
          </section>
          <section className="card">
            <h2>{t('처리 이력', 'History')}</h2>
            <table><tbody>{[...events].reverse().filter((e) => e.kind !== 'progress' && e.kind !== 'window' && (e.kind !== 'trial' || e === lastTrial)).slice(0, 60).map((e) => (
              <tr key={e.seq}><td className="small muted nowrap" style={{ width: 150 }}>{time(e.ts)}</td>
                <td className="small">{EVENT[e.kind]?.(e.data) ?? `${e.kind} ${JSON.stringify(e.data)}`}</td></tr>))}</tbody></table>
          </section>
        </div>
        <aside className="stack">
          <section className="card stack">
            <h2 style={{ margin: 0 }}>{t('실행 정보', 'Run details')}</h2>
            <dl className="kv">
              <dt>{t('장비', 'Device')}</dt><dd>{job.device_name}</dd>
              <dt>{t('배양체', 'Culture')}</dt><dd>{job.culture_label}</dd>
              {([[t('배정', 'Assigned'), job.assigned_at], [t('장비 검사', 'Device check'), job.acked_at], [t('시작', 'Started'), job.started_at], [t('종료', 'Ended'), job.ended_at]] as const)
                .filter(([, at]) => at).map(([label, at]) => <Fragment key={label}><dt>{label}</dt><dd>{time(at)}</dd></Fragment>)}
              {job.lease_until && live && <><dt>{t('예약 종료', 'Reserved until')}</dt><dd>{time(job.lease_until)}<div className="small muted">{t('이 시각이 지나면 장비가 자동으로 중단됩니다.', 'The device stops by itself after that.')}</div></dd></>}
            </dl>
          </section>
          <section className="card stack">
            <h2 style={{ margin: 0 }}>{t('설정 값', 'Settings')}</h2>
            <dl className="kv">{Object.entries(job.params).map(([k, v]) => <Fragment key={k}><dt>{PARAM[k] ?? k}</dt><dd>{value(k, v)}</dd></Fragment>)}</dl>
          </section>
          <section className="card stack">
            <h2 style={{ margin: 0 }}>{t('제출 시점 조건', 'Conditions at submission')}</h2>
            <dl className="kv">
              <dt>{t('정책 해시', 'Policy fingerprint')}</dt><dd className="mono">{short(job.policy.digest, 16)}</dd>
              {job.study_id && <>
                <dt>{t('연구', 'Study')}</dt><dd><Link to="/studies">{t('사전등록된 연구', 'A preregistered study')}</Link></dd>
                <dt>{t('배정된 군', 'Arm')}</dt><dd>{job.arm}{job.provenance?.study?.digest && <> · <span className="mono">{short(job.provenance.study.digest, 12)}</span></>}</dd>
              </>}
              {job.provenance && <>
                {job.provenance.culture.description && <><dt>{t('배양체 설명', 'About the culture')}</dt><dd><DescriptionText d={job.provenance.culture.description} /></dd></>}
                {job.provenance.culture.div_days !== null && <><dt>{t('배양 일수 (DIV)', 'Days in vitro')}</dt><dd>{t(`${job.provenance.culture.div_days.toFixed(1)}일`, job.provenance.culture.div_days.toFixed(1))}</dd></>}
                <dt>{t('당일 이전 사용 전하', 'Charge earlier that day')}</dt><dd>{num(job.provenance.stimulation_before_nc.today, 1)} nC</dd>
                <dt>{t('전일 사용 전하', 'Charge the day before')}</dt><dd>{num(job.provenance.stimulation_before_nc.yesterday, 1)} nC</dd>
                {job.provenance.device.agent_version && <><dt>{t('에이전트 버전', 'Agent version')}</dt><dd>{job.provenance.device.agent_version}</dd></>}
              </>}
            </dl>
          </section>
        </aside>
      </div>

      <dialog ref={dlg} aria-labelledby="cancel-title">
        <h2 id="cancel-title">{t('실행을 중단할까요?', 'Stop this run?')}</h2>
        <p className="small">{job.state === 'QUEUED' ? t('대기열에서 즉시 제거되며 실행되지 않습니다.', 'It is removed from the queue and will not run.') : t('기록 중에도 몇 초 안에, 다음 자극 전에 중단됩니다. 중단 시점까지의 결과와 감사 기록은 보존되며 자동으로 다시 실행되지 않습니다.', 'It stops within seconds even mid-recording, and before the next pulse. Records and the audit log up to then are kept. It is not rerun on the same culture automatically.')}</p>
        <label className="field">{t('사유 (선택)', 'Reason (optional)')}<input value={cancelReason} onChange={(e) => setCancelReason(e.target.value)} /></label>
        <div className="row" style={{ justifyContent: 'flex-end', marginTop: 14 }}>
          <button className="btn ghost" onClick={() => dlg.current?.close()}>{t('계속 실행', 'Keep it')}</button>
          <button className="btn danger" onClick={cancel}>{t('중단', 'Stop')}</button>
        </div>
      </dialog>
    </>
  )
}
