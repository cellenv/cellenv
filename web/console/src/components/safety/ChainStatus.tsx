import type { ChainStatus as CS } from '../../api/types'
import { short, time } from '../../app/format'

export function ChainStatus({ c, compact }: { c: CS | null; compact?: boolean }) {
  if (!c) return <span className="muted small">감사 체인 확인 중…</span>
  if (compact) return <span className={`badge ${c.ok ? 'b-ok' : 'b-bad'}`}>{c.ok ? '체인 검증됨' : `체인 끊김 #${c.broken_at}`}</span>
  return (
    <div className="stack" style={{ gap: 4 }}>
      <span className={`badge ${c.ok ? 'b-ok' : 'b-bad'}`} style={{ alignSelf: 'flex-start' }}>
        {c.ok ? '무결성 확인' : `#${c.broken_at}에서 끊김`}
      </span>
      <div className="small muted">기록 {c.entries}건 · head <span className="mono">{short(c.head, 12)}</span> · {c.signed ? 'HMAC 서명' : '서명 키 없음'}</div>
      {c.checked_at && <div className="small muted">확인 {time(c.checked_at)}</div>}
    </div>
  )
}
