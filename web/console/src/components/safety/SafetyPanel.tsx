import type { Fix, Validation } from '../../api/types'
import { useLayerName } from '../../app/text'
import { short } from '../../app/format'
import { BudgetMeter } from './BudgetMeter'
import { DecisionChip } from './DecisionChip'

/** Preflight result shown while composing: the server's jobs:validate, refreshed 300 ms after each edit. */
export function SafetyPanel({ v, busy, error, onFix }: { v: Validation | null; busy: boolean; error: string | null; onFix: (f: Fix) => void }) {
  const ln = useLayerName()
  return (
    <aside className="card stack" aria-live="polite">
      <div className="row between">
        <h2 style={{ margin: 0 }}>안전 패널</h2>
        {v && <span className={`badge ${v.allowed ? 'b-ok' : 'b-bad'}`}>{busy ? '판정 중…' : v.allowed ? '제출 가능' : '제출 불가'}</span>}
      </div>
      {error && <div className="alert">{error}</div>}
      {!v && !error && <div className="muted small">값을 넣으면 제출 전에 바로 판정합니다.</div>}
      {v && (
        <>
          <div className="small muted">
            적용 정책: {v.layers.map((l) => `${ln(l.kind)} ${l.name}`).join(' ∩ ')}
            {v.policy && <> · digest <span className="mono">{short(v.policy.digest, 10)}</span></>}
          </div>
          {v.spec_errors.length > 0 && (
            <div className="alert" style={{ display: 'block' }}>
              <b>입력값 오류 (SPEC_INVALID)</b>
              <ul style={{ margin: '6px 0 0', paddingLeft: 18 }}>{v.spec_errors.map((e) => <li key={e}>{e}</li>)}</ul>
            </div>
          )}
          <div>{v.checks.map((c) => <DecisionChip key={c.code} check={c} fix={v.fixes[c.code]} onFix={onFix} />)}</div>
          {v.budget && (
            <BudgetMeter label={`${v.culture.label} 오늘 누적 전하`} used={v.budget.used_nc} add={v.budget.added_nc} cap={v.budget.cap_nc} />
          )}
          {v.estimate && <div className="small muted">펄스 {v.estimate.pulses}개 · 총 전하 {v.estimate.charge_nc.toFixed(1)} nC</div>}
          <div className="small muted">장비 에이전트가 실행 직전에 같은 검사를 한 번 더 하고, 실행 중에는 펄스마다 검사합니다.</div>
        </>
      )}
    </aside>
  )
}
