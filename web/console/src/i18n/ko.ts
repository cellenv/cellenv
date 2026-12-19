// One sentence and one fix per reason code.
export const CHECK_LABEL: Record<string, string> = {
  HEALTH: '배양체 상태', CHANNELS: '채널', AMPLITUDE: '진폭', WIDTH: '펄스 폭', RATE: '주파수',
  RUN_BUDGET: '실험 전하', CULTURE_BUDGET: '배양체 예산', CULTURE_UNAVAILABLE: '배양체', CULTURE_DEGRADED: '배양체 상태', SPEC_INVALID: '입력값',
  REAL_ACCESS: '실제 장비 접근', QUOTA_EXCEEDED: '월 사용 한도',
}

export const REASON: Record<string, { text: string; fix: string }> = {
  SPEC_INVALID: { text: '입력값이 템플릿 형식에 맞지 않습니다.', fix: '빨간 칸의 값을 고치세요.' },
  SAFETY_ENVELOPE: { text: '안전 정책 한도를 넘는 값이 있습니다.', fix: '안전 패널의 수정 버튼으로 한도 안으로 맞추세요.' },
  CHANNELS: { text: '정책상 금지된 채널이 포함되었거나 한 번에 쓰는 채널이 너무 많습니다.', fix: '금지 채널을 빼세요.' },
  AMPLITUDE: { text: '진폭이 한도를 넘습니다.', fix: '진폭을 한도 값으로 낮추세요.' },
  WIDTH: { text: '펄스 폭이 한도를 넘거나 허용 단위가 아닙니다.', fix: '허용 단위로 맞추세요.' },
  RATE: { text: '채널당 자극 빈도가 한도를 넘습니다.', fix: '자극 간격을 늘리세요.' },
  RUN_BUDGET: { text: '이 실험의 총 전하가 한도를 넘습니다.', fix: '반복 횟수를 줄이세요.' },
  CULTURE_BUDGET: { text: '이 배양체의 오늘 누적 전하 한도를 넘습니다.', fix: '다른 배양체를 고르거나 내일 다시 실행하세요.' },
  CULTURE_UNAVAILABLE: { text: '배양체가 지금 실험할 수 있는 상태가 아닙니다.', fix: '활성 상태의 배양체를 고르세요.' },
  HEALTH: { text: '배양체 건강 점수가 낮아 한도가 줄었습니다.', fix: '휴식 후 다시 시도하거나 다른 배양체를 고르세요.' },
  NO_ELIGIBLE_CULTURE: { text: '실험할 수 있는 배양체가 없습니다.', fix: '운영자에게 배양체 등록을 요청하세요.' },
  HW_REJECTED: { text: '장비 에이전트가 자체 검사에서 거부했습니다.', fix: '장비 한도를 확인하세요.' },
  TEMPLATE_MISMATCH: { text: '장비 에이전트에 이 템플릿 버전이 없습니다.', fix: '에이전트를 업데이트하세요.' },
  CULTURE_DEGRADED: { text: '배양체 건강 점수가 기준(0.5) 아래라 실험을 받지 않습니다.', fix: '다른 배양체를 고르거나 연구실에 상태 확인을 요청하세요.' },
  LEASE_EXPIRED: { text: '예약 시간이 끝나 장비가 스스로 멈췄습니다.', fix: '반복 횟수를 줄이거나 시간을 더 잡으세요.' },
  AGENT_LOST: { text: '장비 에이전트와 30분 넘게 연결이 끊겼습니다.', fix: '장비 연결을 확인하세요. 자동으로 다시 실행하지 않습니다.' },
  INTERRUPTED: { text: '실행 중 서버가 재시작되었습니다.', fix: '배양체 상태를 확인한 뒤 다시 제출하세요.' },
  AUDIT_BROKEN: { text: '결과의 펄스 감사 기록이 검증되지 않았습니다.', fix: '결과를 쓰지 말고 운영자에게 알리세요.' },
  RESULT_CORRUPT: { text: '결과 파일이 손상되었습니다.', fix: '운영자에게 알리세요.' },
  CANCELLED: { text: '요청에 따라 중단했습니다. 그때까지의 기록은 남아 있습니다.', fix: '' },
  TEMPLATE_CHANGED: { text: '제출 후 서버의 템플릿 버전이 바뀌었습니다.', fix: '같은 설정으로 다시 제출하세요.' },
  INTERNAL: { text: '서버 내부 오류입니다.', fix: '로그를 확인하세요.' },
  REAL_ACCESS: { text: '실제 장비를 쓸 수 있는 상태가 아닙니다.', fix: '시뮬레이터로 먼저 실행하거나 접근 신청 상태를 확인하세요.' },
  QUOTA_EXCEEDED: { text: '월 사용 한도에 닿았습니다.', fix: '조직 관리자에게 한도 조정을 요청하세요.' },
}

export const STATE: Record<string, string> = {
  QUEUED: '대기', ASSIGNED: '배정됨', RUNNING: '실행 중', COMPLETED: '완료', FAILED: '실패', REJECTED: '거부', CANCELLED: '취소',
}
export const STAGE: Record<string, string> = {
  preflight: '사전 판정', submit: '제출', assign: '배정', admit: '장비 승인', progress: '진행', result: '결과',
  cancel: '취소', health: '건강', policy: '정책', device: '장비',
}
export const ROLE: Record<string, string> = { researcher: '연구원', approver: '승인자', operator: '운영자', admin: '관리자' }
export const LAYER: Record<string, string> = { device: '장비', lab: '연구실', project: '프로젝트', template: '템플릿', health: '건강 보정',
  organization: '조직', billing: '사용량' }
export const ITEM: Record<string, string> = {
  max_amplitude_ua: '최대 진폭', max_width_us: '최대 펄스 폭', max_pulses_per_channel_per_s: '채널당 최대 빈도',
  max_channels_per_stim: '한 번에 쓰는 채널', blocked_channels: '금지 채널', max_charge_per_run_nc: '실험당 전하',
  max_charge_per_culture_day_nc: '배양체 하루 전하', width_step_us: '펄스 폭 단위', channel_count: '채널 수',
}
export const TEMPLATE_TITLE: Record<string, string> = {
  baseline: '자발 활동 기준선', stim_response: '자극-반응', reservoir_features: '리저버 특징 추출',
  activity_clamp: '활동 유지 (폐루프)',
}

export const PARAM: Record<string, string> = {
  channels: '자극 채널', amplitude_ua: '진폭', width_us: '펄스 폭', trials: '반복 횟수', iti_s: '자극 간격',
  window_ms: '관찰 창', record: '원시 기록 저장', baseline_s: '전후 기준선', duration_s: '기록 시간', inputs: '입력 벡터', input_channels: '입력 채널',
  encoding: '인코딩', threshold: '임계값', max_pulses: '최대 펄스', stim_window_ms: '자극 창', bins: '시간 구간', rest_ms: '휴식',
  sense_channels: '감지 채널', target_spikes: '목표 스파이크 (창당)',
}

export function reason(code: string | null | undefined) {
  return code ? REASON[code] ?? { text: code, fix: '' } : null
}
