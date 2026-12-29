import { type CSSProperties, memo, useEffect, useMemo, useState } from 'react'
import type { Job, PulseLog, Vocabulary } from '../../api/types'
import { CELL, CHIP, LABEL, LIMITS, ROW, VIEW, type Lipid, arc, branch, dots, edge, line, link, lipids, shareOf, strip, times, upTo, usage } from '../../app/cell'
import { placed } from '../../app/array'
import { LIMIT_UNIT, num } from '../../app/format'
import { type Count, relationsOf, valueOf } from '../../app/terms'
import { LOCALE, reason, t } from '../../i18n'
import { nameOf, relationName, title } from '../../i18n/termText'

const count = (n: number) => n.toLocaleString(LOCALE)
const LIPIDS = lipids()
const BODY = line(Array.from({ length: 180 }, (_, i) => edge(i * 2))) + 'Z'
const DISH = ['species', 'cell_line', 'cell_type']
const LIMIT_NAME = [t('진폭', 'Amplitude'), t('펄스 폭', 'Pulse width'), t('동시 채널', 'Channels at once'), t('일일 전하', 'Charge that day'), t('실행 전하', 'Charge of the run'), t('빈도', 'Rate')]
const CLOSE = 0.9

/** Each outcome has a shape of its own, not only a colour. */
function Glyph({ kind }: { kind: string }) {
  if (kind === 'denied') return <path className="cp-denied" d="M-3 0H3" />
  if (kind === 'failed') return <path className="cp-failed" d="M-2.6 -2.6L2.6 2.6M2.6 -2.6L-2.6 2.6" />
  return <circle className={`cp-${kind}`} r={kind === 'unconfirmed' ? 2.6 : 3} />
}

/** The policy as a membrane. Each limit has a stretch of it, and its lipids fill as the run comes closer to the limit. */
const Membrane = memo(function Membrane({ shares, on }: { shares: string; on: string }) {
  const used = shares.split(' ').map(Number)                                    // one text, so that memo can compare it
  const fill = (l: Lipid) => (l.limit < 0 ? 'none' : used[l.limit] > 0 && l.share <= used[l.limit] ? (used[l.limit] >= CLOSE ? 'close' : 'used') : '')
  return (
    <g className={`cp-membrane ${on}`}>{LIPIDS.map((l, i) => <g key={i} className={fill(l)}>
      <path d={line([l.out, l.tailOut])} /><path d={line([l.in, l.tailIn])} /><circle cx={l.out.x} cy={l.out.y} r="3.4" /><circle cx={l.in.x} cy={l.in.y} r="3.4" /></g>)}
      {[-1, 1].map((s) => { const e = edge(180 + s * 7); return <rect key={s} className="cp-gate" x={e.x - 13} y={e.y - 4.5} width="26" height="9" rx="4.5" /> })}</g>)
})

/** A run as a cell. The template sends pulses at the membrane, which is the policy: a denied one stops at the limit that
 *  denied it, admitted ones come in. The slider goes back to any moment of the run, by the run's own clock. */
export function CellPicture({ v, job, counts, log, picked, onPick }: {
  v: Vocabulary; job: Job | null; counts: Record<string, Count>; log: PulseLog | null; picked: string; onPick: (k: string) => void
}) {
  const ps = useMemo(() => log?.pulses ?? [], [log])
  const ts = useMemo(() => times(ps), [ps])
  const drawn = useMemo(() => dots(ps), [ps])
  const used = useMemo(() => (log ? usage(log) : null), [log])
  const [at, setAt] = useState<number | null>(null)                             // null: the end of the run
  const [playing, setPlaying] = useState(false)
  const start = ts[0] ?? 0, end = ts[ts.length - 1] ?? 0
  const speed = Math.max(1, Math.ceil((end - start) / 12))
  useEffect(() => {
    if (!playing) return
    let frame = 0, before = performance.now()
    const step = (now: number) => {
      const dt = ((now - before) / 1000) * speed
      before = now
      setAt((a) => Math.min(end, (a ?? start) + dt))
      frame = requestAnimationFrame(step)
    }
    frame = requestAnimationFrame(step)
    return () => cancelAnimationFrame(frame)
  }, [playing, speed, start, end])
  useEffect(() => { if (playing && at !== null && at >= end) { setPlaying(false); setAt(null) } }, [playing, at, end])

  const k = at === null ? ps.length : upTo(ts, at)
  const values = used?.(k) ?? null
  const shares = LIMITS.map((l, i) => shareOf(values?.[i] ?? null, log?.limits?.[l.key]))
  // At the end the chip shows every electrode that stimulated; on the way, the ones of the latest admitted pulses.
  const recent = at === null ? 0 : upTo(ts, at - Math.max(0.1, speed * 0.2))
  // The sites as this run met them: the array written with the run, and a square of 64 only when there is
  // nothing to go by. A rig that is rewired later must not move the electrodes of a finished run.
  const chip = useMemo(() => {
    const geom = placed(job?.provenance?.device?.array, { turn: true })
    const span = CHIP.gap * 7
    if (!geom) {
      return { w: span, h: span, r: 1.9, sites: Array.from({ length: 64 }, (_, i) => ({ channel: i, x: (i % 8) * CHIP.gap, y: Math.floor(i / 8) * CHIP.gap })) }
    }
    const w = geom.aspect >= 1 ? span : span * geom.aspect, h = geom.aspect >= 1 ? span / geom.aspect : span
    // A dot has to fit the room the array leaves it: 32 sites along one line sit closer together than the
    // dot of an 8x8 grid is wide, and a chip of overlapping dots reads as a single bar.
    const r = Math.max(0.5, Math.min(1.9, (geom.dot * w) / 2))
    return { w, h, r, sites: geom.sites.map((s) => ({ channel: s.channel, x: s.x * w, y: s.y * h })) }
  }, [job])
  const lit = useMemo(() => new Set(ps.slice(recent, k).filter((p) => p.outcome !== 'denied').flatMap((p) => p.channels)), [ps, recent, k])
  const health = (job?.manifest?.safety as { health?: number } | undefined)?.health
  const on = (...ids: string[]) => (ids.includes(picked) ? 'on' : '')
  const kinds: string[] = picked === 'admitted' ? v.concepts.admitted.one_of ?? [] : ['delivered', 'failed', 'unconfirmed', 'denied'].includes(picked) ? [picked] : []
  const from = { x: LABEL.template.w, y: CELL.y }
  const links = relationsOf(v, picked).flatMap((r) => {
    const l = link(r.from, r.to)
    return l ? [{ r, ...l }] : []
  })
  return (
    <div className="stack">
      <div className="scroll cp-scroll">
        <div className="cp" style={{ width: VIEW.w, height: VIEW.h }} role="group" aria-label={t('세포로 그린 실행', 'The run drawn as a cell')}>
          <svg width={VIEW.w} height={VIEW.h} aria-hidden="true">
            <path className={`cp-body ${job?.simulated ? 'virtual' : ''} ${on('run')}`} d={BODY} />
            <path className="cp-track" d={arc(1, -19)} />
            {typeof health === 'number' && <path className={`cp-health ${on('health')}`} d={arc(health, -19)} />}
            <Membrane shares={shares.map((s) => s ?? 0).join(' ')} on={on('policy')} />
            <path className={`cp-stream ${on('request', 'template')}`} d={`M${from.x + 4} ${from.y}H${edge(180).x + 14}`} />
            <g className={`cp-chip ${on('device')}`}><rect x={CHIP.x - 8} y={CHIP.y - 8} width={chip.w + 16} height={chip.h + 16} rx="7" />
              {chip.sites.map((s) => <circle key={s.channel} className={lit.has(s.channel) ? 'lit' : ''}
                                             cx={CHIP.x + s.x} cy={CHIP.y + s.y} r={lit.has(s.channel) ? chip.r * 1.7 : chip.r} />)}</g>
            <path className="cp-lead" d={`M330 ${ROW}L${edge(-126, 12).x} ${edge(-126, 12).y}`} />
            {DISH.map((id) => { const known = job && valueOf(id, job); return (
              <g key={id} className={`cp-branch ${job && !known ? 'broken' : ''} ${on(id, 'culture')}`}><path d={branch(id)} /><circle cx={LABEL[id].x - 9} cy={LABEL[id].y + ROW / 2} r="6" /></g>) })}
            <path className={`cp-soma ${on('culture')} ${playing && lit.size ? 'hit' : ''}`} transform={`translate(8 ${CELL.y})`}
              d="M482 0C474 -34 508 -46 538 -39C566 -40 594 -22 596 0C594 24 566 40 536 38C506 44 476 32 482 0Z" />
            <g className={`${kinds.length ? 'cp-dim' : ''} ${playing ? 'cp-live' : ''}`}>{drawn.dots.filter((d) => d.i < k).map((d) => (
              <g key={d.i} className={`cp-dot ${d.kind === 'denied' ? 'back' : ''} ${kinds.includes(d.kind) ? 'on' : ''}`} transform={`translate(${d.at.x} ${d.at.y})`}>
                <g style={{ '--sx': `${from.x - d.at.x}px`, '--sy': `${from.y - d.at.y}px`, '--mx': `${d.turn.x - d.at.x}px`, '--my': `${d.turn.y - d.at.y}px` } as CSSProperties}>
                  <g transform={`rotate(${d.tilt})`}><Glyph kind={d.kind} /></g></g></g>))}</g>
            {links.map(({ r, a, b }) => <path key={`${r.from}>${r.to}`} className="cp-link" d={`M${a.x} ${a.y}L${b.x} ${b.y}`} />)}
          </svg>
          {LIMITS.map((l, i) => {
            const p = edge(l.at, 20 + 10 * drawn.rows[i]), side = l.at === -101 || l.at === 101 ? 'mid' : Math.abs(l.at) > 90 ? 'west' : 'east'
            const cap = log?.limits?.[l.key], v0 = values?.[i] ?? null, u = LIMIT_UNIT[l.key] ?? t('개', '')
            const stopped = ps.slice(0, k).filter((x) => x.code === l.code).length
            return (
              <div key={l.key} className={`cp-limit ${side} ${l.at < 0 ? 'up' : 'down'}`} style={{ left: p.x, top: p.y }}>
                <b>{LIMIT_NAME[i]}</b>
                {job && log && <span className={(shares[i] ?? 0) >= CLOSE ? 'tl-low' : ''}>{log.limits && cap === null ? t('한도 없음', 'no limit') : `${v0 === null ? '?' : num(v0, 1)} / ${cap === undefined ? '?' : num(cap, 1)} ${u}`}</span>}
                {stopped > 0 && <span className="tl-low" title={reason(l.code)?.text}>{t(`거부 ${count(stopped)}`, `${count(stopped)} denied`)}</span>}
              </div>)
          })}
          {links.map(({ r, at: p }) => <span key={`${r.from}>${r.to}`} className="cp-rel" style={{ left: p.x, top: p.y }}>{relationName(r)}</span>)}
          {Object.entries(LABEL).map(([id, l]) => {
            const value = job && valueOf(id, job)
            return (
              <button key={id} type="button" className={`cp-name ${id}`} aria-pressed={id === picked} style={{ left: l.x, top: l.y, width: l.w, height: ROW }} title={value ?? undefined} onClick={() => onPick(id)}>
                <span className="n">{title(nameOf(v, id))}</span>
                {job && (value ? <span className="v">{value}</span> : <span className="none">{t('미입력', 'not stated')}</span>)}
              </button>)
          })}
        </div>
      </div>
      {ps.length > 1 && end > start && <Clock log={log!} ts={ts} at={at} k={k} speed={speed} playing={playing}
        onAt={(x) => { setPlaying(false); setAt(x >= end ? null : x) }} onPlay={() => { if (!playing && at === null) setAt(start); setPlaying(!playing) }} />}
      <Sum v={v} job={job} counts={counts} picked={picked} onPick={onPick} />
      <div className="small muted">
        {!job ? t('실행을 선택하면 해당 실행의 값과 펄스가 표시됩니다.', 'Choose a run to see its values and pulses in the picture.')
          : counts.request.n === null || !log ? t('이 실행에는 펄스 수를 확인할 감사 기록이 없습니다.', 'This run has no audit log to count its pulses from.')
          : counts.request.n === 0 ? t('이 실행은 자극을 요청하지 않았습니다.', 'This run asked for no stimulation.')
          : <>{t('막의 각 구간은 한도 1개를 나타내며, 색이 채워진 정도는 한도 사용률입니다. ', 'Each stretch of the membrane is one limit, filled by how close the admitted pulses came to it. ')}
            {drawn.per > 1 ? t(`점 1개는 최대 펄스 ${count(drawn.per)}개이며, `, `One dot is up to ${count(drawn.per)} pulses, `) : t('점 1개는 펄스 1개이며, ', 'One dot is one pulse, ')}
            {t('안쪽일수록 먼저 요청된 펄스입니다.', 'and the ones in the middle came first.')}
            {!log.limits && ` ${t('이 실행에 적용된 정책을 확인할 수 없어 한도를 표시하지 않습니다.', 'The policy this run was held to cannot be told, so no limit is shown.')}`}
            {log.day_before_nc === null && ` ${t('당일 이전 실행 중 전하 기록이 없는 실행이 있거나 이 실행이 자정(UTC)을 넘겨 일일 전하를 표시하지 않습니다.', 'The charge that day is not shown: an earlier run did not record its own, or this one went past midnight UTC.')}`}
            {log.total > ps.length && ` ${t(`펄스 ${count(log.total)}개 중 처음 ${count(ps.length)}개만 그렸습니다.`, `Only the first ${count(ps.length)} of ${count(log.total)} pulses are drawn.`)}`}</>}
      </div>
    </div>
  )
}

/** The run's own clock: when its pulses were asked for, and a slider to any moment of it. */
function Clock({ log, ts, at, k, speed, playing, onAt, onPlay }: {
  log: PulseLog; ts: number[]; at: number | null; k: number; speed: number; playing: boolean; onAt: (t: number) => void; onPlay: () => void
}) {
  const s = useMemo(() => strip(log.pulses, ts), [log, ts])
  const start = ts[0], end = ts[ts.length - 1], now = at ?? end, n = s.ok.length, x = ((now - start) / (end - start)) * n
  const sec = (v: number) => t(`${num(v, 1)}초`, `${num(v, 1)} s`)
  const denied = log.pulses.slice(0, k).filter((p) => p.outcome === 'denied').length
  return (
    <div className="cp-clock">
      <button type="button" className="btn sm ghost" onClick={onPlay}>{playing ? t('일시 정지', 'Pause') : t('재생', 'Play')}</button>
      <div className="cp-time">
        <svg viewBox={`0 0 ${n} 40`} preserveAspectRatio="none" aria-hidden="true">
          {s.ok.map((c, i) => c > 0 && <rect key={i} className={i < x ? 'ok' : 'ok later'} x={i + 0.2} y={26 - (c / s.top) * 26} width="0.6" height={(c / s.top) * 26} />)}
          {s.denied.map((c, i) => c > 0 && <rect key={`d${i}`} className={i < x ? 'no' : 'no later'} x={i + 0.2} y="28" width="0.6" height={2 + (c / s.top) * 10} />)}
        </svg>
        <input type="range" min={start} max={end} step={(end - start) / 1000} value={now} onChange={(e) => onAt(Number(e.target.value))}
          aria-label={t('실행의 시각', 'Moment of the run')} aria-valuetext={sec(now)} />
      </div>
      <div className="small cp-now"><b>{sec(now)}</b> / {sec(end)}<br /><span className="muted">{t(`요청 ${count(k)} · 거부 ${count(denied)}`, `${count(k)} asked · ${count(denied)} denied`)}{speed > 1 && ` · ${t(`${speed}배속`, `${speed}×`)}`}</span></div>
    </div>
  )
}

/** The counts behind the dots, written as the sums the vocabulary promises. */
function Sum({ v, job, counts, picked, onPick }: { v: Vocabulary; job: Job | null; counts: Record<string, Count>; picked: string; onPick: (k: string) => void }) {
  const cell = (k: string) => {
    const c = counts[k]
    return (
      <button type="button" className="cp-sum" aria-pressed={k === picked} onClick={() => onPick(k)}>
        <span className="n">{!v.concepts[k].one_of && <svg width="12" height="12" viewBox="-6 -6 12 12" aria-hidden="true"><Glyph kind={k} /></svg>}{title(nameOf(v, k))}</span>
        {job && <span className="v">{c.n === null ? t('기록 없음', 'no record') : count(c.n)}{c.charge !== null && <small> {c.charge.toLocaleString(LOCALE, { maximumFractionDigits: 1 })} nC</small>}</span>}
      </button>)
  }
  const sum = (k: string) => {
    const parts = v.concepts[k].one_of ?? [], ns = parts.map((x) => counts[x].n), whole = counts[k].n
    const holds = whole === null || ns.some((n) => n === null) || ns.reduce<number>((a, n) => a + n!, 0) === whole
    return <div className="cp-line">{cell(k)}<span className={holds ? '' : 'tl-low'}>{holds ? '=' : '≠'}</span>{parts.map((x, i) => <span key={x} className="cp-part">{i > 0 && <span>+</span>}{cell(x)}</span>)}
      {!holds && <span className="small tl-low">{t('합계가 일치하지 않습니다. 감사 기록을 확인하세요.', 'These do not add up. Check the audit log.')}</span>}</div>
  }
  return <div className="cp-sums">{sum('request')}{sum('admitted')}</div>
}
