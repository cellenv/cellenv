import { Link } from 'react-router'
import { api } from '../../api/client'
import type { Job, Overview } from '../../api/types'
import { useApi } from '../../api/useApi'
import { ago, dur, num, unit } from '../../app/format'
import type { Position, RoomId } from '../../app/rooms'
import { CHECK_LABEL, ITEM, reason, t, templateName } from '../../i18n'
import { nameOf, title } from '../../i18n/termText'
import { Denied } from '../experiment/Denied'
import { SimulatedTag, StatusBadge } from '../experiment/StatusBadge'
import { Dish } from './Dish'
import { Spines } from './Spines'

type Props = { o: Overview; p: Position<Job> }

function Prep({ o }: Props) {
  const { data } = useApi(api.templates, [])
  const r = o.last_rejected
  return (
    <>
      {r && (
        <div className="alert">
          <div><b>{t(`${templateName(r.template)} 요청이 거부되었습니다`, `${templateName(r.template)} was rejected`)}</b> ({ago(r.created_at)})<br />{reason(r.code)?.text}
            <Denied job={r} /></div>
          <Link className="btn" to={`/compose?from=${r.id}`}>{t('수정 후 다시 제출', 'Fix and resubmit')}</Link>
        </div>)}
      <div className="tray">
        {data?.slice(0, 4).map((x) => (
          <Link key={x.id} to={`/compose?template=${x.id}`}><b>{templateName(x.id)}</b>
            <small>{!x.stimulates ? t('자극 없음', 'No stimulation') : x.channels ? t(`자극 채널 ${x.channels.min ?? 1}–${x.channels.max ?? ''}개`, `${x.channels.min ?? 1}–${x.channels.max ?? 'any'} channels`) : t('자극 있음', 'Stimulates')}</small></Link>))}
      </div>
      <div className="row">
        <Link className="btn" to="/compose">{t('새 실험', 'New experiment')}</Link>
        <Link className="btn ghost" to="/catalog">{t(`템플릿 ${data?.length ?? ''}개 모두 보기`, `All ${data?.length ?? ''} templates`)}</Link>
      </div>
    </>
  )
}

const SHOWN = ['max_amplitude_ua', 'max_width_us', 'max_channels_per_stim', 'max_charge_per_run_nc']

function Gate({ o, p }: Props) {
  const c = o.cultures[0]
  const device = o.devices.find((d) => d.id === c?.device_id)?.name ?? o.devices[0]?.name ?? ''
  const { data: s } = useApi(() => (device ? api.stack({ device }) : Promise.resolve(null)), [device])
  const denied = Object.entries(o.rejected_today)
  const total = denied.reduce((a, [, n]) => a + n, 0)
  const used = c?.budget?.cap_nc ? c.budget.used_nc / c.budget.cap_nc : null
  return (
    <>
      <div className="plate"><b className={p.stage === 'refused' ? 'bad' : ''}>{t(`오늘 거부 ${total}건`, `${total} rejected today`)}</b>
        {total > 0 && <small>{denied.map(([k, n]) => `${CHECK_LABEL[k] ?? k} ${n}${t('건', '')}`).join(' · ')}</small>}</div>
      <div className="plate grow">
        {s?.rows.filter((r) => SHOWN.includes(r.item)).map((r) => (
          <div key={r.item} className="limit"><span>{ITEM[r.item] ?? r.item}</span><b>{num(r.effective)} {r.item === 'max_channels_per_stim' ? t('개', '') : unit(r.unit)}</b></div>))}
        {used !== null && c?.budget && (
          <div className="limit"><span>{c.label} {t('오늘 사용', 'used today')}</span><b>{num(c.budget.used_nc, 0)} / {num(c.budget.cap_nc, 0)} nC</b>
            <i aria-hidden="true"><i style={{ width: `${Math.min(100, 100 * used)}%` }} /></i></div>)}
      </div>
    </>
  )
}

function Incubator({ o, p }: Props) {
  const devices = useApi(api.devices, [], 10000)
  const seen = o.recent.find((j) => j.state === 'COMPLETED')
  // The dish of the culture that ran last shows what that run measured; the others have only their electrodes.
  const last = useApi(() => (seen ? api.results(seen.id) : Promise.resolve(null)), [seen?.id])
  const array = (id: string) => devices.data?.find((d) => d.id === id)?.array
  const one = o.cultures.length === 1
  const shown = o.cultures.slice(0, 6)
  return (
    <>
      <div className={one ? 'dishes one' : 'dishes'}>
        {shown.map((c) => {
          const run = o.running.find((j) => j.culture_id === c.id)
          const cap = c.budget?.cap_nc
          return (
            <article key={c.id}>
              <Dish used={cap ? (c.budget?.used_nc ?? 0) / cap : null} array={array(c.device_id)} live={!!run}
                heat={last.data?.job.culture_id === c.id ? last.data.heat.values : null}
                stim={((run?.params.channels ?? run?.params.input_channels) as number[] | undefined) ?? []} />
              <div className="stack" style={{ gap: 5 }}>
                <div className="row"><b className="label">{c.label}</b><SimulatedTag on={c.simulated} />{c.status !== 'active' && <StatusBadge s={c.status} />}</div>
                <span>{t('건강 점수', 'Health')} <b>{c.health === null ? t('없음', 'none yet') : c.health.toFixed(2)}</b></span>
                <span>{t('오늘', 'Today')} <b>{num(c.budget?.used_nc ?? 0, 0)}</b> / {cap ? `${num(cap, 0)} nC` : t('한도 없음', 'no limit')}</span>
                {run && <><Link to={`/jobs/${run.id}`}><b>{templateName(run.template)} {t('실행 중', 'running')}</b></Link>
                  {run.progress && <div className="bar live" role="progressbar" aria-label={t('진행', 'Progress')} aria-valuenow={run.progress.done} aria-valuemin={0} aria-valuemax={run.progress.total}><div style={{ width: `${(100 * run.progress.done) / Math.max(1, run.progress.total)}%` }} /></div>}</>}
                <Link className="small" to={`/compose?${new URLSearchParams({ culture: c.label, device: o.devices.find((d) => d.id === c.device_id)?.name ?? '' })}`}>{t('작업대에서 열기', 'Open in the workbench')}</Link>
              </div>
            </article>)
        })}
        {!shown.length && <p className="muted">{t('등록된 배양체가 없습니다.', 'No cultures are registered.')}</p>}
      </div>
      {o.cultures.length > shown.length && <Link to="/lab">{t(`배양체 ${o.cultures.length}개 모두 보기`, `All ${o.cultures.length} cultures`)}</Link>}
      {p.stage === 'refused-device' && <p className="bad" style={{ margin: 0 }}><b>{t('장비 검사에서 거부되었습니다.', 'Rejected at the device check.')}</b> {t('전달된 펄스는 없습니다.', 'No pulse was delivered.')}</p>}
      <div className="row rigs">
        {o.devices.map((d) => <span key={d.id} className="row"><b>{d.name}</b><small className="muted">{d.driver === 'agent' ? t('장비 에이전트', 'Device agent') : t('내장 시뮬레이터', 'Built-in simulator')}</small>
          <StatusBadge s={d.status} />{d.running_job && <span className="badge b-run">{t('사용 중', 'In use')}</span>}</span>)}
        <Link className="btn ghost dashed" to="/lab">{t('장비 추가', 'Add a device')}</Link>
      </div>
    </>
  )
}

const BOOKS = ['run', 'culture', 'species', 'cell_type', 'cell_line', 'health', 'template', 'device', 'policy']

function Study() {
  const { data: v } = useApi(api.terms, [])
  const { data: studies } = useApi(() => api.studies(), [])
  const open = studies?.filter((s) => s.status === 'open') ?? []
  return (
    <>
      <div className="books">{v && BOOKS.filter((k) => k in v.concepts).map((k, i) => (
        <Link key={k} to={`/ontology?term=${k}`} className={`book b${i % 4}`} style={{ height: 96 + ((i * 37) % 30) }}>{title(nameOf(v, k))}</Link>))}</div>
      <div className="row between"><span><b>{t(`등록된 연구 ${studies?.length ?? 0}건`, `Studies registered: ${studies?.length ?? 0}`)}</b>
        {open.length > 0 && <small className="muted"> · {t(`진행 중 ${open.length}건`, `${open.length} open`)}</small>}</span>
        <Link className="btn ghost" to="/studies">{t('연구 사전등록', 'Register a study')}</Link></div>
    </>
  )
}

function Archive({ o }: Props) {
  const { data } = useApi(() => api.jobs({ limit: 28 }), [o.recent[0]?.id, o.recent[0]?.state])
  if (!o.recent.length) return <p className="muted grow">{t('실행한 실험이 없습니다. 시뮬레이터로 첫 실험을 시작하세요.', 'No runs yet. Run your first experiment on the simulator.')}</p>
  return (
    <>
      <div className="grow end"><Spines jobs={data ?? []} /></div>
      <ul className="latest">{o.recent.slice(0, 4).map((j) => (
        <li key={j.id}><Link className="plain" to={`/jobs/${j.id}`}>{templateName(j.template)} <span className="mono muted">{j.id.slice(-6)}</span></Link>
          <span className="muted small opt">{j.device_name} · {j.culture_label}</span><SimulatedTag on={j.simulated} /><StatusBadge s={j.state} />
          <span className="muted small">{j.state === 'RUNNING' && j.progress ? `${j.progress.done}/${j.progress.total}` : j.state === 'QUEUED' && j.estimate_s ? dur(j.estimate_s) : ago(j.created_at)}</span></li>))}</ul>
    </>
  )
}

const IN: Record<RoomId, (p: Props) => React.ReactNode> = { study: Study, prep: Prep, gate: Gate, inc: Incubator, rec: Archive }

/** What a room shows on the floor plan, before it is entered. */
export function HomeRoom({ id, ...p }: Props & { id: RoomId }) {
  const Room = IN[id]
  return <Room {...p} />
}
