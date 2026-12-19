import { STATE } from '../../i18n/ko'

const CLS: Record<string, string> = {
  COMPLETED: 'b-ok', RUNNING: 'b-run', ASSIGNED: 'b-run', QUEUED: 'b-idle', FAILED: 'b-bad', REJECTED: 'b-bad', CANCELLED: 'b-idle',
  online: 'b-ok', unreachable: 'b-bad', never_connected: 'b-idle', disabled: 'b-idle',
  active: 'b-ok', resting: 'b-idle', degraded: 'b-bad', retired: 'b-idle',
  pending: 'b-run', approved: 'b-ok', rejected: 'b-bad', superseded: 'b-idle',
  pass: 'b-ok', deny: 'b-bad', record: 'b-idle',
}
const KO: Record<string, string> = {
  ...STATE, online: '연결됨', unreachable: '연결 끊김', never_connected: '연결 전', disabled: '사용 중지',
  active: '활성', resting: '휴식', degraded: '상태 저하', retired: '폐기',
  pending: '승인 대기', approved: '적용 중', rejected: '반려', superseded: '이전 버전', pass: '통과', deny: '거부', record: '기록',
}

export function StatusBadge({ s }: { s: string }) {
  return <span className={`badge ${CLS[s] ?? 'b-idle'}`}>{KO[s] ?? s}</span>
}

/** Every screen that shows simulator data says so, so it is never mistaken for a real culture. */
export function SimulatedTag({ on = true }: { on?: boolean }) {
  return on ? <span className="badge b-sim" title="시뮬레이터 데이터입니다. 실제 배양체가 아닙니다.">시뮬레이션</span> : null
}
