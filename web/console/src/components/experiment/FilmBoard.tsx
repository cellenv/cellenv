import { useRef, useState } from 'react'
import { type ArrayGeom, placed, scaleBar } from '../../app/array'
import { type Film, type Placement, at, nearest, place, step } from '../../app/film'
import { t } from '../../i18n'

/** The film over the array: where the holes sit, which electrode each one landed on, and how far off.
 *
 *  The film can be moved by dragging it, by the buttons, or from the keyboard, because an operator at a
 *  bench is not always holding a mouse and a hole has to be placed to a few micrometres. Nothing is ever
 *  snapped silently: a hole that sits too far from its electrode is said, with a button that moves the film
 *  onto the electrodes it is nearest -- pressed by a person, not by the screen.
 */
export function FilmBoard({ array, film, placement, onPlacement, limit_um = 75, blocked = [], whole = false }: {
  array?: ArrayGeom | null
  film: Film
  placement: Placement
  onPlacement: (p: Placement) => void
  limit_um?: number
  blocked?: number[]
  /** Only the whole film may be moved: a study that registered this film registered the geometry, and a
   *  hole moved on its own changes what the experiment stimulates relative to the rest of it, which the
   *  gateway refuses as a deviation. Where that is so, the board does not offer the move at all. */
  whole?: boolean
}) {
  const box = useRef<HTMLDivElement | null>(null)
  const [held, setHeld] = useState<string | null>(null)        // the hole being moved on its own, if any
  const geom = placed(array, { turn: false })
  if (!geom || !array?.electrodes) {
    return <p className="muted small">{t('이 장비는 전극 위치를 알려 주지 않아 필름을 놓을 수 없습니다. 채널 번호로 고르세요.',
      'This device does not say where its electrodes are, so a film cannot be placed on it. Pick channels by number.')}</p>
  }
  const sites = array.electrodes
  const pitch = geom.pitch_um ?? 100
  const got = place(film, placement, sites)
  const clash = 'refused' in got ? got.refused : []
  // When the film is refused, the picture still measures: see `nearest`.
  const landed = 'sites' in got ? got.sites : nearest(film, placement, sites)
  const far = landed.filter((s) => s.error_um > limit_um)
  const hit = new Set(landed.map((s) => s.channel))
  const onBlocked = landed.filter((s) => blocked.includes(s.channel))

  // Where a point in micrometres falls in the box, as a fraction of its width and height.
  const xs = sites.map((s) => s.x_um), ys = sites.map((s) => s.y_um)
  const x0 = Math.min(...xs), y0 = Math.min(...ys)
  const pad = pitch / 2
  const spanX = Math.max(...xs) - x0 + pad * 2, spanY = Math.max(...ys) - y0 + pad * 2
  const frac = (x: number, y: number) => ({ left: `${((x - x0 + pad) / spanX) * 100}%`, top: `${((y - y0 + pad) / spanY) * 100}%` })
  // A hole can be dragged past the edge of the array, and it used to be drawn outside the board, over
  // whatever the page had there. It is held at the edge instead and marked as being off the array: how far
  // out it actually sits is in the table below, which is where a distance belongs.
  const held_in = (x: number, y: number) => {
    const fx = ((x - x0 + pad) / spanX) * 100, fy = ((y - y0 + pad) / spanY) * 100
    const cx = Math.min(100, Math.max(0, fx)), cy = Math.min(100, Math.max(0, fy))
    return { style: { left: `${cx}%`, top: `${cy}%` }, out: cx !== fx || cy !== fy }
  }

  // A step is given in the array's own directions -- right is right on the picture -- and `step` turns it
  // back by the film's angle, because a hole's own step is taken before the film is turned.
  const move = (dx: number, dy: number) => {
    if (held) onPlacement(step(placement, held, dx, dy))
    else onPlacement({ ...placement, x_um: placement.x_um + dx, y_um: placement.y_um + dy })
  }
  const turn = (deg: number) => onPlacement({ ...placement, rotation_deg: Math.round((placement.rotation_deg + deg) * 10) / 10 })
  /** Move the whole film by what the holes are off by on average, which puts them on the sites they are nearest. */
  const onto = () => {
    if (landed.length === 0) return
    let dx = 0, dy = 0
    for (const s of landed) {
      const hole = film.holes.find((h) => h.id === s.id)
      const site = sites.find((e) => e.channel === s.channel)
      if (!hole || !site) continue
      const [hx, hy] = at(hole, placement)
      dx += site.x_um - hx; dy += site.y_um - hy
    }
    onPlacement({ ...placement, x_um: Math.round((placement.x_um + dx / landed.length) * 10) / 10,
                  y_um: Math.round((placement.y_um + dy / landed.length) * 10) / 10 })
  }

  /** `hold` is the hole this drag moves, which is the one being held unless the drag began on a hole:
   *  pressing a hole picks it up and drags it in the one gesture, because reaching for a hole and having
   *  the whole film slide instead is the opposite of what the hand asked for. */
  const drag = (e: React.PointerEvent, hold: string | null = held) => {
    const el = box.current
    if (!el || e.button !== 0) return
    const r = el.getBoundingClientRect()
    const perPx = spanX / r.width
    const from = { x: e.clientX, y: e.clientY, px: placement.x_um, py: placement.y_um,
                   moved: placement.moved?.[hold ?? ''] ?? { dx_um: 0, dy_um: 0 } }
    let stirred = false
    el.setPointerCapture(e.pointerId)
    // Dragging moves whatever the buttons and the keys move: the whole film, or the one hole being held.
    // A held hole that the film dragged out from under would be a hole nobody asked to move.
    const to = (ev: PointerEvent) => {
      const dx = (ev.clientX - from.x) * perPx, dy = (ev.clientY - from.y) * (spanY / r.height)
      if (!stirred && Math.abs(ev.clientX - from.x) < 2 && Math.abs(ev.clientY - from.y) < 2) return
      stirred = true
      if (hold) onPlacement(step({ ...placement, moved: { ...placement.moved, [hold]: from.moved } }, hold, dx, dy))
      else onPlacement({ ...placement, x_um: Math.round((from.px + dx) * 10) / 10,
                         y_um: Math.round((from.py + dy) * 10) / 10 })
    }
    const up = () => {
      el.removeEventListener('pointermove', to); el.removeEventListener('pointerup', up)
      // A press that moved nothing is a tap: on the hole already held, it puts the hole down again.
      if (!stirred && hold !== null) setHeld(held === hold ? null : hold)
    }
    el.addEventListener('pointermove', to); el.addEventListener('pointerup', up)
  }

  const key = (e: React.KeyboardEvent) => {
    const step = e.shiftKey ? pitch : pitch / 4
    const by: Record<string, [number, number]> = { ArrowRight: [step, 0], ArrowLeft: [-step, 0], ArrowDown: [0, step], ArrowUp: [0, -step] }
    if (by[e.key]) { e.preventDefault(); move(...by[e.key]) }
    else if (e.key === '[') { e.preventDefault(); turn(-15) }
    else if (e.key === ']') { e.preventDefault(); turn(15) }
  }

  const bar = scaleBar(spanX)
  return (
    <div className="stack" style={{ gap: 8 }}>
      <div className="arraybox">
        <div ref={box} className="charray filmboard" style={{ aspectRatio: String(spanX / spanY) }}
             role="application" tabIndex={0} onKeyDown={key} onPointerDown={drag}
             aria-label={t('필름 위치. 방향키로 옮기고, 대괄호 키로 돌립니다.', 'Film placement. Arrow keys move it, brackets turn it.')}>
          {sites.map((s) => (
            <i key={s.channel} className={`site ${hit.has(s.channel) ? 'on' : ''} ${blocked.includes(s.channel) ? 'no' : ''}`}
               style={{ ...frac(s.x_um, s.y_um), width: `${geom.dot * 100}%` }} />
          ))}
          {film.holes.map((h) => {
            const [hx, hy] = at(h, placement)
            const mine = landed.find((s) => s.id === h.id)
            const bad = clash.includes(h.id) || (mine ? mine.error_um > limit_um : false)
            const place = held_in(hx, hy)
            return (
              <button key={h.id} type="button"
                      className={`hole ${h.role} ${bad ? 'bad' : ''} ${place.out ? 'out' : ''} ${held === h.id ? 'held' : ''}`}
                      style={{ ...place.style, width: `${geom.dot * 140}%` }}
                      onPointerDown={(e) => { if (whole) return; e.stopPropagation(); setHeld(h.id); drag(e, h.id) }}
                      // A click the keyboard made has no pointer behind it, so nothing picked the hole up.
                      onClick={(e) => { if (!whole && e.detail === 0) setHeld(held === h.id ? null : h.id) }}
                      aria-pressed={held === h.id}
                      title={`${h.id} · ${mine ? t(`채널 ${mine.channel}, 오차 ${mine.error_um} µm`, `channel ${mine.channel}, ${mine.error_um} µm off`) : t('전극 없음', 'no electrode')}${place.out ? ` · ${t('배열 밖입니다', 'beyond the array')}` : ''}`}>
                <span className="vh">{h.id}{mine ? ` ${t('채널', 'channel')} ${mine.channel}` : ''}</span>
              </button>
            )
          })}
        </div>
        <p className="muted small" style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
          <span className="scalebar" style={{ width: `${(bar / spanX) * 100}%` }} />
          <span>{bar} µm · {t('전극 간격', 'pitch')} {geom.pitch_um ?? '?'} µm</span>
          <span>{t('끌거나 방향키로 옮기고, Shift로 한 칸씩, 대괄호로 돌립니다.', 'Drag or use the arrow keys; Shift moves a whole pitch, brackets turn it.')}</span>
        </p>
      </div>
      <div className="row" style={{ gap: 6, flexWrap: 'wrap' }}>
        <button type="button" className="btn sm ghost" onClick={() => move(-pitch, 0)}>←</button>
        <button type="button" className="btn sm ghost" onClick={() => move(pitch, 0)}>→</button>
        <button type="button" className="btn sm ghost" onClick={() => move(0, -pitch)}>↑</button>
        <button type="button" className="btn sm ghost" onClick={() => move(0, pitch)}>↓</button>
        <button type="button" className="btn sm ghost" onClick={() => turn(-15)}>{t('왼쪽으로 15°', 'Turn 15° left')}</button>
        <button type="button" className="btn sm ghost" onClick={() => turn(15)}>{t('오른쪽으로 15°', 'Turn 15° right')}</button>
        <button type="button" className="btn sm ghost" onClick={() => onPlacement({ x_um: placement.x_um, y_um: placement.y_um, rotation_deg: 0 })}>
          {t('구멍 이동과 각도 되돌리기', 'Undo turns and hole steps')}</button>
        {held && <span className="small">{t(`${held} 구멍만 옮기는 중입니다. 다시 누르면 필름 전체로 돌아갑니다.`,
          `Moving hole ${held} on its own. Press it again to move the whole film.`)}</span>}
        {whole && <span className="small muted">{t('이 연구가 등록한 필름이므로 전체만 옮기고 돌릴 수 있습니다.',
          'This film is the one the study registered, so only the whole of it moves and turns.')}</span>}
      </div>
      <table className="small holes">
        <caption className="vh">{t('구멍마다 맞은 전극과 오차', 'The electrode each hole landed on, and how far off it was')}</caption>
        <thead><tr><th>{t('구멍', 'Hole')}</th><th>{t('역할', 'Role')}</th><th>{t('채널', 'Channel')}</th><th>{t('오차', 'Off by')}</th></tr></thead>
        <tbody>
          {film.holes.map((h) => {
            const mine = landed.find((s) => s.id === h.id)
            return (
              <tr key={h.id} className={mine && mine.error_um > limit_um ? 'tl-low' : ''}>
                <td>{h.id}</td>
                <td>{h.role === 'stim' ? t('자극', 'Stimulate') : t('관찰', 'Observe')}</td>
                <td>{mine ? mine.channel : '—'}</td>
                <td>{mine ? `${mine.error_um} µm` : '—'}</td>
              </tr>
            )
          })}
        </tbody>
      </table>
      {clash.length > 0 && (
        <div className="alert">{t(`구멍 ${clash.join(', ')}이(가) 한 전극에 겹칩니다. 제출할 수 없습니다.`,
          `Holes ${clash.join(', ')} land on one electrode, so this cannot be submitted.`)}
          <div className="row" style={{ marginTop: 6 }}><button type="button" className="btn sm" onClick={() => turn(15)}>{t('15° 돌려 보기', 'Turn it 15°')}</button></div></div>
      )}
      {far.length > 0 && (
        <div className="alert">{t(`구멍 ${far.map((s) => s.id).join(', ')}이(가) 전극에서 ${limit_um} µm보다 멀리 있습니다. 제출하면 거부됩니다.`,
          `Holes ${far.map((s) => s.id).join(', ')} sit further than ${limit_um} µm from an electrode, so a submission would be refused.`)}
          <div className="row" style={{ marginTop: 6 }}><button type="button" className="btn sm" onClick={onto}>{t('가장 가까운 전극 위로 맞추기', 'Move it onto the nearest electrodes')}</button></div></div>
      )}
      {onBlocked.length > 0 && (
        <p className="small tl-low">{t(`구멍 ${onBlocked.map((s) => s.id).join(', ')}이(가) 정책상 금지된 채널 위에 있습니다.`,
          `Holes ${onBlocked.map((s) => s.id).join(', ')} are over channels the policy blocks.`)}</p>
      )}
    </div>
  )
}
