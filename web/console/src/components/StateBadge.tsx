import type { JobState } from '../api/types'

const STYLE: Record<JobState, [string, string, string]> = {
  COMPLETED: ['#E6F4EA', '#166534', '완료'],
  RUNNING: ['#E8EEFB', '#1F4FA8', '실행 중'],
  QUEUED: ['#EEF0F3', '#3B4456', '대기'],
  REJECTED: ['#FDEDE3', '#9A3412', '거부'],
  FAILED: ['#FDE8E8', '#991B1B', '실패'],
}

export function StateBadge({ state }: { state: JobState }) {
  const [bg, fg, label] = STYLE[state]
  return <span className="badge" style={{ background: bg, color: fg }}>{label}</span>
}
