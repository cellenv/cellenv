import type { Fix, Validation } from '../../api/types'
import { layerDetail, useLayerName } from '../../app/text'
import { num, short } from '../../app/format'
import { BudgetMeter } from './BudgetMeter'
import { DecisionChip } from './DecisionChip'
import { LANG, PARAM, t } from '../../i18n'

const RULES: [RegExp, (n: string) => string][] = [
  [/^Field required/, () => '값을 입력하세요'],
  [/greater than or equal to ([\d.]+)/, (n) => `${n} 이상이어야 합니다`], [/less than or equal to ([\d.]+)/, (n) => `${n} 이하여야 합니다`],
  [/greater than ([\d.]+)/, (n) => `${n}보다 커야 합니다`], [/less than ([\d.]+)/, (n) => `${n}보다 작아야 합니다`],
  [/multiple of ([\d.]+)/, (n) => `${n}의 배수여야 합니다`], [/at least (\d+) item/, (n) => `${n}개 이상 선택하세요`], [/at most (\d+) item/, (n) => `${n}개까지 선택할 수 있습니다`],
  [/valid (?:integer|number)/, () => '숫자를 입력하세요'],
]
/** "param: message" from the server, with the parameter's name as shown in the form. */
function specError(e: string): string {
  const [, key, where, msg] = /^(\w+)([^:]*): (.*)$/s.exec(e) ?? []
  if (!key || !PARAM[key]) return e
  const rule = LANG === 'ko' ? RULES.find(([r]) => r.test(msg)) : undefined
  return `${PARAM[key]}${where}: ${rule ? rule[1](rule[0].exec(msg)?.[1] ?? '') : msg}`
}

/** Preflight result shown while composing: the server's jobs:validate, refreshed 300 ms after each edit. */
export function SafetyPanel({ v, busy, error, onFix, hideFixes }: {
  v: Validation | null; busy: boolean; error: string | null; onFix: (f: Fix) => void
  /** Parameters this screen cannot write by hand -- channels a film decides -- so no button offers to. */
  hideFixes?: string[]
}) {
  const ln = useLayerName()
  return (
    <aside className="card stack" aria-live="polite">
      <div className="row between">
        <h2 style={{ margin: 0 }}>{t('안전 패널', 'Safety panel')}</h2>
        {v && <span className={`badge ${v.allowed ? 'b-ok' : 'b-bad'}`}>{busy ? t('검사 중…', 'Checking…') : v.allowed ? t('제출 가능', 'Can submit') : t('제출 불가', 'Cannot submit')}</span>}
      </div>
      {error && <div className="alert">{error}</div>}
      {!v && !error && <div className="muted small">{t('값을 입력하면 제출 전에 자동으로 검사합니다.', 'Enter values and they are checked before you submit.')}</div>}
      {v && (
        <>
          <div className="small muted">
            {t('적용 중인 정책', 'Policies in force')}: {v.layers.map((l) => `${ln(l.kind)} ${layerDetail(l.name)}`).join(', ')}
            {v.policy && <> · {t('해시', 'fingerprint')} <span className="mono">{short(v.policy.digest, 10)}</span></>}
          </div>
          {v.spec_errors.length > 0 && (
            <div className="alert" style={{ display: 'block' }}>
              <b>{t('수정이 필요한 입력값', 'Values to fix')}</b>
              <ul style={{ margin: '6px 0 0', paddingLeft: 18 }}>{v.spec_errors.map((e) => <li key={e}>{specError(e)}</li>)}</ul>
            </div>
          )}
          <div>{v.checks.map((c) => {
            const f = v.fixes[c.code]
            return <DecisionChip key={c.code} check={c} fix={f && hideFixes?.includes(f.param) ? undefined : f} onFix={onFix} />
          })}</div>
          {v.budget && (
            <BudgetMeter label={`${v.culture.label} ${t('오늘 사용 전하', 'charge today')}`} used={v.budget.used_nc} add={v.budget.added_nc} cap={v.budget.cap_nc} />
          )}
          {v.estimate && <div className="small muted">{t(`이번 실행: 펄스 ${num(v.estimate.pulses)}개, 총 전하 ${num(v.estimate.charge_nc, 1)} nC`, `This run: ${num(v.estimate.pulses)} pulses, ${num(v.estimate.charge_nc, 1)} nC in total`)}</div>}
          <div className="small muted">{t('제출 후 장비 검사와 펄스별 검사를 추가로 진행합니다.', 'The device repeats these checks before the run, and every pulse is checked while it runs.')}</div>
        </>
      )}
    </aside>
  )
}
