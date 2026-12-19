import { useEffect, useRef, useState } from 'react'
import { Link, useParams } from 'react-router'
import { api, streamEvents } from '../api/client'
import type { Job, JobEvent } from '../api/types'
import { useApi } from '../api/useApi'
import { dur, time } from '../app/format'
import { Bars } from '../components/charts/Series'
import { SimulatedTag, StatusBadge } from '../components/experiment/StatusBadge'
import { reason } from '../i18n/ko'

const STEPS = ['제출', '사전 판정', '대기열', '장비 승인', '실행', '결과 전달']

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

const EVENT_KO: Record<string, (d: Record<string, unknown>) => string> = {
  state: (d) => `상태 → ${d.state}${d.code ? ` (${d.code})` : ''}${d.device ? ` · ${d.device}` : ''}`,
  progress: (d) => `${d.phase === 'recording' ? '기록' : '반복'} ${d.done}/${d.total}`,
  trial: (d) => `반복 ${Number(d.i) + 1}: 스파이크 ${d.spikes}`,
  cancel_requested: (d) => `${d.by}님이 중단 요청`,
  health: (d) => `배양체 건강 점수 갱신: ${Number(d.health).toFixed(2)}`,
}

export function JobDetail() {
  const { id = '' } = useParams()
  const { data: job, reload, setData } = useApi(() => api.job(id), [id])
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

  if (!job) return <div className="muted">불러오는 중…</div>
  const steps = stepState(job)
  const lastTrial = [...events].reverse().find((e) => e.kind === 'trial')
  const counts = (lastTrial?.data.counts as number[] | undefined) ?? null
  const stim = ((job.params.channels ?? job.params.input_channels) as number[] | undefined) ?? []
  const pct = job.progress ? (100 * job.progress.done) / Math.max(job.progress.total, 1) : job.state === 'COMPLETED' ? 100 : 0
  const live = ['QUEUED', 'ASSIGNED', 'RUNNING'].includes(job.state)
  const r = reason(job.code)

  async function cancel() {
    setData(await api.cancel(id, cancelReason))
    dlg.current?.close()
  }

  return (
    <>
      <div className="crumb"><Link to="/jobs">작업</Link> / {job.id}</div>
      <div className="head">
        <div>
          <h1 className="row">{job.template} <span className="mono muted">v{job.template_version}</span> <StatusBadge s={job.state} /> <SimulatedTag on={job.simulated} /></h1>
          <p className="muted">{job.device_name} · {job.culture_label}{job.project ? ` · 프로젝트 ${job.project}` : ''} · 제출 {time(job.created_at)}</p>
        </div>
        <div className="row">
          {live && <button className="btn danger" disabled={job.cancel_requested} onClick={() => dlg.current?.showModal()}>{job.cancel_requested ? '중단 요청됨' : '중단'}</button>}
          <Link className="btn ghost" to={`/compose?from=${job.id}`}>같은 설정으로 다시</Link>
          {job.manifest && <Link className="btn" to={`/jobs/${job.id}/results`}>결과 보기</Link>}
        </div>
      </div>

      <section className="card">
        <div className="steps">{STEPS.map((s, i) => <div key={s} className={`step ${steps[i]}`}>{i + 1}. {s}</div>)}</div>
      </section>

      {r && job.state !== 'COMPLETED' && (
        <div className="alert"><div><b>{job.code}</b> · {r.text} {r.fix && <span>{r.fix}</span>}<div className="small">{job.error}</div></div>
          {job.state === 'REJECTED' && <Link className="btn sm" to={`/compose?from=${job.id}`}>수정해서 다시 제출</Link>}</div>
      )}

      <div className="grid2">
        <div className="stack">
          <section className="card stack">
            <div className="row between"><h2 style={{ margin: 0 }}>진행</h2>
              <span className="small muted">{job.progress ? `${job.progress.done}/${job.progress.total}` : ''} · 예상 {dur(job.estimate_s)}</span></div>
            <div className="bar" role="progressbar" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100}><div style={{ width: `${pct}%` }} /></div>
            {job.state === 'QUEUED' && job.queue && <div className="small muted">대기열 {job.queue.position}번째 · 예상 대기 {dur(job.queue.wait_s)}{job.queue.culture_rest_s ? ` (배양체 휴식 ${dur(job.queue.culture_rest_s)} 남음)` : ''}</div>}
            {counts ? (<><div className="small muted">마지막 반복의 채널별 스파이크 (주황: 자극 채널)</div><Bars values={counts} highlight={stim} /></>)
              : <div className="small muted">{job.state === 'RUNNING' ? '첫 반복을 기다리는 중' : '채널별 실시간 값 없음'}</div>}
          </section>
          <section className="card">
            <h2>이벤트</h2>
            <table><tbody>{[...events].reverse().slice(0, 60).map((e) => (
              <tr key={e.seq}><td className="small muted" style={{ width: 150 }}>{time(e.ts)}</td>
                <td className="small">{EVENT_KO[e.kind]?.(e.data) ?? `${e.kind} ${JSON.stringify(e.data)}`}</td></tr>))}</tbody></table>
          </section>
        </div>
        <aside className="stack">
          <section className="card stack">
            <h2 style={{ margin: 0 }}>장비 상태</h2>
            <div className="small">장비 {job.device_name} · 배양체 {job.culture_label}</div>
            <div className="small muted">배정 {time(job.assigned_at)} · 장비 승인 {time(job.acked_at)}</div>
            <div className="small muted">시작 {time(job.started_at)} · 종료 {time(job.ended_at)}</div>
            {job.lease_until && <div className="small muted">예약 종료 {time(job.lease_until)} (넘으면 장비가 스스로 멈춤)</div>}
          </section>
          <section className="card stack">
            <h2 style={{ margin: 0 }}>값</h2>
            <pre>{JSON.stringify(job.params, null, 2)}</pre>
            <div className="small muted">정책 digest <span className="mono">{job.policy.digest?.slice(0, 16)}</span></div>
            {job.provenance && (
              <div className="small muted">
                실행 기록: 배양체 {job.provenance.culture.label}
                {job.provenance.culture.div_days !== null && ` · DIV ${job.provenance.culture.div_days.toFixed(1)}일`}
                {` · 직전 자극 오늘 ${job.provenance.stimulation_before_nc.today} nC, 어제 ${job.provenance.stimulation_before_nc.yesterday} nC`}
                {job.provenance.device.agent_version && ` · 에이전트 ${job.provenance.device.agent_version}`}
              </div>)}
          </section>
        </aside>
      </div>

      <dialog ref={dlg} aria-labelledby="cancel-title">
        <h2 id="cancel-title">실행을 중단할까요?</h2>
        <p className="small">{job.state === 'QUEUED' ? '대기열에서 바로 빠집니다.' : '다음 자극 사이에 멈춥니다. 그때까지의 기록과 감사 로그는 남습니다. 같은 배양체에서 자동으로 다시 실행하지 않습니다.'}</p>
        <label className="field">사유 (선택)<input value={cancelReason} onChange={(e) => setCancelReason(e.target.value)} /></label>
        <div className="row" style={{ justifyContent: 'flex-end', marginTop: 14 }}>
          <button className="btn ghost" onClick={() => dlg.current?.close()}>계속 실행</button>
          <button className="btn danger" onClick={cancel}>중단</button>
        </div>
      </dialog>
    </>
  )
}
