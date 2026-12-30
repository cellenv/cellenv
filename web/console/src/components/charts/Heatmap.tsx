import { type ArrayGeom, placed, scaleBar } from '../../app/array'
import { t } from '../../i18n'

const shade = (k: number) => `rgb(${Math.round(238 - k * 191)},${Math.round(236 - k * 157)},${Math.round(230 - k * 62)})`

/** Per-channel values, drawn where the electrodes are. Stimulated channels are outlined.
 *
 *  `array` is the geometry the run was assigned against, not the device as it is today: a rig that is
 *  rewired must not move the sites of a result that is already finished. Without geometry the values are
 *  listed by channel number rather than folded into a grid of eight.
 */
export function Heatmap({ values, stim = [], label, array }: {
  values: number[]; stim?: number[]; label: string; array?: ArrayGeom | null
}) {
  const max = Math.max(...values, 1e-9)
  const geom = placed(array, { turn: true })
  const cell = (i: number, v: number, style?: React.CSSProperties) => {
    const k = v / max
    return (
      <div key={i} className={stim.includes(i) ? 'stim' : ''}
           style={{ ...style, background: shade(k), color: k > 0.5 ? '#fff' : '#3B4456' }}
           title={`${t('채널', 'Channel')} ${i}: ${v.toFixed(2)}`}>{geom?.dense ? '' : i}</div>
    )
  }
  if (!geom) {
    return (
      <div>
        <div className="heatlist" role="img" aria-label={label}>{values.map((v, i) => cell(i, v))}</div>
        <p className="muted small">{t('전극 위치를 모르는 실행이라 번호순으로 보여 줍니다.',
          'This run has no electrode positions, so the channels are listed in order.')}</p>
      </div>
    )
  }
  // Measured against the box's own width, in a wrapper the box's width, or the bar reads as the card's.
  const bar = scaleBar(geom.box_um || 1)
  const by = new Map(geom.sites.map((s) => [s.channel, s]))
  return (
    <div className="arraybox heat-box">
      <div className="heatarray" role="img" aria-label={label} style={{ aspectRatio: String(geom.aspect) }}>
        {values.map((v, i) => {
          const s = by.get(i)
          return s === undefined ? null : cell(i, v, {
            position: 'absolute', left: `${s.x * 100}%`, top: `${s.y * 100}%`,
            width: `${geom.dot * 100}%`, transform: 'translate(-50%,-50%)',
          })
        })}
      </div>
      <p className="muted small" style={{ display: 'flex', gap: '8px', alignItems: 'center', flexWrap: 'wrap' }}>
        <span className="scalebar" style={{ width: `${(bar / (geom.box_um || 1)) * 100}%` }} />
        <span>{bar} µm</span>
        {geom.turned && <span>{t('가로로 눕혀 그렸습니다.', 'Drawn on its side.')}</span>}
      </p>
    </div>
  )
}
