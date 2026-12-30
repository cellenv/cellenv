import { Fragment, useState } from 'react'
import { Link } from 'react-router'
import { api } from '../../api/client'
import type { Device } from '../../api/types'
import { useApi } from '../../api/useApi'
import { placed, scaleBar } from '../../app/array'
import { num } from '../../app/format'
import { t, templateName } from '../../i18n'
import { SimulatedTag, StatusBadge } from '../experiment/StatusBadge'

const CALL: Record<string, string> = { stim: t('자극', 'stimulate'), observe: t('읽기', 'read'), record: t('기록 저장', 'record'), close: t('연결 종료', 'close') }
const heatTone = (k: number) => `color-mix(in srgb, var(--accent) ${Math.round(10 + 90 * k)}%, #E4EAF4)`

/** An array's outline for a tile: the electrodes where they are, or an empty frame when nobody knows. */
function Outline({ d }: { d: Device }) {
  const g = placed(d.array, { turn: true })
  if (!g) return <svg viewBox="0 0 130 62" aria-hidden="true"><rect x="16" y="9" width="98" height="44" className="unknown" /></svg>
  const w = Math.min(114, 56 * g.aspect), h = w / g.aspect
  const r = Math.min(3, Math.max(0.8, g.dot * w * 0.6))
  return <svg viewBox="0 0 130 62" aria-hidden="true">{g.sites.map((s) => <circle key={s.channel} cx={65 + (s.x - 0.5) * w} cy={31 + (s.y - 0.5) * h} r={r} />)}</svg>
}

const text = (v: unknown) => (typeof v === 'string' && v ? v : null)
const count = (v: unknown) => (typeof v === 'number' ? v : null)
const channelsOf = (d: Device) => count(d.info?.device_channel_count) ?? count(d.info?.channel_count) ?? d.array?.electrodes.length ?? count(d.declared?.channel_count)

/** Every device as it described itself. Nothing here knows a make of device: a tile and a map are drawn from the
 *  geometry that arrived, each fact says where it came from, and one that did not arrive says that it is missing. */
export function DeviceShelf({ devices }: { devices: Device[] }) {
  const [name, setName] = useState<string | null>(null)
  const d = devices.find((x) => x.name === name) ?? devices[0]
  if (!d) return null
  return (
    <section className="stack" aria-label={t('장비 배열', 'Device arrays')} style={{ gap: 20 }}>
      <div className="tiles" role="group" aria-label={t('장비 선택', 'Choose a device')}>
        {devices.map((x) => {
          const n = channelsOf(x), g = placed(x.array)
          return (
            <button key={x.id} type="button" aria-pressed={x.id === d.id} onClick={() => setName(x.name)}>
              <Outline d={x} /><b>{x.name}</b>
              <small>{n === null ? t('채널 정보 없음', 'Channels unknown') : t(`${n}채널`, `${n} channels`)}{g ? g.pitch_um && ` · ${num(g.pitch_um)} µm` : ` · ${t('위치 정보 없음', 'no positions')}`}</small>
            </button>)
        })}
      </div>
      <OneDevice key={d.id} d={d} />
    </section>
  )
}

function OneDevice({ d }: { d: Device }) {
  const [at, setAt] = useState<number | null>(null)
  // What was measured on it last colours the map; a device that has run nothing is drawn plain.
  const last = useApi(async () => {
    const run = (await api.jobs({ device: d.id, state: 'COMPLETED', limit: 1 }))[0]
    return run ? api.results(run.id) : null
  }, [d.id])
  const stack = useApi(() => api.stack({ device: d.name }), [d.name])
  const g = placed(d.array, { turn: true })
  const heat = last.data?.heat.values ?? null, top = Math.max(1e-9, ...(heat ?? []))
  const blocked = stack.data?.rows.find((r) => r.item === 'blocked_channels')?.effective
  const barred = Array.isArray(blocked) ? blocked as number[] : []
  const known = new Set(d.array?.electrodes.map((e) => e.channel))
  const astray = g ? barred.filter((c) => !known.has(c)) : []
  const site = d.array?.electrodes.find((e) => e.channel === at)
  const info = d.info ?? {}
  const calls = Array.isArray(info.calls) ? info.calls as string[] : null
  const amp = stack.data?.rows.find((r) => r.item === 'max_amplitude_ua'), width = stack.data?.rows.find((r) => r.item === 'max_width_us')
  const FROM = { device: t('장비 제공', 'From the device'), lab: t('연구실 입력', 'Entered by the lab'), server: t('서버 확인', 'From the server') }
  const n = channelsOf(d), layout = text(info.layout) ?? text(d.array?.name) ?? text(d.declared?.layout)
  const ms = (v: unknown) => (count(v) === null ? null : `${num(v)} ms`)
  const trip = d.validation?.round_trip_p99_ms
  const drawn = info.electrodes ? FROM.device : FROM.server             // the server knows the shapes that have a name
  const facts: [string, React.ReactNode, string][] = [
    [t('채널 수', 'Channels'), n, count(info.device_channel_count) === null && count(info.channel_count) === null && !g ? FROM.lab : FROM.device],
    [t('전극 배열', 'Array'), layout, text(info.layout) ? FROM.device : text(d.array?.name) && !text(d.declared?.layout) ? FROM.server : FROM.lab],
    [t('전극 간격', 'Pitch'), g?.pitch_um ? `${num(g.pitch_um)} µm` : null, drawn],
    [t('배열 크기', 'Array size'), g ? `${num(g.turned ? g.height_um : g.width_um, 0)} × ${num(g.turned ? g.width_um : g.height_um, 0)} µm` : null, drawn],
    [t('지원 기능', 'Operations'), (calls ?? d.declared?.calls)?.map((c) => CALL[c] ?? c).join(', ') || null, calls ? FROM.device : FROM.lab],
    [t('장비 한도', 'Device limits'), amp && width ? `${num(amp.layers[0])} µA, ${num(width.layers[0])} µs` : null, FROM.server],
    [t('왕복 시간', 'Round trip'), ms(trip) ?? ms(info.round_trip_ms), trip != null ? t('검증 측정', 'Measured in validation') : FROM.device],
    [t('자극 후 안정 시간', 'Settling time'), ms(info.settle_ms), FROM.device],
    [t('모델', 'Model'), text(info.model), FROM.device],
    [t('에이전트 버전', 'Agent version'), d.agent_version ?? (d.driver === 'inproc' ? t('서버 내장', 'built in') : null), d.agent_version ? FROM.device : FROM.server],
  ]
  const bar = g ? scaleBar(g.box_um || 1) : 0
  return (
    <div className="grid2 rig">
      <div className="stack">
        <h2 className="row" style={{ margin: 0 }}>{d.name} <StatusBadge s={d.status} /><SimulatedTag on={d.kind === 'sim'} /></h2>
        {g ? <>
          <div className="bed"><div className="map" style={{ aspectRatio: String(g.aspect), maxWidth: `min(100%, ${Math.round(380 * g.aspect)}px)` }}>
            {g.sites.map((s) => {
              const v = heat?.[s.channel], no = barred.includes(s.channel), k = v === undefined ? 0 : Math.pow(v / top, 0.6)
              const says = `${t('채널', 'Channel')} ${s.channel}${no ? ` (${t('정책상 금지', 'blocked by policy')})` : ''}`
              return <button key={s.channel} type="button" title={says} aria-label={says} aria-pressed={at === s.channel} onClick={() => setAt(s.channel)} className={no ? 'no' : ''}
                style={{ left: `${s.x * 100}%`, top: `${s.y * 100}%`, width: `${g.dot * 156}%`, background: v === undefined ? '#C3D1EA' : heatTone(k), color: k > 0.45 ? '#fff' : 'var(--ink)' }}>{g.dense ? '' : s.channel}</button>
            })}</div>
            <div className="ruler" style={{ width: `min(100%, ${Math.round(380 * g.aspect)}px)` }}><i style={{ width: `${(100 * bar) / g.box_um}%` }} />{num(bar)} µm</div></div>
          <p style={{ margin: 0 }} aria-live="polite">{site ? <><b>{t('채널', 'Channel')} {site.channel}</b> · x {num(site.x_um, 1)}, y {num(site.y_um, 1)} µm{heat?.[site.channel] !== undefined && ` · ${last.data?.heat.kind === 'evoked_spikes_per_trial' ? t('반복당 유발 스파이크', 'evoked spikes per trial') : t('초당 스파이크', 'spikes per second')} ${num(heat[site.channel])}`}</>
            : t('전극을 선택하면 위치와 활동이 표시됩니다.', 'Select an electrode for its position and activity.')}</p>
          <p className="small muted" style={{ margin: 0 }}>{last.data ? <>{t('색 농도', 'Colour')}: <Link to={`/jobs/${last.data.job.id}/results`}>{templateName(last.data.job.template)} {last.data.job.id.slice(-6)}</Link></> : t('이 장비에서 완료된 실행이 없어 활동은 표시되지 않습니다.', 'No completed run on this device, so no activity is shown.')}{barred.length > 0 && ` · ${t('빗금: 정책상 금지 채널', 'Hatched: blocked by policy')}`}{g.turned && ` · ${t('가로로 눕혀 표시', 'Drawn on its side')}`}</p>
          {astray.length > 0 && <div className="note warn">{t(`금지 채널 ${astray.join(', ')}번은 이 배열에 없습니다. 안전 정책이 이 배열에 맞는지 확인하세요.`, `Blocked channels ${astray.join(', ')} are not on this array. Check that the safety policy fits it.`)} <Link to="/policy">{t('안전 정책', 'Safety policy')}</Link></div>}
        </> : <div className="bed empty"><b>{d.status === 'never_connected' ? t('장비 연결 대기', 'Waiting for the device') : t('전극 위치 정보 없음', 'No electrode positions')}</b>
          <span className="muted">{d.status === 'never_connected' ? t('연결되면 장비가 보낸 정보로 배열을 표시합니다.', 'Its array is drawn from what it sends once it connects.') : t('채널은 번호로만 선택할 수 있습니다.', 'Channels can be chosen by number only.')}</span></div>}
      </div>
      <div>
        <h2>{t('장비 정보', 'Device information')}</h2>
        <dl className="facts">{facts.map(([k, v, from]) => (
          <Fragment key={k}><dt>{k}</dt><dd>{v === null || v === undefined ? <span className="muted">{t('정보 없음', 'Not provided')}</span> : <><b>{v}</b><small>{from}</small></>}</dd></Fragment>))}</dl>
      </div>
    </div>
  )
}
