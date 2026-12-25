import type { ChainStatus as CS } from '../../api/types'
import { num, short, time } from '../../app/format'
import { t } from '../../i18n'

export function ChainStatus({ c, compact }: { c: CS | null; compact?: boolean }) {
  if (!c) return <span className="muted small">{t('감사 기록 확인 중…', 'Checking the audit chain…')}</span>
  const broken = c.broken_at === null ? t('감사 기록 확인 필요', 'Audit log needs a look') : t(`감사 기록 #${c.broken_at}에서 끊김`, `Audit log broken at #${c.broken_at}`)
  const unwitnessed = c.ok && c.witness?.ok === false
  if (compact) return <span className={`badge ${c.ok && !unwitnessed ? 'b-ok' : 'b-bad'}`}>{unwitnessed ? t('감사 대조 파일 확인 필요', 'Audit witness needs a look') : c.ok ? t('감사 기록 이상 없음', 'Audit log intact') : broken}</span>
  return (
    <div className="stack" style={{ gap: 4 }}>
      <span className={`badge ${c.ok ? 'b-ok' : 'b-bad'}`} style={{ alignSelf: 'flex-start' }}>
        {c.ok ? t('이상 없음', 'Intact') : broken}
      </span>
      <div className="small muted">{t(`기록 ${num(c.entries)}건`, `${num(c.entries)} entries`)} · {t('마지막 해시', 'last hash')} <span className="mono">{short(c.head, 12)}</span> · {c.signed ? t('HMAC 서명 있음', 'HMAC signed') : t('서명 없음', 'not signed')}</div>
      {unwitnessed && <div className="small tl-low">{t('감사 기록은 온전하지만, 대조 파일을 읽거나 쓰지 못하고 있습니다.', 'The log is intact, but its witness file cannot be read or written.')} {c.witness?.error && <span className="mono">{c.witness.error}</span>}</div>}
      {c.checked_at && <div className="small muted">{t('확인한 시각', 'Checked')} {time(c.checked_at)}</div>}
    </div>
  )
}
