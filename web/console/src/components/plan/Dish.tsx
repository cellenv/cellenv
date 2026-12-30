import { type ArrayGeom, placed } from '../../app/array'
import { t } from '../../i18n'

const R = 86, ROUND = 2 * Math.PI * R
const tone = (k: number) => `color-mix(in srgb, var(--accent) ${Math.round(12 + 88 * k)}%, #E4EAF4)`

/** A culture on its device: the ring is the part of today's charge it has used, the dots are the electrodes where
 *  they are. They take the colour of the last result when there is one, and one flat colour when there is not. */
export function Dish({ used, array, heat, stim = [], live }: {
  used: number | null; array?: ArrayGeom | null; heat?: number[] | null; stim?: number[]; live?: boolean
}) {
  const g = placed(array, { turn: true })
  const top = Math.max(1e-9, ...(heat ?? []))
  // The array keeps its own shape inside a square that fits the dish.
  const w = g ? Math.min(116, 116 * g.aspect) : 0, h = g ? w / g.aspect : 0
  const dot = g ? Math.min(5, Math.max(1.6, g.dot * w * 0.5)) : 0
  return (
    <svg className="dish" viewBox="0 0 190 190" aria-hidden="true">
      <circle cx="95" cy="95" r={R} className="rim" />
      {used !== null && <circle cx="95" cy="95" r={R} className={`used${used >= 0.9 ? ' high' : ''}`} strokeDasharray={`${Math.min(1, used) * ROUND} ${ROUND}`} transform="rotate(-90 95 95)" />}
      <circle cx="95" cy="95" r="74" className="agar" />
      {g ? g.sites.map((s) => {
        const x = 95 + (s.x - 0.5) * w, y = 95 + (s.y - 0.5) * h, v = heat?.[s.channel]
        return <g key={s.channel}><circle cx={x} cy={y} r={dot} fill={v === undefined ? '#A9BCE0' : tone(Math.pow(v / top, 0.6))} />
          {live && stim.includes(s.channel) && <circle className="pulse" cx={x} cy={y} r={dot + 2} />}</g>
      }) : <text x="95" y="99" textAnchor="middle">{t('전극 위치 정보 없음', 'No electrode map')}</text>}
    </svg>
  )
}
