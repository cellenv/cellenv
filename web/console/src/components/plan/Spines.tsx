import { useEffect, useRef } from 'react'
import { Link } from 'react-router'
import type { Job } from '../../api/types'
import { num, time } from '../../app/format'
import { STATE, t, templateName } from '../../i18n'

const day = (ts: number) => new Date(ts * 1000).toDateString()
const kind = (j: Job) => ['QUEUED', 'ASSIGNED', 'RUNNING'].includes(j.state) ? 'live' : j.state !== 'COMPLETED' ? 'cut'
  : j.template === 'activity_clamp' ? 'clamp' : j.charge_nc ? '' : 'rec-only'

/** Runs as volumes on a shelf, the newest on the right: as tall as the charge they used, with a gap between days.
 *  `quiet` is for a shelf that stands above the same runs in a table, which the keyboard already goes through. */
export function Spines({ jobs, quiet }: { jobs: Job[]; quiet?: boolean }) {
  const box = useRef<HTMLDivElement>(null)
  const last = jobs[0]?.id
  useEffect(() => { if (box.current) box.current.scrollLeft = box.current.scrollWidth }, [last])
  const top = Math.max(1, ...jobs.map((j) => j.charge_nc ?? 0))
  const row = [...jobs].reverse()
  return (
    <div className="stack" style={{ gap: 8 }}>
      <div className="shelf scroll" ref={box} aria-hidden={quiet || undefined}>
        {row.map((j, i) => {
          const says = `${time(j.created_at)} · ${templateName(j.template)} · ${STATE[j.state]} · ${num(j.charge_nc ?? 0, 0)} nC`
          return <Link key={j.id} to={`/jobs/${j.id}`} title={says} aria-label={says} tabIndex={quiet ? -1 : undefined}
            className={`spine ${kind(j)}${i && day(row[i - 1].created_at) !== day(j.created_at) ? ' gap' : ''}`}
            style={{ height: `${42 + 58 * Math.sqrt((j.charge_nc ?? 0) / top)}%` }}>{j.id.slice(-6)}</Link>
        })}
      </div>
      <p className="keys small muted">
        <span><i className="spine" />{t('자극 실행', 'Stimulated')}</span><span><i className="spine clamp" />{t('활동 유지', 'Activity clamp')}</span>
        <span><i className="spine rec-only" />{t('자극 없음', 'No stimulation')}</span><span><i className="spine cut" />{t('완료되지 않음', 'Not completed')}</span>
        <span>{t('높이: 사용 전하', 'Height: charge used')}</span></p>
    </div>
  )
}
