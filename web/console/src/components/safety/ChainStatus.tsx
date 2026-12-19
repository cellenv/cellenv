import type { ChainStatus as CS } from '../../api/types'
import { short, time } from '../../app/format'
import { t } from '../../i18n'

export function ChainStatus({ c, compact }: { c: CS | null; compact?: boolean }) {
  if (!c) return <span className="muted small">{t('감사 체인 확인 중…', 'Checking the audit chain…')}</span>
  if (compact) return <span className={`badge ${c.ok ? 'b-ok' : 'b-bad'}`}>{c.ok ? t('체인 검증됨', 'Chain verified') : `${t('체인 끊김', 'Chain broken at')} #${c.broken_at}`}</span>
  return (
    <div className="stack" style={{ gap: 4 }}>
      <span className={`badge ${c.ok ? 'b-ok' : 'b-bad'}`} style={{ alignSelf: 'flex-start' }}>
        {c.ok ? t('무결성 확인', 'Intact') : t(`#${c.broken_at}에서 끊김`, `Broken at #${c.broken_at}`)}
      </span>
      <div className="small muted">{t('기록', 'Entries')} {c.entries} · head <span className="mono">{short(c.head, 12)}</span> · {c.signed ? t('HMAC 서명', 'HMAC signed') : t('서명 키 없음', 'no signing key')}</div>
      {c.checked_at && <div className="small muted">{t('확인', 'Checked')} {time(c.checked_at)}</div>}
    </div>
  )
}
