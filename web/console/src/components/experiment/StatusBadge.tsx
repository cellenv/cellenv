import { STATE, t } from '../../i18n'

const CLS: Record<string, string> = {
  COMPLETED: 'b-ok', RUNNING: 'b-run', ASSIGNED: 'b-run', QUEUED: 'b-idle', FAILED: 'b-bad', REJECTED: 'b-bad', CANCELLED: 'b-idle',
  online: 'b-ok', unreachable: 'b-bad', never_connected: 'b-idle', disabled: 'b-idle',
  active: 'b-ok', resting: 'b-idle', degraded: 'b-bad', retired: 'b-idle',
  pending: 'b-run', approved: 'b-ok', rejected: 'b-bad', superseded: 'b-idle',
  pass: 'b-ok', deny: 'b-bad', record: 'b-idle',
}
/** Every state on screen, in words. */
export const STATUS: Record<string, string> = {
  ...STATE, online: t('연결됨', 'Online'), unreachable: t('연결 끊김', 'Unreachable'), never_connected: t('연결된 적 없음', 'Never connected'), disabled: t('사용 안 함', 'Disabled'),
  active: t('활성', 'Active'), resting: t('휴식 중', 'Resting'), degraded: t('상태 나쁨', 'Degraded'), retired: t('폐기', 'Retired'),
  pending: t('승인 대기', 'Pending approval'), approved: t('적용 중', 'In force'), rejected: t('반려됨', 'Rejected'), superseded: t('이전 버전', 'Superseded'), pass: t('통과', 'Pass'), deny: t('거부', 'Deny'), record: t('기록', 'Record'),
}

export function StatusBadge({ s }: { s: string }) {
  return <span className={`badge ${CLS[s] ?? 'b-idle'}`}>{STATUS[s] ?? s}</span>
}

/** Every screen that shows simulator data says so, so it is never mistaken for a real culture. */
export function SimulatedTag({ on = true }: { on?: boolean }) {
  return on ? <span className="badge b-sim" title={t('시뮬레이터 데이터입니다. 실제 배양체가 아닙니다.', 'Simulator data, not a real culture.')}>{t('시뮬레이션', 'Simulated')}</span> : null
}
