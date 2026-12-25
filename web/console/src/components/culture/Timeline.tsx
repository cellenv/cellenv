import { useLayoutEffect, useRef, useState } from 'react'
import { Link } from 'react-router'
import type { CultureTimeline, TimelineDay, TimelineRun } from '../../api/types'
import { num } from '../../app/format'
import { LOCALE, reason, t, templateName } from '../../i18n'
import { StatusBadge } from '../experiment/StatusBadge'

const H = 170
const nc = (v: number) => Math.round(v).toLocaleString(LOCALE)
const clock = (ts: number) => new Date(ts * 1000).toLocaleTimeString(LOCALE, { hour: '2-digit', minute: '2-digit' })
const dayLabel = (d: string) => new Date(`${d}T00:00:00Z`).toLocaleDateString(LOCALE, { month: 'numeric', day: 'numeric', timeZone: 'UTC' })
const cutOff = (r: TimelineRun) => r.state === 'FAILED' || r.state === 'CANCELLED'

/** A culture day by day. A column is as tall as that day's charge cap; the hatched part is what low health took away.
 *  The experiment being written sits on top of today, so it is seen against what the culture has already had. */
export function Timeline({ data, draft, active, onActive }: {
  data: CultureTimeline; draft: number | null; active: string | null; onActive: (run: string | null) => void
}) {
  const last = data.days[data.days.length - 1]
  const [picked, setPicked] = useState<string | null>(null)
  const day = data.days.find((d) => d.day === picked) ?? last
  const top = Math.max(1, ...data.days.map((d) => Math.max(d.full_cap_nc ?? 0, d.charge_nc + (d === last ? draft ?? 0 : 0))))
  // On a narrow screen the days scroll; start at today.
  const row = useRef<HTMLDivElement>(null)
  useLayoutEffect(() => { if (row.current) row.current.scrollLeft = row.current.scrollWidth }, [last.day])
  const px = (v: number) => (v / top) * H
  return (
    <div className="stack">
      <div ref={row} className="tl" role="group" aria-label={t('날짜별 자극 이력. 날짜를 고르면 그날의 실행이 아래에 나옵니다', 'Culture timeline. Pick a day to list its runs below')}>
        {data.days.map((d) => {
          const today = d === last, add = today ? draft ?? 0 : 0
          const over = d.cap_nc !== null && add > 0 && d.charge_nc + add > d.cap_nc
          return (
            <button key={d.day} type="button" className="tl-day" aria-pressed={d === day} onClick={() => setPicked(d.day)} aria-label={say(d, today)}>
              <span className="tl-head"><b>{today ? t('오늘', 'Today') : dayLabel(d.day)}</b>
                <span className={d.health !== null && d.health < 0.8 ? 'tl-low' : 'muted'}>{d.health === null ? '\u00a0' : `${t('건강', 'health')} ${d.health.toFixed(2)}`}</span></span>
              <span className="tl-col" style={{ height: H + 4 }}>
                {d.cap_nc !== null && <>
                  <i className="tl-room" style={{ height: px(d.cap_nc) }} />
                  {(d.full_cap_nc ?? 0) > d.cap_nc && <i className="tl-lost" style={{ bottom: px(d.cap_nc), height: px(d.full_cap_nc! - d.cap_nc) }} />}
                  <i className="tl-cap" style={{ bottom: px(d.cap_nc) }} />
                </>}
                <Blocks day={d} px={px} active={active} />
                {add > 0 && <i className={`tl-draft ${over ? 'over' : ''}`} style={{ bottom: px(d.charge_nc), height: Math.max(3, px(add)) }} />}
              </span>
              <span className="small muted">{d.charge_nc ? `${nc(d.charge_nc)} nC` : d.runs.length ? '0 nC' : t('자극 없음', 'no stimulation')}</span>
            </button>)
        })}
      </div>
      <div className="row small muted" style={{ gap: '4px 16px' }}>
        <span className="key"><i className="tl-run" />{t('사용한 전하', 'charge used')}</span>
        {data.days.some((d) => d.runs.some((r) => cutOff(r) && r.charge_nc)) && <span className="key"><i className="tl-run cut" />{t('도중에 끝난 실행', 'cut off')}</span>}
        <span className="key"><i className="tl-draft" />{t('지금 작성 중인 실험', 'the experiment you are writing')}</span>
        {data.days.some((d) => (d.full_cap_nc ?? 0) > (d.cap_nc ?? Infinity)) && <span className="key"><i className="tl-lost" />{t('건강 점수가 낮아 줄어든 한도', 'limit lost to low health')}</span>}
        <span>{t(`하루 한도는 UTC 날짜를 따르며, 여기 시각으로 ${clock(data.resets_at)}에 초기화됩니다`, `The daily budget counts UTC days: it restarts at ${clock(data.resets_at)} your time`)}</span>
      </div>
      <DayRuns day={day} today={day === last} active={active} onActive={onActive} />
    </div>
  )
}

function say(d: TimelineDay, today: boolean): string {
  const cap = d.cap_nc === null ? '' : t(`, 한도 ${nc(d.cap_nc)}`, ` of ${nc(d.cap_nc)}`)
  return `${today ? t('오늘', 'Today') : dayLabel(d.day)}: ${nc(d.charge_nc)}${cap} nC, ${t(`실행 ${d.runs.length}번`, `${d.runs.length} runs`)}`
}

/** Runs stacked from the bottom. What the budget counted and no listed run explains is drawn too, in grey. */
function Blocks({ day, px, active }: { day: TimelineDay; px: (v: number) => number; active: string | null }) {
  let y = 0
  const known = day.runs.reduce((a, r) => a + (r.charge_nc ?? 0), 0)
  const other = Math.max(0, day.charge_nc - known)
  const at = (h: number) => { const b = y; y += h; return b }
  return <>
    {other > 0.01 * day.charge_nc && other > 0 && <i className="tl-run other" style={{ bottom: at(px(other)), height: Math.max(1, px(other)) }} />}
    {day.runs.filter((r) => r.charge_nc).map((r) => {
      const h = px(r.charge_nc!)
      return <i key={r.id} className={`tl-run ${cutOff(r) ? 'cut' : ''} ${active === r.id ? 'on' : ''}`} style={{ bottom: at(h), height: Math.max(1, h - (h > 4 ? 1 : 0)) }} />
    })}
  </>
}

function DayRuns({ day, today, active, onActive }: { day: TimelineDay; today: boolean; active: string | null; onActive: (r: string | null) => void }) {
  const known = day.runs.reduce((a, r) => a + (r.charge_nc ?? 0), 0)
  if (!day.runs.length) return <div className="small muted">{today ? t('오늘은 아직 실행이 없습니다.', 'No runs yet today.') : t(`${dayLabel(day.day)}에는 실행이 없습니다. 그날의 한도는 기록되지 않습니다.`, `No runs on ${dayLabel(day.day)}, so that day's limit is not on record.`)}</div>
  return (
    <div className="tl-list">
      <table>
        <thead><tr><th>{today ? t('오늘의 실행', "Today's runs") : t(`${dayLabel(day.day)}의 실행`, `Runs on ${dayLabel(day.day)}`)}</th><th>{t('자극', 'Pulse')}</th><th>{t('허용한 전하', 'Charge admitted')}</th><th>{t('장비가 확인한 전하', 'Confirmed by device')}</th><th></th></tr></thead>
        <tbody>{[...day.runs].reverse().map((r) => (
          <tr key={r.id} className={active === r.id ? 'on' : ''} onMouseEnter={() => onActive(r.id)} onMouseLeave={() => onActive(null)} onFocus={() => onActive(r.id)} onBlur={() => onActive(null)}>
            <td><Link to={`/jobs/${r.id}`}>{clock(r.started_at)} · {templateName(r.template)}</Link> {r.state !== 'COMPLETED' && <StatusBadge s={r.state} />}{r.code && <div className="small muted">{reason(r.code)?.text}</div>}</td>
            <td className="small">{r.amplitude_ua !== null && r.width_us !== null ? `${num(r.amplitude_ua)} µA × ${num(r.width_us)} µs` : '—'}</td>
            <td className="small">{r.charge_nc !== null ? `${num(r.charge_nc, 1)} nC` : <span className="muted">{t('결과 없음', 'no result')}{r.planned_nc !== null && ` (${t('계획', 'planned')} ${num(r.planned_nc, 1)})`}</span>}</td>
            <td className="small">{r.delivered_nc === null ? '—' : `${num(r.delivered_nc, 1)} nC`}{!!r.unconfirmed && <b className="tl-low"> · {t(`확인되지 않은 펄스 ${r.unconfirmed}개`, `${r.unconfirmed} unconfirmed`)}</b>}</td>
            <td><Link className="small" to={`/compose?from=${r.id}`}>{t('이 설정 불러오기', 'Use these values')}</Link></td>
          </tr>))}</tbody>
      </table>
      {day.charge_nc - known > 0.01 * day.charge_nc + 0.01 && <div className="small muted">{t(`이 밖에 ${nc(day.charge_nc - known)} nC가 더 집계되었습니다. 결과가 없거나 자정을 넘긴 실행의 전하입니다.`, `The budget also counted ${nc(day.charge_nc - known)} nC that no result here explains (a run without a result, or one that crossed midnight).`)}</div>}
    </div>
  )
}
