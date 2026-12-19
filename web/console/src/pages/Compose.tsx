import { useEffect, useMemo, useRef, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router'
import { api, ApiError, type JobRequest } from '../api/client'
import type { Fix, TemplateInfo, Validation } from '../api/types'
import { useApi } from '../api/useApi'
import { dur } from '../app/format'
import { ChannelGrid } from '../components/experiment/ChannelGrid'
import { ParamForm } from '../components/experiment/ParamForm'
import { SafetyPanel } from '../components/safety/SafetyPanel'
import { useMe } from '../app/Layout'
import { useText } from '../app/text'
import { TEMPLATE_TITLE, t } from '../i18n'

function defaults(t: TemplateInfo): Record<string, unknown> {
  const out: Record<string, unknown> = {}
  for (const [k, s] of Object.entries(t.params.properties)) if (s.default !== undefined) out[k] = s.default
  return out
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
  const [culture, setCulture] = useState('')
  const [project, setProject] = useState('')
  const [params, setParams] = useState<Record<string, unknown>>({})
  const [inputsText, setInputsText] = useState('')
  const [v, setV] = useState<Validation | null>(null)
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
      setParams(j.params)
      if (Array.isArray(j.params.inputs)) setInputsText(JSON.stringify(j.params.inputs))
    })
  }, [q])
  useEffect(() => {
    if (tpl && loadedFrom.current === null) {
      const d = defaults(tpl)
      if (tpl.params.properties.channels && !d.channels) d.channels = [27, 28]
      if (tpl.params.properties.inputs) { d.inputs = [[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]]; setInputsText(JSON.stringify(d.inputs)) }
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
      api.validate(req).then((r) => { setV(r); setVerr(null) }, (e: ApiError) => { setV(null); setVerr(e.message) }).finally(() => setBusy(false))
    }, 300)
    return () => clearTimeout(t)
  }, [req, tpl])

  const chanKey = tpl?.params.properties.channels ? 'channels' : tpl?.params.properties.input_channels ? 'input_channels' : null
  const blocked = v?.checks.find((c) => c.code === 'CHANNELS')?.blocked_by_policy ?? []
  const fix = (f: Fix) => setParams({ ...params, [f.param]: f.value })
  const dev = devices.data?.find((x) => x.name === device || x.id === device)
  const sim = devices.data?.find((x) => x.kind === 'sim' && x.driver === 'inproc')

  async function submit(target: string) {
    setSubmitting(true)
    try {
      const body = target === device ? req : { ...req, device: target, culture: undefined }
      const job = await api.submit(body)
      nav(`/jobs/${job.id}`)
    } catch (e) { setVerr((e as Error).message) } finally { setSubmitting(false) }
  }
  const canSubmit = !!v?.allowed && !busy && !submitting && (me?.can.includes('submit') ?? true)

  return (
    <>
      <div className="head">
        <div><h1>{t('실험 작성', 'New experiment')}</h1><p className="muted">{t('템플릿을 고르고 값을 바꾸면, 오른쪽 안전 패널이 제출 전에 바로 판정합니다.', 'Pick a template and change the values; the safety panel on the right checks them before you submit.')}</p></div>
        <Link className="btn ghost" to="/">{t('취소', 'Cancel')}</Link>
      </div>
      <div className="grid2">
        <div className="stack">
          <section className="card">
            <h2>{t('1. 템플릿과 대상', '1. Template and target')}</h2>
            <div className="form">
              <label className="field">{t('템플릿', 'Template')}
                <select value={tplId} onChange={(e) => { loadedFrom.current = null; setTplId(e.target.value) }}>
                  {templates.data?.map((t) => <option key={t.id} value={t.id}>{t.id} v{t.version} · {TEMPLATE_TITLE[t.id] ?? t.title}</option>)}
                </select></label>
              <label className="field">{t('장비', 'Device')}
                <select value={device} onChange={(e) => { setDevice(e.target.value); setCulture('') }}>
                  {devices.data?.map((d) => <option key={d.id} value={d.name} disabled={!d.enabled}>
                    {d.name} ({d.driver === 'inproc' ? t('시뮬레이터', 'simulator') : d.status === 'online' ? t('연결됨', 'online') : t('연결 안 됨', 'offline')})</option>)}
                </select></label>
              <label className="field">{t('배양체', 'Culture')}
                <select value={culture} onChange={(e) => setCulture(e.target.value)}>
                  <option value="">{t('자동 선택', 'Pick automatically')}</option>
                  {devCultures.map((c) => <option key={c.id} value={c.label} disabled={c.status !== 'active'}>
                    {c.label} · {c.status !== 'active' ? c.status : t(`오늘 예산 ${c.budget?.pct ?? 0}% 사용`, `${c.budget?.pct ?? 0}% of today's budget used`)}</option>)}
                </select></label>
              <label className="field">{text.projectLabel}
                <select value={project} onChange={(e) => setProject(e.target.value)}>
                  <option value="">{text.projectNone}</option>
                  {projects.data?.projects.map((p) => <option key={p} value={p}>{p}</option>)}
                </select></label>
            </div>
            {tpl && <p className="small muted" style={{ marginBottom: 0 }}>{tpl.description}</p>}
          </section>
          {tpl && (
            <section className="card stack">
              <h2 style={{ margin: 0 }}>{t('2. 값', '2. Values')}</h2>
              <ParamForm tpl={tpl} params={params} onChange={setParams} checks={v?.checks ?? []} skip={['channels', 'input_channels', 'inputs']} />
              {tpl.params.properties.inputs && (
                <label className="field">{t('입력 벡터 (JSON, 0–1 값, 벡터마다 입력 채널 수만큼)', 'Input vectors (JSON, values 0–1, one per input channel)')}
                  <textarea rows={3} className="mono" value={inputsText} onChange={(e) => {
                    setInputsText(e.target.value)
                    try { setParams({ ...params, inputs: JSON.parse(e.target.value) }) } catch { /* keep typing */ }
                  }} /></label>
              )}
              {chanKey && (
                <div className="stack" style={{ gap: 6 }}>
                  <div className="row between"><b>{chanKey === 'channels' ? t('자극 채널', 'Stimulation channels') : t('입력 채널', 'Input channels')} ({((params[chanKey] as number[]) ?? []).length} {t('개 선택', 'selected')})</b>
                    <span className="small muted">{t('회색: 정책상 금지 채널 · 클릭하거나 방향키와 스페이스로 선택', 'grey: blocked by policy · click, or use the arrow keys and space')}</span></div>
                  <ChannelGrid selected={(params[chanKey] as number[]) ?? []} blocked={blocked}
                               max={tpl.channels?.max ?? undefined} onChange={(c) => setParams({ ...params, [chanKey]: c })} />
                </div>
              )}
            </section>
          )}
          <section className="card row between">
            <div className="small">
              {v?.queue && dev ? <>{t(`제출하면 ${dev.name} 대기열 ${v.queue.position}번째`, `On submit: position ${v.queue.position} in the ${dev.name} queue`)} · {t('예상 시작', 'expected start')} {v.queue.wait_s ? t(`약 ${dur(v.queue.wait_s)} 뒤`, `in about ${dur(v.queue.wait_s)}`) : t('곧', 'soon')} · {t('실행', 'run')} {dur(v.estimate?.duration_s)}</>
                : t('판정을 기다리는 중', 'Waiting for the check')}
            </div>
            <div className="row">
              {sim && dev?.id !== sim.id && <button className="btn ghost" disabled={busy || submitting} onClick={() => submit(sim.name)}>{t('시뮬레이터로 먼저 실행', 'Run on the simulator first')}</button>}
              <button className="btn" disabled={!canSubmit} onClick={() => submit(device)}>
                {v && !v.allowed ? t('제출 불가: 안전 패널 확인', 'Cannot submit: see the safety panel') : t(`${device}에 제출`, `Submit to ${device}`)}</button>
            </div>
          </section>
        </div>
        <SafetyPanel v={v} busy={busy} error={verr} onFix={fix} />
      </div>
    </>
  )
}
