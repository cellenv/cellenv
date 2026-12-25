import { num } from '../../app/format'
import { t } from '../../i18n'

/** Culture-day charge: used so far, plus what this job would add, against the cap. */
export function BudgetMeter({ used, add = 0, cap, label }: { used: number; add?: number; cap: number | null; label?: string }) {
  if (!cap) return <div className="small muted">{label} {t('하루 한도 없음', 'no daily limit')} · {t('사용', 'used')} {num(used, 0)} nC</div>
  const pu = Math.min(100, (100 * used) / cap)
  const pa = Math.min(100 - pu, (100 * add) / cap)
  const share = (100 * add) / cap
  const over = used + add > cap
  return (
    <div className="stack" style={{ gap: 6 }}>
      <div className="row between small"><b>{label}</b><span className="muted">{num(used, 0)}{add ? ` + ${num(add, 0)}` : ''} / {num(cap, 0)} nC</span></div>
      <div className="meter" role="meter" aria-valuemin={0} aria-valuemax={cap} aria-valuenow={used + add}>
        <div className="used" style={{ width: `${pu}%` }} />
        <div className={over ? 'over' : 'add'} style={{ width: `${over ? 100 - pu : pa}%` }} />
      </div>
      <div className="small muted">{t('사용', 'Used')} {pu.toFixed(0)}%{add ? ` + ${t('이번 실행', 'this run')} ${share < 0.1 ? t('0.1% 미만', 'under 0.1%') : `${share.toFixed(1)}%`}` : ''}{over ? ` · ${t('한도 초과', 'over the limit')}` : ''}</div>
    </div>
  )
}
