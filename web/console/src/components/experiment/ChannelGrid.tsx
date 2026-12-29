import { useRef } from 'react'
import { type ArrayGeom, heading, placed, scaleBar, toward } from '../../app/array'
import { t } from '../../i18n'

const DIRS: Record<string, [number, number]> = {
  ArrowRight: [1, 0], ArrowLeft: [-1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1],
}

/** The electrode map, drawn where the sites are. Blocked channels are disabled; arrow keys move to the
 *  neighbour that lies that way, space toggles.
 *
 *  `array` is the device's own geometry. Without it the sites are listed by number instead of drawn: a
 *  lab wired to anything but an 8x8 grid would read a grid as a lie about where its electrodes are.
 */
export function ChannelGrid({ selected, blocked, onChange, count = 64, max, array }: {
  selected: number[]; blocked: number[]; onChange: (v: number[]) => void
  count?: number; max?: number; array?: ArrayGeom | null
}) {
  const refs = useRef<Record<number, HTMLButtonElement | null>>({})
  const geom = placed(array, { turn: true })
  const sites = geom?.sites ?? Array.from({ length: count }, (_, i) => ({ channel: i, x: 0, y: 0 }))
  const toggle = (i: number) => {
    if (selected.includes(i)) onChange(selected.filter((x) => x !== i))
    else if (!max || selected.length < max) onChange([...selected, i].sort((a, b) => a - b))
  }
  const move = (i: number, e: React.KeyboardEvent) => {
    const d = DIRS[e.key]
    if (d === undefined) return
    e.preventDefault()
    const way = heading(d[0], d[1], geom?.turned ?? false)
    const next = array?.electrodes ? toward(array.electrodes, i, way[0], way[1])
      : Math.min(count - 1, Math.max(0, i + (d[0] + d[1] * 8)))
    if (next !== null && next !== undefined) refs.current[next]?.focus()
  }
  const label = (i: number, lk: boolean) =>
    `${t('채널', 'Channel')} ${i}${lk ? ` (${t('정책상 금지', 'blocked by policy')})` : ''}`
  const button = (channel: number, style?: React.CSSProperties) => {
    const lk = blocked.includes(channel), on = selected.includes(channel)
    return (
      <button key={channel} ref={(el) => { refs.current[channel] = el }} type="button" disabled={lk && !on}
              style={{ ...style, ...(lk && on ? { background: 'var(--warn)', borderColor: 'var(--warn)' } : {}) }}
              aria-pressed={on} aria-label={label(channel, lk)} title={label(channel, lk)}
              onClick={() => toggle(channel)} onKeyDown={(e) => move(channel, e)}>
        {geom?.dense ? <span className="chnum">{channel}</span> : channel}
      </button>
    )
  }

  if (!geom) {
    return (
      <div>
        <p className="muted small">{t('이 장비는 전극 위치를 알려 주지 않아 번호로만 고릅니다.',
          'This device does not say where its electrodes are, so they are listed by number.')}</p>
        <div className="chlist" role="group" aria-label={t('자극 채널 선택', 'Select stimulation channels')}>
          {sites.map((s) => button(s.channel))}
        </div>
      </div>
    )
  }
  // The bar is a fraction of the box, so it is measured against the box's own width in micrometres --
  // the sites' extent plus the margin that is drawn around them -- and sits in a wrapper the box's width.
  const bar = scaleBar(geom.box_um || 1)
  return (
    <div className="arraybox">
      <div className="charray" role="group" aria-label={t('자극 채널 선택', 'Select stimulation channels')}
           style={{ aspectRatio: String(geom.aspect) }}>
        {geom.sites.map((s) => button(s.channel, {
          position: 'absolute', left: `${s.x * 100}%`, top: `${s.y * 100}%`,
          width: `${geom.dot * 100}%`, aspectRatio: '1', transform: 'translate(-50%,-50%)',
        }))}
      </div>
      <p className="muted small" style={{ display: 'flex', gap: '8px', alignItems: 'center', flexWrap: 'wrap' }}>
        <span className="scalebar" style={{ width: `${(bar / (geom.box_um || 1)) * 100}%` }} />
        <span>{bar} µm{geom.pitch_um ? ` · ${t('전극 간격', 'pitch')} ${geom.pitch_um} µm` : ''}</span>
        {geom.turned && <span>{t('가로로 눕혀 그렸습니다.', 'Drawn on its side.')}</span>}
        {geom.dense && <span>{t('번호는 가리키거나 초점이 갈 때 보입니다.', 'Numbers appear on hover or focus.')}</span>}
      </p>
    </div>
  )
}
