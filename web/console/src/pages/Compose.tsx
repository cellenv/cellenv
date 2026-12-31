import { useEffect, useMemo, useRef, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router'
import { api, ApiError, type JobRequest } from '../api/client'
import type { Fix, Study, TemplateInfo, Validation } from '../api/types'
import { useApi } from '../api/useApi'
import { dur, num } from '../app/format'
import { pitchOf, type Site } from '../app/array'
import { space, type Point } from '../app/space'
import { type Film, middle, type Placement, place, spread } from '../app/film'
import { Timeline } from '../components/culture/Timeline'
import { AllowedSpace } from '../components/experiment/AllowedSpace'
import { ChannelGrid } from '../components/experiment/ChannelGrid'
import { FilmBoard } from '../components/experiment/FilmBoard'
import { Stages } from '../components/experiment/Stages'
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

/** A film for this template: one hole per channel the parameters ask for, in a row at the array's pitch.
 *
 *  A film is the lab's own drawing in the end, and 1.1 has no editor for one yet; this is a starting point
 *  that can be moved, turned and nudged hole by hole, which is what places a plan on an array. The holes
 *  are laid out from the origin so that the placement, and not the film, says where it sits.
 */
/** A film to start from: one hole per channel the template asks for, laid out in a block per parameter.
 *
 * The roles come from the template rather than from the parameter's name, because a hole's purpose is the
 * one thing the schema cannot say -- both parameters are lists of integers -- and a hole in the wrong one
 * is refused by the server. */
function filmFor(params: NonNullable<TemplateInfo['channel_params']>, counts: Record<string, number>,
                 pitch: number, sites: Site[] = []): Film {
  const holes: Film['holes'] = []
  const total = params.reduce((a, spec) => a + (counts[spec.param] ?? 1), 0)
  // The array's own electrodes where there are any, so the first film fits a probe as well as a grid.
  const seats = spread(sites, total)
  let seat = 0, row = 0
  for (const spec of params) {
    const n = counts[spec.param] ?? 1
    const wide = Math.ceil(Math.sqrt(n))
    for (let i = 0; i < n; i++, seat++) {
      const [x, y] = seats[seat] ?? [(i % wide) * pitch, (Math.floor(i / wide) + row) * pitch]
      holes.push({ id: `${spec.role === 'stim' ? 's' : 'o'}${i + 1}`, param: spec.param, role: spec.role,
                   x_um: Math.round(x * 1000) / 1000, y_um: Math.round(y * 1000) / 1000 })
    }
    row += Math.ceil(n / wide) + 1
  }
  return { holes }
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
  // The placement limit is the lab's, not this screen's: a limit drawn here that the gateway does not
  // hold to would call a film fine and then have the submission refused.
  const env = useApi(api.environment, [])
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
  const [byFilm, setByFilm] = useState(false)                                    // channels from a film, not by number
  const [from, setFrom] = useState<Film | null>(null)                            // the film of a run being repeated
  const filmTpl = useRef<string | null>(null)       // the template the film on the board was made for
  const kept = useRef(false)                        // a placement carried in from a run, not to be re-laid
  const laidOn = useRef<string | null>(null)        // the device whose middle the film was laid over
  const [spot, setSpot] = useState<Placement>({ x_um: 0, y_um: 0, rotation_deg: 0 })
  const loadedFrom = useRef<string | null>(null)
  const loadedStudy = useRef<string | null>(null)
  const studyId = q.get('study')
  const [study, setStudy] = useState<Study | null>(null)
  const tpl = templates.data?.find((t) => t.id === tplId)

  // "Run again" / "Fix and resubmit": start from an earlier job
  useEffect(() => {
    const from = q.get('from')
    if (!from || loadedFrom.current === from) return
    loadedFrom.current = from
    api.job(from).then((j) => {
      setTplId(j.template); setDevice(j.device_name ?? 'sim-01'); setCulture(j.culture_label ?? ''); setProject(j.project ?? '')
      // `declared` is the lab's own registration and `placement` is where the server worked out the film
      // sat: both are the server's own answers, and carrying a copy of either into a new submission is not
      // the operator saying anything. The server refuses a submission that states them, so they are dropped
      // and the film itself is carried instead -- which is what the run was about.
      const own = ['declared', 'placement']
      setParams(Object.fromEntries(Object.entries(j.params).filter(([k]) => !own.includes(k))))
      if (Array.isArray(j.params.inputs)) setInputsText(JSON.stringify(j.params.inputs))
      if (j.film) {
        setByFilm(true)
        setFrom(j.film)
        filmTpl.current = j.template
        if (j.placement) {
          // Where the run laid its film is the point of repeating it. Laying the film again over the
          // middle of the array would quietly stimulate other electrodes under the same settings.
          kept.current = true
          setSpot({ x_um: j.placement.x_um, y_um: j.placement.y_um,
                    rotation_deg: j.placement.rotation_deg, moved: j.placement.moved })
        }
      }
    })
  }, [q])
  // A run under a study that registered a film: the study decides the template, the fixed values and the
  // holes, and the operator decides only where the film sits. Nothing here can be laid out from the study
  // card, which has no array to lay it on, so the workbench is where such a run is written.
  useEffect(() => {
    // Leaving the study is a change of address, not of screen: without one, nothing here belongs to a
    // study any more, and the fields that were locked for it are the operator's own again.
    if (!studyId) {
      if (loadedStudy.current !== null) { loadedStudy.current = null; setStudy(null) }
      return
    }
    if (loadedStudy.current === studyId) return
    loadedStudy.current = studyId
    api.study(studyId).then((st) => {
      // A study that arrives after the screen has left it belongs to nobody: taking it would lock the
      // fields back to a study the submission no longer carries.
      if (loadedStudy.current !== studyId) return
      setStudy(st)
      setTplId(st.template)
      setParams({ ...st.params })
      if (st.film) {
        setByFilm(true)
        setFrom(st.film)
        filmTpl.current = st.template
      }
    })
  }, [studyId])
  // A film names the parameters of one template. Changing the template leaves holes that fill parameters
  // the new one does not have, and a channel field hidden behind a film board that cannot fill it. Loading
  // a run sets the template to the film's own, which is not a change: only a template other than the one
  // the film was made for clears it.
  useEffect(() => {
    if (filmTpl.current === null || filmTpl.current === tplId) return
    filmTpl.current = null
    // The place the old run laid its film says nothing about where a film for another template sits.
    kept.current = false
    // The next film is laid over the middle again, which is what `laidOn` decides: left as it was, the
    // board would open at the origin -- a corner -- with the holes stacked on one electrode.
    laidOn.current = null
    setFrom(null); setByFilm(false)
    setSpot({ x_um: 0, y_um: 0, rotation_deg: 0 })
  }, [tplId])
  useEffect(() => {
    if (tpl && loadedFrom.current === null && loadedStudy.current === null) {
      const d = defaults(tpl)
      if (tpl.params.properties.channels && !d.channels) d.channels = [27, 28]
      if (tpl.params.properties.inputs) { d.inputs = [[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]]; setInputsText(JSON.stringify(d.inputs)) }
      // Start from something that can be submitted: one input channel per value, and the electrodes around the stimulated pair.
      if (tpl.params.properties.input_channels && !d.input_channels) d.input_channels = [27, 28, 35, 36]
      if (tpl.params.properties.sense_channels && !d.sense_channels) d.sense_channels = [19, 20, 35, 36]
      setParams(d)
    }
    // Leaving a study is also a reason to fill the fields: the parameters it had put there went with it,
    // and a screen whose values are empty behind the defaults it shows cannot be submitted.
  }, [tpl, studyId])

  const devCultures = useMemo(() => {
    const d = devices.data?.find((x) => x.name === device || x.id === device)
    return (cultures.data ?? []).filter((c) => c.device_id === d?.id)
  }, [devices.data, cultures.data, device])

  const dev = devices.data?.find((x) => x.name === device || x.id === device)
  // A film starts over the electrode nearest the middle of the array it is about to be laid on, so the
  // first thing anybody sees is a film that fits rather than one already off the corner or on channel 0.
  useEffect(() => {
    const sites = dev?.array?.electrodes
    if (!byFilm || !sites?.length || laidOn.current === dev?.id) return
    laidOn.current = dev?.id ?? null
    // A placement carried in from a run is where somebody put the film, so this device is already laid on.
    if (kept.current) { kept.current = false; return }
    setSpot(middle(sites))
  }, [byFilm, dev])

  const chanSpecs = useMemo(() => (tpl?.channel_params ?? []).filter((c) => tpl?.params.properties[c.param]), [tpl])
  const chanKeys = useMemo(() => chanSpecs.map((c) => c.param), [chanSpecs])
  const canFilm = !!dev?.array?.electrodes?.length && chanSpecs.length > 0
  const film = useMemo(() => {
    if (!tpl || !canFilm) return null
    // A run being repeated brings its own film: the holes are the experiment, and a fresh block of holes
    // in their place would be a different one.
    if (from && from.holes.every((h) => chanKeys.includes(h.param))) return from
    const counts = Object.fromEntries(chanSpecs.map((c) => {
      const got = params[c.param]
      const n = Array.isArray(got) ? got.length : typeof got === 'number' ? 1 : 0
      // A parameter that takes one channel gets one hole; otherwise two, which is a film and not a dot.
      return [c.param, c.max === 1 ? 1 : n || 2]
    }))
    // A device that does not say its pitch is measured from its own coordinates, because a film whose
    // holes start a hundred micrometres apart on a two-hundred micrometre array lands two on one site.
    const pitch = dev?.array?.pitch_um ?? pitchOf(dev?.array?.electrodes ?? []) ?? 100
    return filmFor(chanSpecs, counts, pitch, dev?.array?.electrodes ?? [])
  }, [tpl, canFilm, chanSpecs, params, dev, from, chanKeys])
  const laid = useMemo(() => (film && dev?.array?.electrodes ? place(film, spot, dev.array.electrodes) : null), [film, spot, dev])

  const req: JobRequest = useMemo(() => {
    const base = { template: tplId, device, culture: culture || undefined, project: project || undefined,
                   ...(studyId ? { study: studyId } : {}) }
    if (!byFilm || !film) return { ...base, params }
    // The channels come from the holes, so they are not sent: the server works them out and refuses a
    // request that carries both. What this screen drew goes along, for the server to check against.
    const rest = Object.fromEntries(Object.entries(params).filter(([k]) => !chanKeys.includes(k)))
    return { ...base, params: rest, film, placement: { ...spot, ...(laid && 'sites' in laid ? { sites: laid.sites } : {}) } }
  }, [tplId, params, device, culture, project, byFilm, film, spot, laid, chanKeys, studyId])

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

  // The grid picks a list of channels; a check takes a single one, which is an ordinary number field. The
  // film, though, fills either, so the section itself is about the template's channel parameters and not
  // only the ones a grid can draw.
  const chanKey = chanSpecs.find((c) => c.max !== 1)?.param ?? null
  const chosen = chanKey ? (params[chanKey] as number[] | undefined) ?? [] : []
  const blocked = v?.checks.find((c) => c.code === 'CHANNELS')?.blocked_by_policy ?? []
  const fix = (f: Fix) => setParams({ ...params, [f.param]: f.value })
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

  // The first stage, until a run exists; what to do next is whatever the safety check is waiting on.
  const next = verr ? { text: t('안전 검사를 다시 받으려면 값을 고쳐 주세요.', 'Fix the values so the safety check can run again.') }
    : busy ? { text: t('안전 검사 결과를 기다리는 중입니다.', 'Waiting for the safety check.') }
    : v && !v.allowed ? { text: t('안전 패널에 표시된 항목을 고치세요.', 'Fix the items in the safety panel.') }
    : byFilm && laid && 'refused' in laid ? { text: t('필름의 구멍이 겹칩니다. 필름을 옮기거나 돌리세요.', 'Two holes of the film land on one electrode. Move or turn it.') }
    : { text: t(`${device}에 제출할 수 있습니다.`, `Ready to submit to ${device}.`) }

  return (
    <>
      <Stages at={v && !v.allowed ? 'check' : 'compose'} next={next} />
      <div className="head">
        <div><h1 className="row">{t('작업대', 'Workbench')}{shown && ` · ${shown}`} {tl.data && <SimulatedTag on={!!tl.data.culture.simulated} />}</h1>
          <p className="muted">{t('배양체의 자극 이력을 확인하고, 허용 범위 안에서 다음 실험의 값을 설정합니다.', 'Check what this culture has already received and set the next experiment within the allowed range.')}</p></div>
        {left !== null && <div className="left"><b>{Math.max(0, Math.round(left)).toLocaleString(LOCALE)} nC</b>
          <span className="small muted">{t('오늘 잔여 전하', 'left today')}{fits !== null && ` · ${t(`현재 설정으로 ${num(fits)}회 실행 가능`, `${num(fits)} more runs like this`)}`}</span></div>}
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
            {study && <div className="note small">{t(`${study.title} 연구의 실행입니다. 템플릿과 고정 값은 등록된 그대로이고, 필름을 놓을 자리만 정하면 됩니다. 군은 제출할 때 서버가 배정합니다.`,
              `A run under ${study.title}. The template and the fixed values are the ones it registered; what this screen decides is where the film sits. The server assigns the arm when it is submitted.`)}</div>}
            <div className="form two">
              <label className="field">{t('템플릿', 'Template')}
                <select value={tplId} disabled={!!study} onChange={(e) => { loadedFrom.current = null; setTplId(e.target.value) }}>
                  {templates.data?.map((t) => <option key={t.id} value={t.id}>{TEMPLATE_TITLE[t.id] ?? (t.title || t.id)}</option>)}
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
              <h2 style={{ margin: 0 }}>{sp ? t('자극 값과 허용 범위', 'Values and allowed range') : t('설정 값', 'Values')}</h2>
              {sp && at && <AllowedSpace s={sp} at={at} onMove={move} runs={past} active={active}
                                         fixed={!!study} />}
              <ParamForm tpl={tpl} params={params} onChange={setParams} checks={v?.checks ?? []}
                         allFixed={!!study}
                         fixed={study ? Object.keys(study.params ?? {}) : []}
                         byArm={study ? [...new Set(study.arms.flatMap((a) => Object.keys(a.params ?? {})))] : []}
                         skip={['channels', 'input_channels', 'inputs', 'declared', 'placement',
                                ...(byFilm ? chanKeys : [])]} />
              {tpl.params.properties.inputs && (
                <label className="field">{t('입력 벡터 (JSON, 벡터마다 입력 채널 수만큼 0–1 사이 값)', 'Input vectors (JSON, values 0–1, one per input channel)')}
                  <textarea rows={3} className="mono" value={inputsText} onChange={(e) => {
                    setInputsText(e.target.value)
                    try { setParams({ ...params, inputs: JSON.parse(e.target.value) }) } catch { /* keep typing */ }
                  }} /></label>
              )}
              {chanSpecs.length > 0 && (
                <div className="stack chanpick" style={{ gap: 6 }}>
                  <div className="row between"><b>{byFilm ? t('필름', 'Film')
                    : chanKey === 'channels' ? t('자극 채널', 'Stimulation channels')
                    : chanKey === 'input_channels' ? t('입력 채널', 'Input channels') : t('채널', 'Channel')}
                    {!byFilm && chanKey && ` (${t(`${chosen.length}개 선택`, `${chosen.length} selected`)})`}</b>
                    {canFilm && <label className="small row" style={{ gap: 6 }}>
                      <input type="checkbox" checked={byFilm}
                        onChange={(e) => { setByFilm(e.target.checked); filmTpl.current = e.target.checked ? tplId : null }} />
                      {t('번호 대신 필름으로 고르기', 'Place a film instead of picking numbers')}</label>}</div>
                  {byFilm && film
                    ? <>
                        <p className="small muted" style={{ margin: 0 }}>{t('구멍의 위치가 전극 번호를 정합니다. 배열이 다른 장비에서도 같은 계획으로 돌릴 수 있습니다.',
                          'The holes decide the channel numbers, so the same plan runs on a device with another array.')}</p>
                        <FilmBoard array={dev?.array} film={film} placement={spot} onPlacement={setSpot} blocked={blocked}
                                   limit_um={env.data?.film_error_um ?? undefined} whole={!!study?.film} />
                      </>
                    : chanKey
                    ? <>
                        <span className="small muted">{t('회색: 정책상 금지 채널. 클릭하거나 방향키와 스페이스 키로 선택하세요.', 'Grey channels are blocked by policy. Click, or use the arrow keys and space.')}</span>
                        <ChannelGrid selected={chosen} blocked={blocked} array={dev?.array}
                                     max={tpl.channels?.max ?? undefined} onChange={(c) => setParams({ ...params, [chanKey]: c })} />
                      </>
                    : <span className="small muted">{t('이 템플릿은 전극 하나를 씁니다. 위의 설정 값에서 번호를 적거나, 구멍 하나짜리 필름을 놓으세요.',
                        'This template uses one electrode. Write its number in the values above, or place a film of one hole.')}</span>}
                </div>
              )}
            </section>
          )}
        </div>
        <div className="stack side-panel">
          {/* A fix that writes channel numbers has nothing to write to while a film decides them: it would
              drop a hole and leave the rest where the policy refused them. The film board says it instead.
              Under a study no fix is offered at all: the values are the registration's, so a run that took
              one would be refused at the gateway, and the answer is to register another study. */}
          <SafetyPanel v={v} busy={busy} error={verr}
                       onFix={(f) => (byFilm && chanKeys.includes(f.param) ? undefined : fix(f))}
                       hideFixes={study && tpl ? Object.keys(tpl.params.properties) : byFilm ? chanKeys : undefined} />
          <section className="card stack">
            <div className="small">
              {/* A refusal leaves no answer to read the queue out of, so the line said the check was still
                  running while the panel showed why it had stopped. */}
              {verr ? t('안전 검사가 요청을 거부했습니다. 위의 사유를 고친 뒤 다시 제출하세요.', 'The safety check refused the request. Fix what it names above and submit again.')
                : v && !v.allowed ? t('안전 패널에 표시된 항목을 수정하면 제출할 수 있습니다.', 'Fix the items in the safety panel to submit.') : v?.queue && dev ? <>{t(`제출 시 ${dev.name} 대기 순서 ${v.queue.position}번`, `On submit: position ${v.queue.position} in the ${dev.name} queue`)}{v.queue.score != null && v.queue.ahead > 0 ? ` (${t(`배양체 점수 ${v.queue.score.toFixed(2)}`, `culture score ${v.queue.score.toFixed(2)}`)})` : ''} · {offline ? t('장비가 연결되면 시작', 'starts once the device is connected') : v.queue.wait_s ? t(`약 ${dur(v.queue.wait_s)} 후 시작`, `starts in about ${dur(v.queue.wait_s)}`) : t('곧 시작', 'starts soon')} · {t('소요 시간', 'takes')} {dur(v.estimate?.duration_s)}</>
                : t('안전 검사 중입니다.', 'Waiting for the safety check.')}
            </div>
            <div className="row">
              {sim && dev?.id !== sim.id && <button className="btn ghost" disabled={busy || submitting} onClick={() => submit(sim.name)}>{t('시뮬레이터에서 먼저 실행', 'Run on the simulator first')}</button>}
              <button className="btn" disabled={!canSubmit} onClick={() => submit(device)}>
                {v && !v.allowed ? t('제출 불가', 'Cannot submit') : t(`${device}에 제출`, `Submit to ${device}`)}</button>
            </div>
          </section>
        </div>
      </div>
    </>
  )
}
