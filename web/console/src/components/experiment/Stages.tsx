import { Link } from 'react-router'
import { STAGES, type Stage } from '../../app/stages'
import { t } from '../../i18n'

export { STAGES, stageOf, type Stage } from '../../app/stages'

const NAME: Record<Stage, string> = {
  compose: t('구성', 'Set up'), check: t('안전 검사', 'Safety check'), queued: t('대기', 'Queued'),
  running: t('실행', 'Running'), result: t('결과', 'Result'),
}

/** The five stages with the current one marked, and one next action under them. */
export function Stages({ at, next, done }: {
  at: Stage
  /** What to do next: one line, and at most one link. Nothing when the run needs nobody. */
  next?: { text: string; to?: string; label?: string } | null
  /** A run that ended on this stage: the stages after it never happened and are not drawn as to come. */
  done?: boolean
}) {
  const i = STAGES.indexOf(at)
  return (
    <nav className="stages" aria-label={t('실험의 단계', 'Stages of an experiment')}>
      <ol>
        {STAGES.map((s, n) => {
          const state = n < i ? 'past' : n === i ? 'now' : done ? 'skip' : 'next'
          return (
            <li key={s} className={state} aria-current={n === i ? 'step' : undefined}>
              <span className="n" aria-hidden="true">{n + 1}</span>
              <span>{NAME[s]}</span>
              <span className="vh">{state === 'past' ? t('지남', 'done') : state === 'now' ? t('현재 단계', 'current stage')
                : state === 'skip' ? t('해당 없음', 'not reached') : t('남음', 'to come')}</span>
            </li>
          )
        })}
      </ol>
      {next && <p className="small"><b>{t('다음 할 일', 'Next')}:</b> {next.text}
        {next.to && <> <Link to={next.to}>{next.label ?? t('열기', 'Open')}</Link></>}</p>}
    </nav>
  )
}
