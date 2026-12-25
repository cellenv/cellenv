import type { Fix, Validation } from '../../api/types'
import { layerDetail, useLayerName } from '../../app/text'
import { num, short } from '../../app/format'
import { BudgetMeter } from './BudgetMeter'
import { DecisionChip } from './DecisionChip'
import { LANG, PARAM, t } from '../../i18n'

const RULES: [RegExp, (n: string) => string][] = [
  [/^Field required/, () => '값을 넣어 주세요'],
  [/greater than or equal to ([\d.]+)/, (n) => `${n} 이상이어야 합니다`], [/less than or equal to ([\d.]+)/, (n) => `${n} 이하여야 합니다`],
  [/greater than ([\d.]+)/, (n) => `${n}보다 커야 합니다`], [/less than ([\d.]+)/, (n) => `${n}보다 작아야 합니다`],
  [/multiple of ([\d.]+)/, (n) => `${n}의 배수여야 합니다`], [/at least (\d+) item/, (n) => `${n}개 이상 골라 주세요`], [/at most (\d+) item/, (n) => `${n}개까지만 고를 수 있습니다`],
  [/valid (?:integer|number)/, () => '숫자를 넣어 주세요'],
]
/** "param: message" from the server, with the parameter's name as shown in the form. */
function specError(e: string): string {
  const [, key, where, msg] = /^(\w+)([^:]*): (.*)$/s.exec(e) ?? []
  if (!key || !PARAM[key]) return e
  const rule = LANG === 'ko' ? RULES.find(([r]) => r.test(msg)) : undefined
  return `${PARAM[key]}${where}: ${rule ? rule[1](rule[0].exec(msg)?.[1] ?? '') : msg}`
}

/** Preflight result shown while composing: the server's jobs:validate, refreshed 300 ms after each edit. */
export function SafetyPanel({ v, busy, error, onFix }: { v: Validation | null; busy: boolean; error: string | null; onFix: (f: Fix) => void }) {
  const ln = useLayerName()
  return (
    <aside className="card stack" aria-live="polite">
      <div className="row between">
        <h2 style={{ margin: 0 }}>{t('안전 패널', 'Safety panel')}</h2>
        {v && <span className={`badge ${v.allowed ? 'b-ok' : 'b-bad'}`}>{busy ? t('검사 중…', 'Checking…') : v.allowed ? t('제출 가능', 'Can submit') : t('제출 불가', 'Cannot submit')}</span>}
      </div>
      {error && <div className="alert">{error}</div>}
      {!v && !error && <div className="muted small">{t('값을 넣으면 제출하기 전에 바로 검사합니다.', 'Enter values and they are checked before you submit.')}</div>}
      {v && (
        <>
          <div className="small muted">
            {t('적용 중인 정책', 'Policies in force')}: {v.layers.map((l) => `${ln(l.kind)} ${layerDetail(l.name)}`).join(', ')}
            {v.policy && <> · {t('지문', 'fingerprint')} <span className="mono">{short(v.policy.digest, 10)}</span></>}
          </div>
          {v.spec_errors.length > 0 && (
            <div className="alert" style={{ display: 'block' }}>
              <b>{t('고쳐야 할 입력값', 'Values to fix')}</b>
              <ul style={{ margin: '6px 0 0', paddingLeft: 18 }}>{v.spec_errors.map((e) => <li key={e}>{specError(e)}</li>)}</ul>
            </div>
          )}
          <div>{v.checks.map((c) => <DecisionChip key={c.code} check={c} fix={v.fixes[c.code]} onFix={onFix} />)}</div>
          {v.budget && (
            <BudgetMeter label={`${v.culture.label} ${t('오늘 준 전하', 'charge today')}`} used={v.budget.used_nc} add={v.budget.added_nc} cap={v.budget.cap_nc} />
          )}
          {v.estimate && <div className="small muted">{t(`이번 실행: 펄스 ${num(v.estimate.pulses)}개, 총 전하 ${num(v.estimate.charge_nc, 1)} nC`, `This run: ${num(v.estimate.pulses)} pulses, ${num(v.estimate.charge_nc, 1)} nC in total`)}</div>}
          <div className="small muted">{t('실행 직전에 장비 쪽에서 같은 검사를 한 번 더 하고, 실행 중에는 펄스마다 검사합니다.', 'The device agent runs the same checks again just before the run, and checks every pulse while it runs.')}</div>
        </>
      )}
    </aside>
  )
}
