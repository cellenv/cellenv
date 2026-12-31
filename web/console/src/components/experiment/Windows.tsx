import { clockOf, hottest, rowsOf, spanOf, type Window } from '../../app/windows'
import { t } from '../../i18n'

/** The three pictures of a run against one clock: the electrodes, the window totals and the round trip.
 *
 *  Everything here is placed as a fraction of the same span, from the first window's start to the last
 *  one's end, so a slow answer and a quiet electrode line up by eye. Nothing is interpolated: a window is
 *  a block as wide as the time it covers, because that is what was recorded.
 */
export function Windows({ windows, stim = [], limit_ms }: {
  windows: Window[]
  /** The electrodes the run stimulates, which are kept even when they saw nothing. */
  stim?: number[]
  /** The decision interval, when the template has one: a round trip past it is why a run cannot keep up. */
  limit_ms?: number | null
}) {
  if (windows.length === 0) return null
  const clock = clockOf(windows)
  const rows = rowsOf(windows, stim)
  const most = hottest(windows, rows)
  const all = windows[0]?.counts.length ?? 0
  const quiet = Math.max(all - rows.length, 0)
  const loudest = Math.max(...windows.map((w) => w.spikes), 1)
  const slowest = Math.max(...windows.map((w) => w.round_trip_ms), limit_ms ?? 0, 1)
  // A simulator answers before the recording it is asked for has passed, so every round trip is zero. An
  // empty picture would read as broken; saying so reads as what it is.
  const instant = windows.every((w) => w.round_trip_ms === 0)
  const secs = (s: number) => `${(s - clock.from).toFixed(clock.span < 2 ? 2 : 1)} s`

  return (
    <div className="windows stack" style={{ gap: 10 }}>
      <p className="small muted">
        {t(`창 ${windows.length}개 · ${secs(clock.to)} 동안 · 세 도표가 같은 시간축입니다`,
           `${windows.length} windows over ${secs(clock.to)}, all three against the same clock`)}
        {quiet > 0 && ` · ${t(`전극 ${all}개 가운데 가장 바쁜 ${rows.length}개와 자극한 전극을 그렸습니다`,
                              `the busiest ${rows.length} of ${all} electrodes, and the stimulated ones`)}`}
      </p>

      <div className="wrow">
        <span className="wlab">{t('전극', 'Electrodes')}</span>
        <div className="wtrack wheat" style={{ height: rows.length * 9 + 2 }}>
          {rows.map((ch, i) => windows.map((w) => {
            const c = w.counts[ch] ?? 0
            const { left, width } = spanOf(w, clock)
            return (
              <i key={`${ch}-${w.n}`} className={`wcell ${stim.includes(ch) ? 'stim' : ''}`}
                 style={{ left: `${left * 100}%`, width: `${width * 100}%`, top: i * 9,
                          opacity: most ? 0.12 + 0.88 * (c / most) : 0.12 }}
                 title={t(`채널 ${ch} · 창 ${w.n} · 스파이크 ${c}개`, `Channel ${ch} · window ${w.n} · ${c} spikes`)} />
            )
          }))}
        </div>
        <span className="wend small muted" title={t(`채널 ${rows.join(', ')}`, `channels ${rows.join(', ')}`)}>
          {t(`전극 ${rows.length}개`, `${rows.length} of them`)}</span>
      </div>

      <div className="wrow">
        <span className="wlab">{t('창별 합계', 'Per window')}</span>
        <div className="wtrack wbars">
          {windows.map((w) => {
            const { left, width } = spanOf(w, clock)
            return (
              <i key={w.n} className={`wbar ${w.stimulated ? 'stim' : ''}`}
                 style={{ left: `${left * 100}%`, width: `${width * 100}%`, height: `${(w.spikes / loudest) * 100}%` }}
                 title={t(`창 ${w.n} · 스파이크 ${w.spikes}개${w.stimulated ? ' · 자극함' : ''}`,
                          `Window ${w.n} · ${w.spikes} spikes${w.stimulated ? ' · stimulated' : ''}`)} />
            )
          })}
        </div>
        <span className="wend small muted">{loudest}</span>
      </div>

      <div className="wrow">
        <span className="wlab">{t('왕복 시간', 'Round trip')}</span>
        <div className="wtrack wtrip">
          {limit_ms ? <i className="wlimit" style={{ bottom: `${(limit_ms / slowest) * 100}%` }}
                         title={t(`판단 간격 ${limit_ms} ms`, `decision interval ${limit_ms} ms`)} /> : null}
          {windows.map((w) => {
            const { left, width } = spanOf(w, clock)
            const over = limit_ms != null && w.round_trip_ms > limit_ms
            return (
              <i key={w.n} className={`wbar ${over ? 'over' : ''}`}
                 style={{ left: `${left * 100}%`, width: `${width * 100}%`,
                          height: `${(w.round_trip_ms / slowest) * 100}%` }}
                 title={t(`창 ${w.n} · 왕복 ${w.round_trip_ms} ms`, `Window ${w.n} · ${w.round_trip_ms} ms`)} />
            )
          })}
        </div>
        <span className="wend small muted">{instant ? '' : `${slowest.toFixed(slowest < 10 ? 1 : 0)} ms`}</span>
      </div>
      {instant && <p className="small muted" style={{ margin: '-4px 0 0 84px' }}>
        {t('이 장비는 기다림 없이 답했습니다. 왕복 시간은 모두 0 ms입니다.',
           'This device answered with no wait: every round trip was 0 ms.')}</p>}

      <div className="wrow">
        <span className="wlab" />
        <div className="wtrack waxis">
          <span className="small muted">0 s</span>
          <span className="small muted">{secs(clock.to)}</span>
        </div>
        <span className="wend" />
      </div>
    </div>
  )
}
