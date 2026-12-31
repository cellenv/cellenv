import { Link } from 'react-router'
import type { Job, Overview } from '../../api/types'
import { ago, dur, num } from '../../app/format'
import { type Position, ROOMS, type RoomId, STATIONS, type StationId } from '../../app/rooms'
import { reason, t, templateName } from '../../i18n'
import { ROOM } from './names'

const TO: Record<StationId, string> = {
  ...Object.fromEntries(ROOMS.map((r) => [r.id, r.paths[0]])) as Record<RoomId, string>, queue: '/jobs?state=QUEUED',
}
const BAD = ['refused', 'refused-device', 'failed']

/** One sentence for what is happening now, and one for what follows from it. */
function headline(o: Overview, p: Position<Job>): [string, React.ReactNode] {
  const name = p.job ? templateName(p.job.template) : ''
  const run = p.job && <Link to={`/jobs/${p.job.id}`}>{t('실행 보기', 'Open the run')}</Link>
  switch (p.stage) {
    case 'running': {
      const n = o.counts.RUNNING ?? o.running.length
      return [n > 1 ? t(`실험 ${n}건 실행 중`, `${n} experiments running`) : t(`${name} 실행 중`, `${name} is running`),
        <>{p.job?.progress && t(`${num(p.job.progress.done)} / ${num(p.job.progress.total)} 진행 · `, `${num(p.job.progress.done)} of ${num(p.job.progress.total)} · `)}{p.job?.device_name} · {p.job?.culture_label} · {run}</>]
    }
    case 'assigned': return [t(`${name || '실험'} 장비 검사 중`, `${name || 'An experiment'} is at the device check`), <>{p.job?.device_name} {run}</>]
    case 'queued': return [t(`${name || '실험'} 대기 중`, `${name || 'An experiment'} is waiting`),
      <>{t(`대기 ${o.queue.length}건 · 예상 대기 ${dur(o.queue.wait_s)}`, `${o.queue.length} in the queue · expected wait ${dur(o.queue.wait_s)}`)} {run && <>· {run}</>}</>]
    case 'refused': return [t(`${name} 요청이 거부되었습니다`, `${name} was rejected`), <>{reason(p.job?.code)?.text} {run}</>]
    case 'refused-device': return [t(`${name} 요청이 장비 검사에서 거부되었습니다`, `${name} was rejected at the device check`), <>{reason(p.job?.code)?.text} {run}</>]
    case 'stopped': return [t(`${name} 실행이 중단되었습니다`, `${name} was stopped`), <>{ago(p.job?.ended_at)} · {run}</>]
    case 'failed': return [t(`${name} 실행이 실패했습니다`, `${name} failed`), <>{reason(p.job?.code)?.text} {run}</>]
    case 'done': return [t(`${name} 실행이 완료되었습니다`, `${name} is complete`), <>{ago(p.job?.ended_at)} · <Link to={`/jobs/${p.job?.id}/results`}>{t('결과 보기', 'Results')}</Link></>]
    default: {
      const c = o.cultures.find((x) => x.status === 'active' && x.budget?.cap_nc)
      return [t('실행 중인 실험이 없습니다', 'No experiment is running'),
        c?.budget?.cap_nc ? t(`${c.label} 오늘 잔여 전하 ${num(Math.max(0, c.budget.cap_nc - c.budget.used_nc), 0)} nC`, `${c.label} has ${num(Math.max(0, c.budget.cap_nc - c.budget.used_nc), 0)} nC left today`) : '']
    }
  }
}

/** The corridor every experiment walks along: the overview on the floor plan, and the main menu everywhere else. */
export function Corridor({ o, p, at }: { o: Overview | null; p: Position<Job>; at: RoomId | null }) {
  const home = at === null
  const pos = p.at === null ? STATIONS.length : STATIONS.indexOf(p.at)
  const [say, more] = o && home ? headline(o, p) : ['', '']
  const rejected = Object.values(o?.rejected_today ?? {}).reduce((a, b) => a + b, 0)
  const fact: Record<StationId, string> = {
    study: t('사전등록, 용어', 'Registration, terms'), prep: t('새 실험 작성', 'Set up a run'),
    gate: t(`오늘 거부 ${rejected}건`, `${rejected} rejected today`),
    queue: o?.queue.length ? t(`${o.queue.length}건 · 약 ${dur(o.queue.wait_s)}`, `${o.queue.length} · about ${dur(o.queue.wait_s)}`) : t('0건', 'none waiting'),
    inc: t(`실행 중 ${o?.counts.RUNNING ?? 0}건`, `${o?.counts.RUNNING ?? 0} running`),
    rec: t(`완료 ${num(o?.counts.COMPLETED ?? 0)}건`, `${num(o?.counts.COMPLETED ?? 0)} completed`),
  }
  const mark = (id: StationId): string => {
    if (id !== p.at) return ''
    if (p.stage === 'running') return p.job?.progress ? t(`${p.job.progress.done}회`, `${p.job.progress.done}`) : t('실행', 'run')
    if (BAD.includes(p.stage)) return p.stage === 'failed' ? t('실패', 'failed') : t('거부', 'rejected')
    return p.stage === 'assigned' ? t('검사', 'check') : ''
  }
  return (
    <section className={`corridor${home ? ' wide' : ''}`} aria-label={t('복도', 'Corridor')}>
      {home && o && (
        <div className="now">
          <div role="status"><h1>{say}</h1><p>{more}</p></div>
          <Link className="ledger" to="/audit">
            <span>{t(`감사 로그 ${num(o.chain.entries)}건`, `Audit log, ${num(o.chain.entries)} entries`)}{o.chain.signed ? ` · ${t('서명됨', 'signed')}` : ''}, <b className={o.chain.ok ? 'ok' : 'bad'}>{o.chain.ok ? t('이상 없음', 'intact') : t('확인 필요', 'needs a check')}</b></span>
            <i aria-hidden="true" /></Link>
        </div>)}
      <nav aria-label={t('주 메뉴', 'Main menu')}>
        <div className="track" aria-hidden="true"><i style={{ width: pos >= STATIONS.length ? '100%' : `calc(${(100 * pos) / STATIONS.length}% + 48px)` }} /></div>
        {STATIONS.map((id, i) => {
          const n = ROOMS.find((r) => r.id === id)?.n, m = mark(id)
          const cls = ['stop', id === 'study' ? 'open' : '', i > pos ? 'ahead' : '', id === at ? 'here' : '',
            id === p.at && p.stage === 'running' ? 'live' : '', id === p.at && BAD.includes(p.stage) ? 'no' : ''].filter(Boolean).join(' ')
          return (
            <Link key={id} to={TO[id]} className={cls} aria-current={id === at ? 'true' : undefined}>
              <span className="dot">{home ? <>{n ?? '…'}{m && ` ${m}`}</> : <>{n && `${n} `}{ROOM[id]}{m && ` ${m}`}</>}</span>
              {home && <><b>{ROOM[id]}</b><small>{fact[id]}</small></>}
            </Link>)
        })}
      </nav>
    </section>
  )
}
