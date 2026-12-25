import { useState } from 'react'
import { Link } from 'react-router'
import type { CultureTimeline, TimelineRun } from '../../api/types'
import { DISH, MOST_RINGS, onRing, ringPath, rings, wellness } from '../../app/cell'
import { num, time } from '../../app/format'
import { t, templateName } from '../../i18n'
import { StatusBadge } from '../experiment/StatusBadge'

const MARKS = 20
const cutOff = (r: TimelineRun) => r.state === 'FAILED' || r.state === 'CANCELLED'

/** What a culture has been through, as a tree keeps its years: one ring for each run, the oldest in the middle. */
export function CultureRings({ data, onRun }: { data: CultureTimeline; onRun: (id: string) => void }) {
  const [active, setActive] = useState<string | null>(null)
  const runs = data.days.flatMap((d) => d.runs), drawn = rings(runs), c = DISH.size / 2
  const newest = [...drawn].reverse()
  if (!runs.length) return <div className="muted">{t('최근 90일 동안 이 배양체에서 한 실행이 없습니다.', 'This culture has had no runs in the last 90 days.')}</div>
  return (
    <div className="stack">
      <div className="cr">
        <svg className="cr-dish" viewBox={`0 0 ${DISH.size} ${DISH.size}`} aria-hidden="true">
          {drawn.map(({ run: r, r: at, w, pitch }) => {
            const denied = Math.min(MARKS, r.denied ?? 0)
            return (
              <g key={r.id} className={`cr-ring ${wellness(r.health ?? null)} ${r.id === active ? 'on' : ''} ${active && r.id !== active ? 'off' : ''}`}
                onMouseEnter={() => setActive(r.id)} onMouseLeave={() => setActive(null)} onClick={() => onRun(r.id)}>
                <path className="line" d={ringPath(at)} strokeWidth={w} strokeDasharray={cutOff(r) ? '16 9' : undefined} />
                {Array.from({ length: denied }, (_, i) => { const a = -90 + (i - (denied - 1) / 2) * (640 / at); const p = onRing(at, a); return <path key={i} className="cp-denied" d="M-3 0H3" transform={`translate(${p.x} ${p.y}) rotate(${a + 90})`} /> })}
                <path className="hit" d={ringPath(at)} strokeWidth={pitch} />
              </g>)
          })}
          <circle className={`cr-core ${data.culture.simulated ? 'virtual' : ''}`} cx={c} cy={c} r={DISH.core - 4} />
          <text x={c} y={c + 5} textAnchor="middle">{data.culture.label}</text>
        </svg>
        <div className="scroll cr-list">
          <table>
            <thead><tr><th>{t('실행 (바깥 고리부터)', 'Run (outer ring first)')}</th><th>{t('건강 점수', 'Health')}</th><th>{t('허용한 전하', 'Charge admitted')}</th><th>{t('거부', 'Denied')}</th></tr></thead>
            <tbody>{newest.map(({ run: r }) => (
              <tr key={r.id} className={r.id === active ? 'on' : ''} onMouseEnter={() => setActive(r.id)} onMouseLeave={() => setActive(null)}>
                <td><button type="button" className="tm-link" onFocus={() => setActive(r.id)} onBlur={() => setActive(null)} onClick={() => onRun(r.id)}>{time(r.started_at)}</button> {templateName(r.template)} {r.state !== 'COMPLETED' && <StatusBadge s={r.state} />}</td>
                <td><span className="key"><i className={`cr-key ${wellness(r.health ?? null)}`} />{typeof r.health === 'number' ? r.health.toFixed(2) : t('기록 없음', 'no record')}</span></td>
                <td>{r.charge_nc === null ? t('결과 없음', 'no result') : `${num(r.charge_nc, 1)} nC`}</td>
                <td className={r.denied ? 'tl-low' : ''}>{r.denied ?? '—'}</td>
              </tr>))}</tbody>
          </table>
        </div>
      </div>
      <div className="row small muted" style={{ gap: '4px 16px' }}>
        <span className="key"><i className="cr-key well" />{t('건강 점수 0.9 이상', 'health 0.9 and up')}</span>
        <span className="key"><i className="cr-key fair" />{t('0.8 이상', '0.8 and up')}</span>
        <span className="key"><i className="cr-key low" />{t('0.8 미만', 'below 0.8')}</span>
        <span>{t('고리가 굵을수록 전하가 많습니다. 끊긴 고리는 도중에 끝난 실행이고, 고리 위의 짧은 주황 선은 거부된 펄스입니다.', 'A thicker ring had more charge. A broken one was cut off, and short orange marks on it are denied pulses.')}</span>
        {runs.length > MOST_RINGS && <span>{t(`최근 90일의 실행 ${runs.length}개 중 마지막 ${MOST_RINGS}개입니다.`, `The last ${MOST_RINGS} of ${runs.length} runs in 90 days.`)} <Link to="/jobs">{t('모든 실행 보기', 'See all runs')}</Link></span>}
      </div>
    </div>
  )
}
