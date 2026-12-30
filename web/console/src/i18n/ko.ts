// One sentence and one fix per reason code.
export const CHECK_LABEL: Record<string, string> = {
  HEALTH: '배양체 건강', CHANNELS: '채널', AMPLITUDE: '진폭', WIDTH: '펄스 폭', RATE: '자극 빈도',
  RUN_BUDGET: '실행당 전하', CULTURE_BUDGET: '배양체 일일 전하', CULTURE_UNAVAILABLE: '배양체', CULTURE_DEGRADED: '배양체 건강', TEMPLATE_HELD: '활동 급감 보류', SPEC_INVALID: '입력값',
  REAL_ACCESS: '실제 장비 접근', QUOTA_EXCEEDED: '월 사용 한도',
  VALIDATION_REQUIRED: '장비 검증', LOOP_TOO_SLOW: '왕복 시간', PLACEMENT_INVALID: '필름 위치', PLACEMENT_REQUIRED: '필름 위치', ARRAY_CHANGED: '배열 변경',
}

export const REASON: Record<string, { text: string; fix: string; wide?: boolean }> = {
  SPEC_INVALID: { text: '템플릿에 맞지 않는 입력값이 있습니다.', fix: '작업대의 안전 패널에 표시된 값을 수정하세요.', wide: true },
  SAFETY_ENVELOPE: { text: '안전 정책 한도를 초과한 값이 있습니다.', fix: '작업대의 안전 패널에서 값을 한도 안으로 맞추세요.' },
  CHANNELS: { text: '금지된 채널이 들어 있거나 한 번에 쓰는 채널이 너무 많습니다.', fix: '금지 채널을 빼거나 채널 수를 줄이세요.' },
  AMPLITUDE: { text: '진폭이 한도를 초과합니다.', fix: '진폭을 한도까지 낮추세요.' },
  WIDTH: { text: '펄스 폭이 한도를 초과하거나 설정할 수 있는 간격에 맞지 않습니다.', fix: '한도 안에서 간격에 맞는 값을 선택하세요.' },
  RATE: { text: '채널당 자극 빈도가 한도를 초과합니다.', fix: '자극 간격을 늘리세요.' },
  RUN_BUDGET: { text: '이번 실행의 총 전하가 한도를 초과합니다.', fix: '반복 횟수를 줄이세요.' },
  CULTURE_BUDGET: { text: '이 배양체의 일일 전하 한도를 초과합니다.', fix: '다른 배양체를 선택하거나 내일 다시 실행하세요.' },
  CULTURE_UNAVAILABLE: { text: '현재 이 배양체로 실험할 수 없습니다.', fix: '활성 상태의 배양체를 선택하세요.' },
  HEALTH: { text: '배양체 건강 점수가 낮아 한도가 줄었습니다.', fix: '쉬게 한 뒤 다시 시도하거나 다른 배양체를 선택하세요.' },
  NO_ELIGIBLE_CULTURE: { text: '실험할 수 있는 배양체가 없습니다.', fix: '운영자에게 배양체 등록을 요청하세요.' },
  HW_REJECTED: { text: '장비 에이전트의 자체 검사에서 거부되었습니다.', fix: '장비 한도를 확인하세요.' },
  TEMPLATE_MISMATCH: { text: '장비 에이전트에 이 템플릿 버전이 없습니다.', fix: '에이전트를 업데이트하세요.' },
  SIGNATURE_INVALID: { text: '게이트웨이가 보낸 배정 메시지의 서명을 장비 에이전트가 확인하지 못했습니다.', fix: '서버의 CELLENV_GATEWAY_KEY와 에이전트의 게이트웨이 키를 같게 맞춰 주세요.' },
  CULTURE_DEGRADED: { text: '배양체 건강 점수가 기준(0.5)보다 낮아 실험할 수 없습니다.', fix: '다른 배양체를 선택하거나 연구실에 상태 확인을 요청하세요.' },
  TEMPLATE_HELD: { text: '이전 실행 뒤 배양체 활동이 크게 줄어 이 템플릿이 보류되었습니다.', fix: '운영자가 배양체를 확인하고 보류를 해제하면 다시 실행할 수 있습니다.' },
  LEASE_EXPIRED: { text: '예약한 시간이 끝나 장비가 자동으로 중단되었습니다.', fix: '반복 횟수를 줄이거나 예약 시간을 늘리세요.' },
  STUDY_MISMATCH: { text: '사전등록한 프로토콜과 다른 실행입니다.', fix: '등록한 값 그대로 제출하거나, 새 연구로 사전등록하세요.' },
  STUDY_EMPTY: { text: '이 연구에는 아직 완료된 실행이 없습니다.', fix: '군에 실행을 1건 이상 채운 뒤 다시 시도하세요.' },
  APPROVAL_REQUIRED: { text: '윤리 승인 번호와 기간이 없어 사전등록할 수 없습니다.', fix: '승인 번호와 시작·종료 날짜를 입력하세요.' },
  APPROVAL_EXPIRED: { text: '윤리 승인 기간이 지났습니다.', fix: '갱신한 승인 정보를 등록한 뒤 다시 제출하세요.' },
  ANALYSIS_UNAVAILABLE: { text: '군 간 차이를 추정하기에는 실행 수가 부족합니다.', fix: '각 군에 실행을 더 채운 뒤 다시 확인하세요.', wide: true },
  LAKE_UNAVAILABLE: { text: '연구 데이터를 모아 내보내지 못했습니다.', fix: '실행 결과 파일이 모두 있는지 확인하고, 계속되면 운영자에게 알리세요.', wide: true },
  STUDY_CLOSED: { text: '종료된 연구에는 실행을 추가할 수 없습니다.', fix: '새 연구를 사전등록하세요.' },
  STUDY_COMPLETE: { text: '모든 군이 계획한 횟수를 채웠습니다.', fix: '분석으로 넘어가거나, 새 연구를 사전등록하세요.' },
  AGENT_LOST: { text: '장비 에이전트와 연결이 30분 넘게 끊겼습니다.', fix: '장비 연결을 확인하세요. 자동으로 다시 실행하지 않습니다.' },
  INTERRUPTED: { text: '실행 도중 서버가 다시 시작되어 중단되었습니다.', fix: '배양체 상태를 확인한 뒤 다시 제출하세요.' },
  AUDIT_BROKEN: { text: '펄스 감사 기록이 온전한지 확인하지 못했습니다.', fix: '이 결과를 사용하지 말고 운영자에게 알리세요.' },
  RESULT_CORRUPT: { text: '결과 파일이 손상되었습니다.', fix: '운영자에게 알리세요.' },
  CANCELLED: { text: '요청에 따라 중단했습니다. 측정한 데까지의 기록은 그대로 남습니다.', fix: '' },
  TEMPLATE_CHANGED: { text: '제출한 뒤 서버의 템플릿 버전이 바뀌었습니다.', fix: '같은 설정으로 다시 제출하세요.' },
  INTERNAL: { text: '서버 내부 오류가 발생했습니다.', fix: '서버 로그를 확인하세요.' },
  REAL_ACCESS: { text: '아직 실제 장비를 사용할 수 없습니다.', fix: '시뮬레이터로 먼저 실행하거나 접근 신청 상태를 확인하세요.' },
  QUOTA_EXCEEDED: { text: '이번 달 사용 한도에 도달했습니다.', fix: '조직 관리자에게 한도 조정을 요청하세요.', wide: true },
  DECLARATION_REQUIRED: { text: '이 장비에는 등록된 명세가 없어서, 검증해도 비교할 것이 없습니다.', fix: '장비 화면에서 배열·채널 수·호출을 등록한 뒤 검증을 실행하세요.' },
  VALIDATION_REQUIRED: { text: '이 장비에는 지금 쓸 수 있는 검증 기록이 없거나, 기록이 왕복 시간을 재지 않았습니다.', fix: '작업대에서 장비 검증 템플릿을 한 번 실행한 뒤 다시 제출하세요.' },
  LOOP_TOO_SLOW: { text: '이 장비의 왕복 시간이 이 실행의 판단 간격보다 깁니다.', fix: '관찰 시간을 늘리거나 더 빠른 장비에서 실행하세요. 다시 검증해도 빨라지지는 않습니다.', wide: true },
  PLACEMENT_INVALID: { text: '필름을 이 장비에 놓을 수 없습니다.', fix: '표시된 구멍을 옮기거나 필름을 다시 맞춘 뒤 제출하세요.', wide: true },
  PLACEMENT_REQUIRED: { text: '이 연구는 필름을 등록했으므로, 실행에는 필름을 놓은 자리가 필요합니다.', fix: '배열 위에 필름을 놓은 뒤 다시 제출하세요.', wide: true },
  ARRAY_CHANGED: { text: '대기하는 동안 장비의 전극 배열이 바뀌어 실행하지 않았습니다.', fix: '필름을 다시 맞춘 뒤 제출하세요.', wide: true },
  REPLAY_DEVICE: { text: '기록을 되돌리는 장비는 연구의 군에 넣을 수 없습니다.', fix: '재생은 독립 실행으로 수행하고, 군은 실제 장비나 시뮬레이터로 채우세요.' },
  BUSY: { text: '장비가 다른 실행을 하고 있어 대기열로 돌아갔습니다.', fix: '기다리면 차례가 됩니다. 급하면 다른 장비를 선택하세요.' },
  NOT_FOUND: { text: '요청한 것을 찾을 수 없습니다.', fix: '목록에서 다시 선택하세요. 사이에 지워졌을 수 있습니다.', wide: true },
  CONFLICT: { text: '현재 상태에서는 할 수 없는 요청입니다.', fix: '화면을 새로 불러와 현재 상태를 확인한 뒤 다시 하세요.', wide: true },
  BAD_REQUEST: { text: '요청에 빠지거나 잘못된 값이 있습니다.', fix: '값을 확인하고 다시 제출하세요.', wide: true },
  FORBIDDEN: { text: '이 작업을 할 권한이 없습니다.', fix: '운영자에게 권한을 요청하세요.', wide: true },
  UNAUTHENTICATED: { text: '로그인이 필요합니다.', fix: '다시 로그인하세요.', wide: true },
  RATE_LIMITED: { text: '요청이 너무 잦습니다.', fix: '잠시 뒤에 다시 하세요.', wide: true },
  TOO_LARGE: { text: '보낸 파일이나 요청이 너무 큽니다.', fix: '더 작게 나눠 보내세요.', wide: true },
  UNAVAILABLE: { text: '서버가 현재 요청을 받을 수 없습니다.', fix: '잠시 뒤에 다시 하세요. 계속되면 운영자에게 알리세요.', wide: true },
  ERROR: { text: '요청을 처리하지 못했습니다.', fix: '다시 해 보고, 계속되면 운영자에게 알리세요.', wide: true },
}

export const STATE: Record<string, string> = {
  QUEUED: '대기 중', ASSIGNED: '배정됨', RUNNING: '실행 중', COMPLETED: '완료', FAILED: '실패', REJECTED: '거부됨', CANCELLED: '중단됨',
}
export const STAGE: Record<string, string> = {
  preflight: '사전 검사', submit: '제출', assign: '배정', admit: '장비 검사', progress: '진행', result: '결과',
  cancel: '중단', health: '배양체', policy: '정책', device: '장비', audit: '감사 기록', study: '연구',
}
export const ROLE: Record<string, string> = { researcher: '연구원', approver: '승인자', operator: '운영자', admin: '관리자' }
export const LAYER: Record<string, string> = { device: '장비', lab: '연구실', project: '프로젝트', template: '템플릿', health: '건강 점수',
  organization: '조직', billing: '사용량' }
export const ITEM: Record<string, string> = {
  max_amplitude_ua: '최대 진폭', max_width_us: '최대 펄스 폭', max_pulses_per_channel_per_s: '채널당 최대 자극 빈도',
  max_channels_per_stim: '동시 자극 채널 수', blocked_channels: '금지 채널', max_charge_per_run_nc: '실행당 전하',
  max_charge_per_culture_day_nc: '배양체 일일 전하', width_step_us: '펄스 폭 간격', channel_count: '채널 수',
}
export const VALIDATION_ITEM: Record<string, string> = {
  device_spec: '등록한 명세', placement: '필름 위치', limits: '한도 거부', round_trip: '왕복 시간',
  evoked: '유발 반응', activity: '자발 활동',
}
export const VERDICT: Record<string, string> = { unclear: '판단 보류', pass: '합격', fail: '불합격', incomplete: '확인 불가', not_run: '측정 안 함' }

export const TEMPLATE_TITLE: Record<string, string> = {
  baseline: '자발 활동 기록', stim_response: '자극-반응', reservoir_features: '리저버 특징 추출',
  activity_clamp: '활동 유지 (폐루프)', validation: '장비 검증',
}

export const PARAM: Record<string, string> = {
  channels: '자극 채널', amplitude_ua: '진폭', width_us: '펄스 폭', trials: '반복 횟수', iti_s: '자극 간격',
  window_ms: '반응 관찰 시간', record: '원본 기록 저장', baseline_s: '전후 자발 활동 기록', duration_s: '기록 시간', inputs: '입력 벡터', input_channels: '입력 채널',
  encoding: '입력 변환 방식', threshold: '임계값', max_pulses: '최대 펄스 수', stim_window_ms: '자극 시간', bins: '시간 구간 수', rest_ms: '입력 사이 휴식',
  sense_channels: '감지 채널', target_spikes: '목표 스파이크 수',
  channel: '검증 채널', declared: '등록한 장비 명세', round_trip_n: '왕복 측정 횟수', observe_ms: '1회 관찰 시간',
  decide_every_ms: '판단 간격', position_um: '필름 구멍–전극 허용 거리', confirmed_by: '확인자', seed: '난수 시드',
}

/** The server describes templates and parameters in English; these replace that text. */
export const TEMPLATE_ABOUT: Record<string, string> = {
  baseline: '자극 없이 자발 활동만 기록합니다.',
  stim_response: '같은 채널을 반복 자극하고 펄스별 유발 스파이크 수를 측정합니다.',
  reservoir_features: '입력 벡터를 자극 패턴으로 변환해 전달하고, 입력마다 채널 × 시간 구간의 특징 행렬을 기록합니다.',
  activity_clamp: '감지 채널의 활동이 목표보다 낮으면 자극하여 활동을 유지합니다.',
  validation: '장비가 등록한 명세와 일치하는지, 한도를 초과한 펄스를 거부하는지, 왕복 시간이 얼마인지 측정해 기록합니다. 실제 장비에서 실험하려면 이 기록이 필요합니다.',
}
export const PARAM_ABOUT: Record<string, string> = {
  channel: '한도 확인과 자극·가짜 자극 비교에 사용할 채널 1개', round_trip_n: '관찰 1회의 왕복 시간을 측정하는 횟수',
  decide_every_ms: '폐루프 1회에 허용되는 시간. 입력하면 왕복 시간을 이 값과 비교해 판정합니다',
  position_um: '필름 구멍과 전극 사이에 허용되는 거리', confirmed_by: '검증을 확인한 사람의 이름',
  record: '스파이크와 자극을 파일로 저장', baseline_s: '실행 전후 기록 시간', sense_channels: '스파이크를 측정할 채널',
  target_spikes: '관찰 시간마다 유지할 스파이크 수', max_pulses: '실행당 최대 펄스 수',
}
export const CHOICE: Record<string, string> = { spatial: '공간 (채널 위치)', rate: '빈도 (펄스 수)', temporal: '시간 (펄스 시점)' }
