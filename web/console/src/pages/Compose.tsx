import { useEffect, useMemo, useRef, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router'
import { api, ApiError, type JobRequest } from '../api/client'
import type { Fix, TemplateInfo, Validation } from '../api/types'
import { useApi } from '../api/useApi'
import { dur, num } from '../app/format'
import { space, type Point } from '../app/space'
import { Timeline } from '../components/culture/Timeline'
import { AllowedSpace } from '../components/experiment/AllowedSpace'
import { ChannelGrid } from '../components/experiment/ChannelGrid'
import { SimulatedTag, STATUS } from '../components/experiment/StatusBadge'
import { ParamForm } from '../components/experiment/ParamForm'
import { SafetyPanel } from '../components/safety/SafetyPanel'
import { useMe } from '../app/Layout'
import { useText } from '../app/text'
import { LOCALE, TEMPLATE_ABOUT, TEMPLATE_TITLE, t, problem } from '../i18n'

function defaults(t: TemplateInfo): Record<string, unknown> {
  const out: Record<string, unknown> = {}
  for (const [k, s] of Object.entries(t.params.properties)) if (s.default !== undefined) out[k] = s.default
  return out
}

/** The pulse in these parameters, or null for a template without one, or while a field is empty. */
function pulse(p: Record<string, unknown>): Point | null {
  const w = p.width_us, a = p.amplitude_ua
  return typeof w === 'number' && typeof a === 'number' && w > 0 && a > 0 ? { width: w, amplitude: a } : null
}

export function Compose() {
  const [q] = useSearchParams()
  const nav = useNavigate()
  const me = useMe()
  const text = useText()
  const templates = useApi(api.templates, [])
  const devices = useApi(api.devices, [], 5000)
  const cultures = useApi(() => api.cultures(), [], 10000)
  const projects = useApi(() => api.policies(), [])
  const [tplId, setTplId] = useState(q.get('template') ?? 'stim_response')
  const [device, setDevice] = useState(q.get('device') ?? 'sim-01')
  const [culture, setCulture] = useState(q.get('culture') ?? '')
  const [project, setProject] = useState('')
  const [params, setParams] = useState<Record<string, unknown>>({})
  const [inputsText, setInputsText] = useState('')
  const [v, setV] = useState<Validation | null>(null)
  const [seen, setSeen] = useState<{ v: Validation; at: Point } | null>(null)   // the last answer with an estimate, and the pulse it was for
  const [active, setActive] = useState<string | null>(null)                      // the run pointed at, in the timeline and in the space
  const [verr, setVerr] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const loadedFrom = useRef<string | null>(null)
  const tpl = templates.data?.find((t) => t.id === tplId)

  // "Run again" / "Fix and resubmit": start from an earlier job
  useEffect(() => {
    const from = q.get('from')
    if (!from || loadedFrom.current === from) return
    loadedFrom.current = from
    api.job(from).then((j) => {
      setTplId(j.template); setDevice(j.device_name ?? 'sim-01'); setCulture(j.culture_label ?? ''); setProject(j.project ?? '')
      // `declared` is the lab's own registration, which the server fills in: carrying a copy of it into a
      // new submission is not the operator saying anything about the device.
      setParams(Object.fromEntries(Object.entries(j.params).filter(([k]) => k !== 'declared')))
      if (Array.isArray(j.params.inputs)) setInputsText(JSON.stringify(j.params.inputs))
    })
  }, [q])
  useEffect(() => {
    if (tpl && loadedFrom.current === null) {
      const d = defaults(tpl)
      if (tpl.params.properties.channels && !d.channels) d.channels = [27, 28]
      if (tpl.params.properties.inputs) { d.inputs = [[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]]; setInputsText(JSON.stringify(d.inputs)) }
      // Start from something that can be submitted: one input channel per value, and the electrodes around the stimulated pair.
      if (tpl.params.properties.input_channels && !d.input_channels) d.input_channels = [27, 28, 35, 36]
      if (tpl.params.properties.sense_channels && !d.sense_channels) d.sense_channels = [19, 20, 35, 36]
      setParams(d)
    }
  }, [tpl])

  const devCultures = useMemo(() => {
    const d = devices.data?.find((x) => x.name === device || x.id === device)
    return (cultures.data ?? []).filter((c) => c.device_id === d?.id)
  }, [devices.data, cultures.data, device])

  const req: JobRequest = useMemo(() => ({ template: tplId, params, device, culture: culture || undefined, project: project || undefined }),
    [tplId, params, device, culture, project])

  // Preflight 300 ms after the last edit.
  useEffect(() => {
    if (!tpl) return
    setBusy(true)
    const t = setTimeout(() => {
      api.validate(req).then((r) => {
        setV(r); setVerr(null)
        const at = pulse({ ...defaults(tpl), ...req.params })
        if (r.estimate && at) setSeen({ v: r, at })
      }, (e: ApiError) => { setV(null); setVerr(problem(e)) }).finally(() => setBusy(false))
    }, 300)
    return () => clearTimeout(t)
  }, [req, tpl])

  // The culture the server picked, when none is chosen, is the one whose history and limits are shown.
  const shown = culture || v?.culture.label || devCultures.find((c) => c.status === 'active')?.label || ''
  const tl = useApi(() => (shown ? api.timeline(shown) : Promise.resolve(null)), [shown], 10000)
  const stack = useApi(() => (tpl && shown ? api.stack({ device, project, template: tplId, culture: shown }) : Promise.resolve(null)), [tpl, device, project, tplId, shown], 10000)
  const at = tpl?.stimulates ? pulse({ ...defaults(tpl), ...params }) : null
  const sp = at && stack.data ? space(stack.data, seen?.v.template.id === tplId ? seen : null, at) : null
  const move = (p: Point) => setParams({ ...params, width_us: p.width, amplitude_ua: p.amplitude })
  const left = v?.budget && v.budget.cap_nc !== null ? v.budget.cap_nc - v.budget.used_nc : null
  const fits = left !== null && v?.estimate?.charge_nc ? Math.max(0, Math.floor(left / v.estimate.charge_nc + 1e-9)) : null
  const past = (tl.data?.days ?? []).flatMap((d) => d.runs).filter((r) => r.template === tplId)

  const chanKey = tpl?.params.properties.channels ? 'channels' : tpl?.params.properties.input_channels ? 'input_channels' : null
  const chosen = chanKey ? (params[chanKey] as number[] | undefined) ?? [] : []
  const blocked = v?.checks.find((c) => c.code === 'CHANNELS')?.blocked_by_policy ?? []
  const fix = (f: Fix) => setParams({ ...params, [f.param]: f.value })
  const dev = devices.data?.find((x) => x.name === device || x.id === device)
  const offline = !!dev && dev.status !== 'online'
  const sim = devices.data?.find((x) => x.kind === 'sim' && x.driver === 'inproc')

  async function submit(target: string) {
    setSubmitting(true)
    try {
      const body = target === device ? req : { ...req, device: target, culture: undefined }
      const job = await api.submit(body)
      nav(`/jobs/${job.id}`)
    } catch (e) { setVerr(problem(e)) } finally { setSubmitting(false) }
  }
  const canSubmit = !!v?.allowed && !busy && !submitting && (me?.can.includes('submit') ?? true)

  return (
    <>
      <div className="head">
        <div><h1 className="row">{t('작업대', 'Workbench')}{shown && ` · ${shown}`} {tl.data && <SimulatedTag on={!!tl.data.culture.simulated} />}</h1>
          <p className="muted">{t('이 배양체가 지금까지 받은 자극을 보면서, 허용 범위 안에서 다음 실험의 값을 정합니다.', 'See what this culture has already received, and pick the values of the next experiment within what is allowed.')}</p></div>
        {left !== null && <div className="left"><b>{Math.max(0, Math.round(left)).toLocaleString(LOCALE)} nC</b>
          <span className="small muted">{t('오늘 더 줄 수 있는 전하', 'still allowed today')}{fits !== null && ` · ${t(`지금 설정으로 ${num(fits)}번 더 실행 가능`, `${num(fits)} more runs like this`)}`}</span></div>}
      </div>
      {tl.data && <section className="card stack">
        <h2 style={{ margin: 0 }}>{t('배양체 자극 이력', 'Culture timeline')}</h2>
        <Timeline key={tl.data.culture.id} data={tl.data} draft={v?.estimate?.charge_nc ?? null} active={active} onActive={setActive} />
      </section>}
      {tl.error && <div className="alert">{tl.error}</div>}
      <div className="grid2">
        <div className="stack">
          <section className="card">
            <h2>{t('템플릿과 대상', 'Template and target')}</h2>
            <div className="form two">
              <label className="field">{t('템플릿', 'Template')}
                <select value={tplId} onChange={(e) => { loadedFrom.current = null; setTplId(e.target.value) }}>
                  {templates.data?.map((t) => <option key={t.id} value={t.id}>{TEMPLATE_TITLE[t.id] ?? (t.title || t.id)}</option>)}
                </select></label>
              <label className="field">{t('장비', 'Device')}
                <select value={device} onChange={(e) => { setDevice(e.target.value); setCulture('') }}>
                  {devices.data?.map((d) => <option key={d.id} value={d.name} disabled={!d.enabled}>
                    {d.name} ({d.driver === 'inproc' ? t('시뮬레이터', 'simulator') : d.status === 'online' ? t('연결됨', 'online') : t('연결 안 됨', 'offline')})</option>)}
                </select></label>
              <label className="field">{t('배양체', 'Culture')}
                <select value={culture} onChange={(e) => setCulture(e.target.value)}>
                  <option value="">{t('자동으로 고르기', 'Pick automatically')}</option>
                  {devCultures.map((c) => <option key={c.id} value={c.label} disabled={c.status !== 'active'}>
                    {c.label} · {c.status !== 'active' ? STATUS[c.status] : t(`오늘 한도의 ${c.budget?.pct ?? 0}% 사용`, `${c.budget?.pct ?? 0}% used today`)}</option>)}
                </select></label>
              <label className="field">{text.projectLabel}
                <select value={project} onChange={(e) => setProject(e.target.value)}>
                  <option value="">{text.projectNone}</option>
                  {projects.data?.projects.map((p) => <option key={p} value={p}>{p}</option>)}
                </select></label>
            </div>
            {tpl && <p className="small muted" style={{ marginBottom: 0 }}><span className="mono">{tpl.id}@{tpl.version}</span> · {TEMPLATE_ABOUT[tpl.id] ?? tpl.description}</p>}
          </section>
          {tpl && (
            <section className="card stack">
              <h2 style={{ margin: 0 }}>{sp ? t('자극 값과 허용 범위', 'Values and what is allowed') : t('설정 값', 'Values')}</h2>
              {sp && at && <AllowedSpace s={sp} at={at} onMove={move} runs={past} active={active} />}
              <ParamForm tpl={tpl} params={params} onChange={setParams} checks={v?.checks ?? []} skip={['channels', 'input_channels', 'inputs', 'declared']} />
              {tpl.params.properties.inputs && (
                <label className="field">{t('입력 벡터 (JSON, 벡터마다 입력 채널 수만큼 0–1 사이 값)', 'Input vectors (JSON, values 0–1, one per input channel)')}
                  <textarea rows={3} className="mono" value={inputsText} onChange={(e) => {
                    setInputsText(e.target.value)
                    try { setParams({ ...params, inputs: JSON.parse(e.target.value) }) } catch { /* keep typing */ }
                  }} /></label>
              )}
              {chanKey && (
                <div className="stack" style={{ gap: 6 }}>
                  <div className="row between"><b>{chanKey === 'channels' ? t('자극 채널', 'Stimulation channels') : t('입력 채널', 'Input channels')} ({t(`${chosen.length}개 선택`, `${chosen.length} selected`)})</b>
                    <span className="small muted">{t('회색은 정책으로 금지된 채널입니다. 클릭하거나, 방향키로 옮겨 스페이스로 고르세요.', 'Grey channels are blocked by policy. Click, or use the arrow keys and space.')}</span></div>
                  <ChannelGrid selected={chosen} blocked={blocked}
                               max={tpl.channels?.max ?? undefined} onChange={(c) => setParams({ ...params, [chanKey]: c })} />
                </div>
              )}
            </section>
          )}
        </div>
        <div className="stack side-panel">
          <SafetyPanel v={v} busy={busy} error={verr} onFix={fix} />
          <section className="card stack">
            <div className="small">
              {v && !v.allowed ? t('안전 패널에 표시된 항목을 고치면 제출할 수 있습니다.', 'Fix what the safety panel lists, then you can submit.') : v?.queue && dev ? <>{t(`제출하면 ${dev.name} 대기열의 ${v.queue.position}번째가 됩니다`, `On submit: position ${v.queue.position} in the ${dev.name} queue`)}{v.queue.score != null && v.queue.ahead > 0 ? ` (${t(`배양체 점수 ${v.queue.score.toFixed(2)}`, `culture score ${v.queue.score.toFixed(2)}`)})` : ''} · {offline ? t('장비가 연결되면 시작', 'starts once the device is connected') : v.queue.wait_s ? t(`약 ${dur(v.queue.wait_s)} 뒤 시작`, `starts in about ${dur(v.queue.wait_s)}`) : t('곧 시작', 'starts soon')} · {t('소요 시간', 'takes')} {dur(v.estimate?.duration_s)}</>
                : t('안전 검사 결과를 기다리고 있습니다.', 'Waiting for the safety check.')}
            </div>
            <div className="row">
              {sim && dev?.id !== sim.id && <button className="btn ghost" disabled={busy || submitting} onClick={() => submit(sim.name)}>{t('시뮬레이터에서 먼저 실행', 'Run on the simulator first')}</button>}
              <button className="btn" disabled={!canSubmit} onClick={() => submit(device)}>
                {v && !v.allowed ? t('제출할 수 없음', 'Cannot submit') : t(`${device}에 제출`, `Submit to ${device}`)}</button>
            </div>
          </section>
        </div>
      </div>
    </>
  )
}
