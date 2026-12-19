import type { Check, Fix } from '../../api/types'
import { CHECK_LABEL, REASON } from '../../i18n/ko'
import { num, unit } from '../../app/format'
import { useLayerName } from '../../app/text'

/** Korean sentence from the check's numbers; falls back to the server's English message. */
export function say(c: Check): string {
  if ((c.value === null || c.value === undefined) && (c.limit === null || c.limit === undefined))
    return c.ok ? '확인됨' : `${REASON[c.code]?.text ?? c.message} (${c.message})`
  const u = c.unit ? ` ${unit(c.unit)}` : ''
  const vl = `${num(c.value)}${u}`, lm = `${num(c.limit)}${u}`
  switch (c.code) {
    case 'CHANNELS': return c.ok ? `${c.selected?.length ?? 0}개, 금지 채널 없음` : c.blocked?.length ? `금지 채널 포함: ${c.blocked.join(', ')}` : `채널 ${vl}, 한도 ${lm}`
    case 'HEALTH': return c.limit === null || c.limit === undefined ? `건강 ${num(c.value)} · 한도 그대로` : `건강 ${num(c.value)} · 한도 ×${num(c.limit)}`
    case 'CULTURE_BUDGET': return c.ok ? `오늘 ${vl} 사용 예정, 한도 ${lm}` : `오늘 누적 ${vl}가 한도 ${lm}를 넘습니다`
    case 'CULTURE_UNAVAILABLE': case 'CULTURE_DEGRADED': return c.message
    default: return c.ok ? `${vl} (한도 ${lm})` : `요청 ${vl}가 한도 ${lm}를 넘습니다`
  }
}

/** One check: pass/deny mark, what was compared, which layer set the limit, and a one-click fix. */
export function DecisionChip({ check, fix, onFix }: { check: Check; fix?: Fix; onFix?: (f: Fix) => void }) {
  const ln = useLayerName()
  return (
    <div className="check">
      <span className={`badge ${check.ok ? 'b-ok' : 'b-bad'}`} style={{ textAlign: 'center' }}>{check.ok ? '통과' : '거부'}</span>
      <div>
        <div className="row between">
          <b>{CHECK_LABEL[check.code] ?? check.code} <span className="mono muted">{check.code}</span></b>
          {check.source.length > 0 && <span className="small muted">출처: {check.source.map(ln).join(', ')}</span>}
        </div>
        <div className="small" style={{ color: check.ok ? 'var(--body)' : 'var(--bad)', marginTop: 2 }} title={check.message}>{say(check)}</div>
        {!check.ok && fix && onFix && (
          <button className="btn sm ghost" style={{ marginTop: 6 }} onClick={() => onFix(fix)}>
            {Array.isArray(fix.value) ? `채널 ${fix.value.join(', ')}만 남기기` : `${fix.value}${check.unit ? ' ' + unit(check.unit) : ''}로 맞추기`}
          </button>
        )}
      </div>
    </div>
  )
}
