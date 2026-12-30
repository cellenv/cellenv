import { useRef } from 'react'
import type { TimelineRun } from '../../api/types'
import { num } from '../../app/format'
import { blockedBy, ceiling, nearest, places, type Bound, type Point, type Space } from '../../app/space'
import { useLayerName } from '../../app/text'
import { t } from '../../i18n'

/** Round tick values from 0 up to max, about four of them. */
function ticks(max: number, steps: number[]): number[] {
  const step = steps.find((s) => max / s <= 5) ?? max / 4
  return Array.from({ length: Math.floor(max / step) + 1 }, (_, i) => Math.round(i * step * 100) / 100)
}

const W = 560, H = 330, L = 44, R = 12, T = 12, B = 38

/** Pulse width against amplitude. The filled area is what every limit leaves open for this run on this culture today.
 *  Drag the point, or focus it and use the arrow keys; the number fields beside it hold the same two values. */
export function AllowedSpace({ s, at, onMove, runs, active, step = 0.05, fixed = false }: {
  s: Space; at: Point; onMove: (p: Point) => void; runs: TimelineRun[]; active: string | null; step?: number
  /** The values this picture moves belong to a study: it shows where the run sits and moves nothing, the
   *  way the fields beside it do. A drag that the gateway would refuse is not a drag worth offering. */
  fixed?: boolean
}) {
  const ln = useLayerName()
  const svg = useRef<SVGSVGElement>(null)
  const x = (w: number) => L + (w / s.xMax) * (W - L - R)
  const y = (a: number) => H - B - (a / s.yMax) * (H - T - B)
  const snap = (w: number, a: number): Point => ({
    width: Math.min(Math.floor(s.xMax / s.step) * s.step, Math.max(s.step, Math.round(w / s.step) * s.step)),
    amplitude: Math.round(Math.min(s.yMax, Math.max(step, Math.round(a / step) * step)) * 100) / 100,
  })
  const drag = (e: React.PointerEvent) => {
    const m = svg.current?.getScreenCTM()
    if (!m || fixed) return
    const p = new DOMPoint(e.clientX, e.clientY).matrixTransform(m.inverse())
    onMove(snap(((p.x - L) / (W - L - R)) * s.xMax, ((H - B - p.y) / (H - T - B)) * s.yMax))
  }
  const key = (e: React.KeyboardEvent) => {
    const d = { ArrowRight: [s.step, 0], ArrowLeft: [-s.step, 0], ArrowUp: [0, step], ArrowDown: [0, -step] }[e.key]
    if (!d || fixed) return
    e.preventDefault()
    onMove(snap(at.width + d[0], at.amplitude + d[1]))
  }

  const edge: string[] = []
  for (let i = 0; i <= 80; i++) {
    const w = Math.max(1, (s.width * i) / 80)
    edge.push(`${x(i ? w : 0)},${y(ceiling(s, w).amplitude)}`)
  }
  const area = `M${x(0)},${y(0)} L${edge.join(' L')} L${x(s.width)},${y(0)} Z`
  const stop = blockedBy(s, at), near = stop ? nearest(s, at) : null
  const past = places(runs)
  // Layers with the same box share one label.
  const drawn = (l: { width: number; amplitude: number }) => l.width <= s.xMax && l.amplitude <= s.yMax
  const wider = s.layers.filter((l) => !drawn(l))
  const boxes = [...s.layers.filter(drawn).reduce((m, l) => m.set(`${l.width}/${l.amplitude}`, [...(m.get(`${l.width}/${l.amplitude}`) ?? []), l]), new Map<string, Space['layers']>()).values()]
  const why: Record<Bound, string> = {
    amplitude: s.amplitudeSource[0] === 'health' ? t('건강 점수에 따라 축소된 진폭 한도', 'the amplitude limit, lowered by the health score') : `${s.amplitudeSource.map(ln).join(' · ')} ${t('진폭 한도', 'amplitude limit')}`,
    width: t('펄스 폭 한도', 'the width limit'), run: t('실행당 전하 한도', "one run's charge limit"), day: t('오늘 잔여 전하 한도', "today's remaining charge"),
  }
  const top = ceiling(s, Math.min(at.width, s.width))
  return (
    <div className="stack" style={{ gap: 8 }}>
      <svg ref={svg} viewBox={`0 0 ${W} ${H}`} className="space"
           onPointerDown={(e) => { e.currentTarget.setPointerCapture(e.pointerId); drag(e) }}
           onPointerMove={(e) => { if (e.currentTarget.hasPointerCapture(e.pointerId)) drag(e) }}>
        <rect x={L} y={T} width={W - L - R} height={H - T - B} className="sp-out" />
        <path d={area} className="sp-in" />
        {boxes.map((ls) => (
          <g key={ls[0].kind}>
            <path d={`M${x(0)},${y(ls[0].amplitude)} H${x(ls[0].width)} V${y(0)}`} className="sp-box" />
            <text x={x(ls[0].width) - 6} y={y(ls[0].amplitude) - 5} textAnchor="end" className="sp-label">{ls.map((l) => ln(l.kind)).join(' · ')} {num(ls[0].amplitude)} µA</text>
          </g>))}
        <g className="sp-tick">
          {ticks(s.xMax, [20, 50, 100, 200, 500]).map((w) => <text key={w} x={x(w)} y={H - B + 15} textAnchor="middle">{w}</text>)}
          {ticks(s.yMax, [0.1, 0.25, 0.5, 1, 2, 5]).slice(1).map((a) => <text key={a} x={L - 7} y={y(a) + 4} textAnchor="end">{a}</text>)}
        </g>
        <text x={W - R} y={H - 5} textAnchor="end" className="sp-label">{t('펄스 폭 (µs)', 'Pulse width (µs)')}</text>
        <text x={4} y={T + 4} className="sp-label">µA</text>
        {past.map((p) => {
          const on = p.runs.some((r) => r.id === active)
          return <circle key={`${p.at.width}/${p.at.amplitude}`} cx={x(p.at.width)} cy={y(p.at.amplitude)} r={(on ? 6 : 3) + Math.min(5, p.runs.length)} className={`sp-past ${on ? 'on' : ''}`}>
            <title>{`${num(p.at.amplitude)} µA × ${p.at.width} µs · ${t(`실행 ${p.runs.length}번`, `${p.runs.length} runs`)}`}</title></circle>
        })}
        {near && <><path d={`M${x(at.width)},${y(at.amplitude)} L${x(near.width)},${y(near.amplitude)}`} className="sp-way" /><circle cx={x(near.width)} cy={y(near.amplitude)} r="5" className="sp-near" /></>}
        <g tabIndex={0} role="group" aria-roledescription={t('2차원 조절점', 'two-way control')} onKeyDown={key} className={`sp-at ${stop ? 'bad' : ''}`}
           aria-label={`${num(at.amplitude)} µA, ${at.width} µs, ${stop ? t('허용 범위 밖', 'outside the allowed range') : t('허용 범위 안', 'inside the allowed range')}. ${t('방향키로 조절합니다', 'Arrow keys move it')}`}>
          <circle cx={x(at.width)} cy={y(at.amplitude)} r="16" className="sp-hit" /><circle cx={x(at.width)} cy={y(at.amplitude)} r="8" />
        </g>
      </svg>
      <div className="row between small" style={{ minHeight: 32 }}>
        {stop
          ? <span className="tl-low"><b>{t('허용 범위를 초과했습니다.', 'Outside the allowed range.')}</b> {t('초과한 한도', 'Limit exceeded')}: {why[stop]}</span>
          : <span>{t(`이 펄스 폭에서는 진폭을 ${num(Math.floor(top.amplitude * 100) / 100)} µA까지 올릴 수 있습니다.`, `At this width you can go up to ${num(Math.floor(top.amplitude * 100) / 100)} µA.`)} <span className="muted">{t('기준', 'Set by')}: {why[top.by]}</span></span>}
        {stop && (near
          ? fixed ? null : <button type="button" className="btn sm ghost" onClick={() => onMove(near)}>{t(`가장 가까운 허용 값으로 변경: ${num(near.amplitude)} µA × ${near.width} µs`, `Change to the nearest allowed: ${num(near.amplitude)} µA × ${near.width} µs`)}</button>
          : <span className="tl-low">{t('현재 허용되는 자극이 없습니다.', 'No stimulation is allowed right now.')}</span>)}
      </div>
      {wider.length > 0 && <div className="small muted">{t('그래프 범위를 넘어 표시하지 않은 한도', 'Limits too wide to draw')}: {wider.map((l) => `${ln(l.kind)} ${num(l.amplitude)} µA × ${num(l.width)} µs`).join(', ')}</div>}
      {past.length > 0 && <div className="small muted">{t('회색 점: 이 배양체에서 같은 템플릿으로 실행한 값. 위 목록의 실행에 마우스를 올리면 해당 점이 강조됩니다.', 'Grey dots: values this template has already run with on this culture. Point at a run in the list above to find it.')}</div>}
    </div>
  )
}
