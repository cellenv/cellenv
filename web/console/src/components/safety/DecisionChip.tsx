import type { Check, Fix } from '../../api/types'
import { CHECK_LABEL, REASON, t } from '../../i18n'
import { num, unit } from '../../app/format'
import { useLayerName } from '../../app/text'

const pct = (v: unknown) => `${Math.round(Number(v) * 100)}%`

/** A sentence from the check's numbers; falls back to the server's English message. */
export function say(c: Check): string {
  if ((c.value === null || c.value === undefined) && (c.limit === null || c.limit === undefined)) {
    if (c.ok) return t('확인됨', 'OK')
    // The words for the code are the operator's. The server's own sentence follows only where the code
    // stands for more than it says (`wide`) or where this console does not know the code at all; it is on
    // the tooltip either way, which is where a bug report reads it.
    const known = REASON[c.code]
    return known && !known.wide ? known.text : `${known?.text ?? c.message} (${c.message})`
  }
  const u = c.unit ? ` ${unit(c.unit)}` : ''
  const vl = `${num(c.value)}${u}`, lm = `${num(c.limit)}${u}`
  const score = typeof c.value === 'number' ? c.value.toFixed(2) : num(c.value)
  switch (c.code) {
    case 'CHANNELS': return c.ok ? t(`${c.selected?.length ?? 0}개, 금지 채널 없음`, `${c.selected?.length ?? 0} channels, none blocked`) : c.blocked?.length ? t(`금지 채널 포함: ${c.blocked.join(', ')}`, `Blocked channels included: ${c.blocked.join(', ')}`) : t(`한 번에 ${vl}, 한도 ${lm}`, `${num(c.value)} channels, limit ${num(c.limit)}`)
    case 'HEALTH': return (c.scale ?? 1) >= 1 ? t(`건강 점수 ${score}, 한도 조정 없음`, `score ${score}, limits unchanged`) : t(`건강 점수 ${score}, 진폭과 전하 한도를 ${num(c.scale)}배로 줄임`, `score ${score}, amplitude and charge limits ×${num(c.scale)}`)
    case 'CULTURE_BUDGET': return c.ok ? t(`이번 실행까지 ${vl} (한도 ${lm})`, `${vl} with this run (limit ${lm})`) : t(`이번 실행까지 ${vl}, 한도 ${lm}를 넘습니다`, `${vl} today would exceed the limit ${lm}`)
    case 'CULTURE_UNAVAILABLE': case 'CULTURE_DEGRADED': return `${REASON[c.code]?.text ?? c.message}`
    case 'TEMPLATE_HELD': return t(`이전 실행 뒤 배양체 활동이 ${pct(c.value)} 줄었습니다 (보류 기준 ${pct(c.limit)}). 운영자가 해제해야 합니다`, `an earlier run left the culture ${pct(c.value)} less active (holds above ${pct(c.limit)}); an operator has to release it`)
    default: return c.ok ? t(`${vl} (한도 ${lm})`, `${vl} (limit ${lm})`) : t(`${vl}, 한도 ${lm}를 넘습니다`, `${vl} exceeds the limit ${lm}`)
  }
}

/** One check: pass/deny mark, what was compared, which layer set the limit, and a one-click fix. */
export function DecisionChip({ check, fix, onFix }: { check: Check; fix?: Fix; onFix?: (f: Fix) => void }) {
  const ln = useLayerName()
  return (
    <div className="check">
      <span className={`badge ${check.ok ? 'b-ok' : 'b-bad'}`} style={{ textAlign: 'center' }}>{check.ok ? t('통과', 'Pass') : t('거부', 'Deny')}</span>
      <div>
        <div className="row between">
          <b>{CHECK_LABEL[check.code] ?? check.code}</b>
          {check.source.length > 0 && <span className="small muted">{t('기준', 'Set by')}: {check.source.map(ln).join(', ')}</span>}
        </div>
        <div className="small" style={{ color: check.ok ? 'var(--body)' : 'var(--bad)', marginTop: 2 }} title={`${check.code}: ${check.message}`}>{say(check)}</div>
        {!check.ok && fix && onFix && (
          <button className="btn sm ghost" style={{ marginTop: 6 }} onClick={() => onFix(fix)}>
            {fix.param === 'trials' ? t(`반복을 ${fix.value}회로 줄이기`, `Reduce to ${fix.value} trials`)
              : Array.isArray(fix.value) ? t(`채널 ${fix.value.join(', ')}만 남기기`, `Keep only channels ${fix.value.join(', ')}`) : t(`${fix.value}${check.unit ? ' ' + unit(check.unit) : ''}로 맞추기`, `Set to ${fix.value}${check.unit ? ' ' + unit(check.unit) : ''}`)}
          </button>
        )}
      </div>
    </div>
  )
}
