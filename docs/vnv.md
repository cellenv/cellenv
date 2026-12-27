# 검증과 확인 (V&V)

요구사항은 SDK, 안전 범위(Cellenv Envelope), 연구실 서버, 연구 프로토콜 네 영역이다. 아래 표의 각 줄이 요구사항 하나와 그것을 확인하는 테스트다.

- **검증(Verification)**: 설계대로 만들었는가. 자동 테스트로 확인하고 `make verify` 한 번으로 모두 돈다.
- **확인(Validation)**: 연구자가 실제로 쓸 수 있는가. 콘솔에서 시나리오를 끝까지 돌려 본다. 화면 오류는 `make ui-smoke`가 잡는다.

## 실행 방법

| 명령 | 무엇을 | 언제 |
| --- | --- | --- |
| `make verify` | 단위·API·에이전트 테스트 54개, 콘솔 타입 검사, 허용 공간 계산 테스트, 라이선스 경계, proto/v1 최신 여부, 종단 간 실행 1회 | 커밋 전, CI |
| `make lab-check` | 로컬 스택이 실제로 끝까지 도는지, 결과 패키지가 스스로와 맞는지 | 게이트웨이·에이전트·프로토콜을 건드릴 때 |
| `make properties` | 생성된 정책 전체에 대해 불변식이 성립하는지 (Hypothesis) | 엔벌로프 로직을 고칠 때마다 |
| `make contracts` | 고정한 계약(proto/v1, 사유 코드, 공개 Python API)이 그대로인지 | 공개 인터페이스를 건드린 뒤 |
| `make ui-smoke` | 떠 있는 서버의 콘솔 14개 화면을 Chrome으로 열어 렌더 오류, 실패한 API 호출, 콘솔 오류, 같은 요청 반복, 폭 1280·1024·390px에서 페이지나 카드 밖으로 나가는 내용을 검사 | 화면을 고친 뒤 |

`make ui-smoke`는 고치기 전 코드로 되돌리면 실패하는 것까지 확인했다(템플릿 화면 렌더 오류 2건, 작업 상세 요청 57회 반복).

## 추적표

상태: ✅ 자동 테스트로 검증, 🔎 수동 확인, 🟡 일부 구현, ⬜ 아직 없음

### SDK 설계

| 요구사항 | 구현 | 검증 | 상태 |
| --- | --- | --- | --- |
| 코어에 벤더 코드 없음 (`import cl`은 어댑터에만) | `scripts/license_check.py` | `test_core_has_no_vendor_imports`, `make license` | ✅ |
| Device/Backend 인터페이스, 엔트리포인트로 백엔드 발견 | `cellenv.backends` | `test_backend_discovered_by_entry_point`, `agents/_template` | ✅ |
| 템플릿 4종 (baseline, stim_response, reservoir_features, 폐루프 activity_clamp) | `cellenv.templates` | `test_stim_response_end_to_end`, `test_reservoir_features_matrix_and_plan`, `test_catalog_info`, `test_activity_clamp.py` | ✅ |
| 워크플로가 존재하는 액션 버전만 사용 | `.github/workflows` | `scripts/check_actions.py` (CI) | ✅ |
| 문서 사이트가 깨진 링크 없이 빌드됨 | `mkdocs.yml` | `mkdocs build --strict` (CI) | ✅ |
| 예제 노트북이 계속 실행됨 | `examples/notebooks` | `make notebooks` (CI) | ✅ |
| 외부 패키지로 템플릿·백엔드 추가 (`cellenv init`) | `cellenv.scaffold` | `test_scaffold.py` (생성한 패키지가 임포트·실행되고, 정책 위반은 제출 단계에서 거절) | ✅ |
| 스키마 오류는 큐에 넣지 않고 SPEC_INVALID | `Template.validate` | `test_schema_error_is_rejected_before_queue`, `test_validate_reports_spec_errors` | ✅ |
| 같은 시드는 같은 결과 | sim 백엔드 | `test_same_seed_same_result` | ✅ |
| 기기가 전극 배치·지원 호출·왕복/회복 시간을 말하고, 선언한 내용과 대조 (`cellenv backend check`) | `cellenv.calibration`, `DeviceSpec` | `test_calibration.py` (전극 어긋남·없는 채널·미구현 호출·선언보다 느린 회복을 각각 잡고, 측정이 안 된 값을 어댑터 주장으로 대신하지 않음. 탐침 자극도 전부 가드를 거치며, 거절된 자극은 기기에 닿지 않음) | ✅ |
| 시뮬레이터가 격자 말고 다른 전극 배치도 쓰고, 배치가 자극을 듣는 전극을 정함 | `cellenv.layout`, sim 백엔드 | `test_layout.py` (육각 6개·직선 2개·격자 8개 이웃, 간격 단위 반경, 실험실 기기 스펙 파일에서 읽기) | ✅ |
| 기록을 기기처럼 되돌려, 같은 분석을 같은 기록 위에서 다시 실행 | `cellenv.backends.replay` | `test_replay.py` (같은 기록·같은 결과, 기록 밖 구간은 빈 창, 자극은 거절, 기록이 어느 기기에서 왔는지 보고) | ✅ |
| 검증이 대기열·가드·하루 전하 예산을 지나는 실행 종류로 돌고, 측정값과 기준을 `validation.json`에 남김 | `cellenv.templates.validation`, `Jobs.validation_for` | `test_validation.py` (왕복은 자극 없이 측정, 한도 세 가지는 모두 거절되고 기기에 0건 전달, 선언과 다른 기기는 배양체를 자극하기 전에 불합격, 반응 없음은 누구의 잘못으로도 단정하지 않음), `test_api.py` (검증 기록 없는 실제 장비는 `VALIDATION_REQUIRED`, 장비가 바뀌면 기록이 더 이상 서지 않음, 불합격 기록보다 오래된 합격은 읽지 않음, 선언은 연구실이 서버에 등록한 것만 쓰임) | ✅ |
| 결과 폴더 `cellenv-result/1` (manifest, 파일별 sha256) | `LocalRunner` | `test_job_runs_to_completion_with_results_and_audit_trail` | ✅ |
| 결과를 RO-Crate로 내보내고, 매니페스트와 다르면 거절 (`cellenv export`) | `cellenv.crate` | `test_crate.py`, `make crate-check` (공식 검증 도구) | ✅ |
| 같은 템플릿이 벤더 어댑터에서도 실행 | 어댑터 패키지 (저장소 밖) | 어댑터 저장소에서 검증 | ⏸ 어댑터를 분리하면서 이 저장소의 추적 대상에서 뺐다 |
| 취소는 다음 반복 경계에서 멈추고 기록 유지 | `RunControl` | `test_cancel_stops_at_next_boundary_and_keeps_records`, `test_cancel_running_job_keeps_partial_records` | ✅ |
| `cellenv.Client`, `cellenv login/check/submit/jobs/download` | `cellenv/client.py`, `cli.py` | `test_submit_sends_token_and_idempotency_key`, `test_errors_carry_status_and_message` | ✅ |
| `cellenv template new/test/publish` | | | ⬜ |

### Cellenv Envelope

| 요구사항 | 구현 | 검증 | 상태 |
| --- | --- | --- | --- |
| 정책 명세 `cellenv-envelope/1`, 모르는 필드·버전 거부, digest | `Policy` | `test_unknown_field_or_spec_rejected`, `test_intersect_takes_strictest_and_is_reproducible` | ✅ |
| 층마다 가장 엄격한 값, 어느 층이 정했는지 표시 | `stack`, `evaluate` | `test_stack_names_the_layer_that_sets_each_limit`, `test_project_layer_and_stack` | ✅ |
| 사유 코드 CHANNELS, AMPLITUDE, WIDTH, RATE, RUN_BUDGET, CULTURE_BUDGET, HEALTH | `Guard` | `test_stateless_codes`, `test_guard_rate_and_run_budget`, `test_evaluate_*` | ✅ |
| 배양체 하루 예산은 작업을 넘어 합산되고 재시작 후에도 유지 | `CultureStore` | `test_culture_budget_spans_jobs_and_survives_restart`, `test_culture_budget_across_jobs_and_audit_in_result` | ✅ |
| 건강 점수 단계별 축소와 중단 | `health_tiers` | `test_health_scaling_and_stop`, `test_health_scaling_is_named_as_source` | ✅ |
| 제출 시(preflight)와 자극 시(admit) 두 번 검사, preflight는 부작용 없음 | 서버 + 에이전트 Guard | `test_preflight_has_no_side_effects`, `test_agent_own_check_is_final` | ✅ |
| 감사 해시 체인 + HMAC, 결과 매니페스트의 `audit_head` | `cellenv_envelope.audit` | `test_audit_chain_detects_tampering`, `test_signed_audit` | ✅ |
| 장비 에이전트가 hello로 장비 상한을 보고하면 정책 층이 됨 | `cellenv_protocol` | `test_agent_runs_a_job_and_uploads_a_verified_result` | ✅ |
| JSON 스키마를 `proto/v1/envelope.schema.json`으로 공개 | `scripts/gen_proto.py` | `make proto-check` | ✅ |

| 템플릿이 `ctx.device`로 자극해도 정책 검사를 거침 | `GuardedDevice` | `test_stimulating_through_ctx_device_is_guarded`, `test_ctx_device_keeps_the_interface_and_nothing_else` | ✅ |
| 같은 예산 파일을 쓰는 여러 프로세스가 합쳐서 하루 상한을 지킴 | `CultureStore.spend` | `test_culture_budget_holds_across_processes`, `test_budget_spent_between_check_and_record_is_denied` | ✅ (Linux에서 확인) |
| 장비가 자극 중 실패하면 따로 기록하고 전하량은 유지 | `Guard.stim_failed` | `test_device_failure_is_recorded_and_its_charge_stays_counted` | ✅ |
| 감사 로그 끝이 잘리면 `audit_head`와 대조해 발견 | `verify_chain(head=)` | `test_entries_missing_from_the_end_are_caught_with_the_head`, `test_show_reports_an_audit_log_cut_short` | ✅ |
| 서명 키를 바꿔도 이전 기록이 검증됨, 없는 키는 이름으로 알림 | `verify_chain`, `LabAudit.begin` | `test_a_replaced_key_still_checks_what_it_signed`, `test_a_replaced_key_keeps_the_whole_chain_verifiable`, `test_a_chain_signed_by_0_2_0_verifies_and_goes_on` | ✅ |
| 서명을 떼거나 교체된 키로 끝에 덧붙이면 발견 | `verify_chain`, `LabAudit.verify` | `test_a_signature_cannot_be_taken_off_quietly`, `test_a_replaced_key_cannot_write_the_end_of_the_chain`, `test_a_signed_lab_does_not_go_on_unsigned` | ✅ |
| 연구실 감사 기록의 끝이 잘리거나 이전 상태로 바뀌면 외부 파일과 대조해 발견 | `Witness` | `test_entries_cut_from_the_end_are_caught_by_the_witness`, `test_a_data_folder_put_back_to_an_earlier_copy_is_caught`, `test_a_witness_that_cannot_be_written_does_not_stop_the_lab_and_catches_up` | ✅ (외부 파일을 고칠 수 없는 곳에 두는 것은 운영자 몫) |
| 실행 기록과 매니페스트를 함께 고쳐도 서버의 기록과 대조해 발견 | `verify_run` | `test_a_run_rewritten_together_with_its_manifest_is_caught` | ✅ |
| 서명을 확인할 수 없는 에이전트에는 작업을 주지 않음 | `AgentHub` | `test_an_agent_whose_signatures_cannot_be_checked_gets_no_work` | ✅ |
| 건강이 나쁠수록 상한이 높아지는 정책은 경고 | `Policy.warnings` | `test_tiers_that_fall_as_health_rises_are_accepted_with_a_warning` | ✅ |

### 실행 기록 (어떻게 끝나든 남는 기록)

| 요구사항 | 구현 | 검증 | 상태 |
| --- | --- | --- | --- |
| 자극이 장비에 가기 전에 감사 기록이 파일에 있음, 기록할 수 없으면 자극하지 않음 | `AuditLog(path=)` | `test_an_entry_is_on_disk_before_append_returns`, `test_a_log_that_cannot_be_written_stops_stimulation` | ✅ |
| 강제 종료된 실행을 남은 기록으로 마무리 | `recover_run` | `test_a_killed_run_is_recovered_with_every_pulse_it_let_through`, `test_a_last_line_cut_short_is_dropped`, `test_a_run_that_is_still_going_is_not_recovered` | ✅ (전원 차단은 시험하지 않음) |
| 장비 열기·닫기·녹화 종료 실패, Ctrl-C도 결과 패키지를 남김 | `LocalRunner.run_one` | `test_run_record.py` | ✅ |
| 허용, 전달 확인, 실패, 미확인을 구분 | `Guard.stim_delivered` | `test_admitted_and_delivered_are_counted_apart` | ✅ (장비 소프트웨어의 보고 기준) |
| 에이전트와 서버가 재시작 후 끊긴 실행을 보고 | `Agent.recover`, `Jobs.recover` | `test_agent_recovery.py`, `test_a_run_cut_off_by_a_restart_keeps_what_it_had_recorded` | ✅ |
| 같은 `run_id`는 두 번 실행하지 않음 | `Agent._handle` | `test_an_assignment_that_comes_again_is_answered_and_not_run`, `test_a_second_assignment_cannot_slip_in_before_the_first_starts` | ✅ |
| 숫자가 아닌 시각, 채널 중복, 정수가 아닌 채널, 장비에 없는 채널, 0~1 밖의 건강 점수 거부 | `Guard`, `LocalRunner` | `test_a_clock_that_is_not_a_number_is_denied`, `test_a_channel_twice_in_one_pulse_is_denied`, `test_a_channel_the_open_device_does_not_have_is_denied` 외 | ✅ |
| CLI에서도 배양체 하루 예산이 실행을 넘어 합산 | `cellenv run --culture` | `test_cli_daily_cap_holds_from_one_run_to_the_next` | ✅ |
| 분리된 템플릿은 장비, 안전 검사, 감사 기록에 닿지 못함 | `run_isolated` | `test_no_way_around_the_guard_reaches_the_device`, `test_secrets_of_the_runner_are_not_in_the_templates_environment` | 🟡 운영체제 사용자는 같음 |
| 분리해도 결과, 이벤트, 감사 기록이 같음 | `run_isolated` | `test_a_built_in_template_gives_the_same_result_events_and_audit_log` | ✅ (시뮬레이터, 기본 템플릿 4종) |
| 분리된 템플릿은 자기 폴더에서 돌고, 메모리·열린 파일·파일 크기 상한을 스스로 올릴 수 없음. 상한을 넘으면 그 실행만 실패 | `isolation.Limits`, `_template_host.apply_limits` | `test_a_runaway_allocation_ends_its_own_run_and_nothing_else`, `test_a_template_cannot_put_its_limits_back_up`, `test_a_memory_limit_too_is_set_as_hard_as_the_system_allows`, `test_what_a_template_writes_without_saying_where_does_not_land_in_the_results`, `test_the_folder_a_template_ran_in_is_gone_afterwards` | 🟡 열린 파일·파일 크기·코어 덤프는 POSIX 전부. 메모리는 Linux에서 확인, macOS는 주소 공간 상한을 거부해 힙 상한으로 대신하고 Windows에는 상한이 없음 |
| 걸지 못한 상한은 실행을 막지 않고 로그로 알림 | `unsupported_limits`, `_Process.receive` | `test_a_limit_this_system_will_not_set_is_said_plainly` | ✅ |
| 비정상 종료한 템플릿이 stderr에 남긴 내용이 기록에 함께 남음 | `_Process.stderr_tail` | `test_a_crash_says_what_the_template_printed` | ✅ |
| 멈추거나 비정상 종료한 템플릿을 끝내고 기록을 남김 | `run_isolated` | `test_a_lease_ends_a_template_that_never_comes_back`, `test_a_template_that_fails_leaves_a_record` | ✅ |
| 정지 요청은 다음 자극 전에 반영. 긴 관찰은 `max_stop_s`(기본 2초)마다 끊어서 확인 | `RunContext.observe`, `LocalRunner._baseline_after` | `test_cancel_stops_at_next_boundary_and_keeps_records`, `test_a_long_recording_is_taken_in_slices_so_a_stop_is_seen_within_the_bound`, `test_what_a_sliced_recording_returns_is_the_window_one_call_would_give`, `test_a_stop_while_the_run_is_being_measured_afterwards_keeps_what_was_measured` | ✅ |

### 배양체 설명과 용어

| 요구사항 | 구현 | 검증 | 상태 |
| --- | --- | --- | --- |
| 배양체 설명이 있어도 없어도 결과와 감사 기록이 같음 (안전 판단에 쓰지 않음) | `LocalRunner(culture_info=)` | `test_a_description_is_recorded_and_changes_nothing_else` | ✅ |
| 읽을 수 없는 설명은 기록에서 빼고 실행은 계속함 | `Agent._culture_info` | `test_a_culture_description_is_recorded_or_left_out_and_never_stops_a_run` | ✅ |
| 배양체 연대기는 실행을 UTC 날짜에 놓고, 그날 실제로 적용된 한도를 보여 줌. 실행이 없던 날의 한도는 비워 둠 | `Jobs.timeline` | `test_timeline_puts_a_run_on_its_day_with_the_cap_it_ran_under` | ✅ |
| 공유하는 숫자마다 감사 기록에서 다시 세어 근거 기록과 함께 보여 줌 | `services/share.py` | `test_every_shared_number_is_counted_again_from_the_records` | ✅ |
| 파일, 감사 체인, manifest, 적힌 숫자 중 하나라도 기록과 다르면 내보내지 않음 | `Jobs.export_crate` | `test_a_result_that_does_not_match_its_records_is_not_exported` | ✅ |
| 적지 않은 라이선스와 저자를 지어내지 않고, 시뮬레이터 결과는 파일 이름에도 표시 | `GET /jobs/{id}/crate` | `test_crate_download_says_who_and_under_what_licence` | ✅ |
| 결과가 없는 실행의 계획 전하를 준 전하로 표시하지 않음 | `Jobs.timeline` | `test_timeline_does_not_report_a_plan_as_charge` | ✅ |
| 펄스 그림의 한도는 그 실행의 정책과 건강 점수에서 나옴. 정책이 기록과 다르면 한도를 비워 둠 | `share.pulse_log` | `test_a_denied_pulse_says_which_limit_and_a_wrong_policy_gives_no_limits` | ✅ |
| 거부된 펄스는 막 밖, 거부한 한도 앞에 그려지고, 한 번이라도 있었던 결과는 점으로 남음 | `app/cell.ts` | `tests/ui/terms.test.mjs` | ✅ |
| 콘솔이 그리는 허용 공간이 가장 엄격한 한도를 따르고, 가장 가까운 허용 지점이 실제로 허용됨 | `web/console/src/app/space.ts` | `tests/ui/space.test.mjs` | ✅ |
| 실행마다 배정 당시의 설명을 유지 | `Jobs.provenance`, `assign` | `test_a_culture_description_reaches_the_result_and_each_run_keeps_its_own` | ✅ |
| 종류가 다른 식별자, 서로 맞지 않는 이름과 식별자 거부 | `parse_term` | `test_what_cannot_be_right_is_refused` | ✅ |
| 용어표의 모든 식별자가 명시한 온톨로지 배포판에 있고, 상위 세포 종류가 거기서도 상위이며, 세포주의 종이 Cellosaurus와 같음 | `terms.json` | `make terms-check` | ✅ |
| 적은 종이 아는 세포주의 종과 다르면 거부. 이미 저장된 설명은 거부하지 않아 실행이 멈추지 않음 | `describe_culture` | `test_a_cell_line_typed_with_the_wrong_species_is_refused`, `test_a_line_with_the_wrong_species_is_refused_and_one_already_on_record_still_runs` | ✅ |
| 결과 항목은 모두 용어 하나에 속하고, 관계는 있는 용어끼리만 이어짐 | `terms.json` | `test_every_relation_and_kind_leads_to_a_concept_and_every_field_belongs_to_one` | ✅ |
| 요청 = 허용 + 거부, 허용 = 전달 + 실패 + 미확인이 실제 실행에서 성립 | `terms.json` `one_of` | `test_the_kinds_of_pulse_add_up_in_a_real_run` | ✅ |
| `cellenv:` 식별자가 가리키는 문서가 용어표와 같음 | `docs/terms.md` | `test_the_page_an_identifier_leads_to_is_up_to_date_and_has_it` | ✅ |
| 온톨로지 화면은 기록에 없는 값을 0으로 그리지 않고, 비율대로 그림 | `web/console/src/app/terms.ts` | `tests/ui/terms.test.mjs` | ✅ |
| 측정값 항목에는 모두 뜻과 단위가 있음 | `terms.json` | `test_every_mapped_field_exists_and_every_measured_one_is_mapped` | ✅ |

### 연구실 서버 (Part A 중 한 연구실 범위)

| 요구사항 | 구현 | 검증 | 상태 |
| --- | --- | --- | --- |
| `jobs:validate`, Idempotency-Key 필수 제출 202, 상태, SSE, 취소, 결과 | `api/routes/jobs.py` | `test_submit_needs_idempotency_key_and_is_idempotent`, `test_events_stream_history_then_end` | ✅ |
| 오류 응답 한 가지 형식 `{"detail": {"code", "message"}}` | `api/errors.py` | `test_errors_share_one_shape` | ✅ |
| 오류 코드 SPEC_INVALID, SAFETY_ENVELOPE, NO_ELIGIBLE_CULTURE, HW_REJECTED, CULTURE_DEGRADED, CULTURE_BUDGET | `services/jobs.py` | `test_rejected_submission_is_recorded_with_reason`, `test_agent_own_check_is_final`, `test_roles_are_enforced` | ✅ |
| 장비 에이전트 프로토콜 (hello, heartbeat, assign, ack/reject, progress, artifact_ready, complete, cancel) | `cellenv_protocol`, `services/agents.py` | `test_round_trip_and_direction`, `test_agent_runs_a_job_and_uploads_a_verified_result` | ✅ |
| 하트비트가 끊긴 장비에는 새 배정 없음 | `schedule_once`, `watchdog` | `test_offline_device_gets_no_work` | ✅ |
| 30분 무응답이면 FAILED (AGENT_LOST), 자동 재실행 없음 | `watchdog` | `test_silent_agent_fails_the_run_as_agent_lost_without_retry` | ✅ |
| 실행 중 끊겨도 에이전트가 결과를 보관했다가 다시 보냄 | 에이전트 outbox | `test_a_result_outlives_the_connection_and_is_offered_again_after_reconnecting`, `test_a_result_the_gateway_has_not_acknowledged_is_kept_for_the_next_try` | ✅ |
| 리스 시간이 지나면 에이전트가 스스로 자극을 멈춤 | `lease_until` | `test_a_lease_that_has_already_ended_stops_the_run_without_the_gateway_saying_so`, `test_a_lease_that_ends_during_a_run_stops_it_before_the_next_pulse` | ✅ |
| 에이전트가 가진 템플릿 버전과 맞을 때만 배정 | `schedule_once` | `test_a_job_waits_until_its_agent_has_that_template_version` | ✅ |
| 리스 = 추정 × 1.2 + 휴지(실기기 5분) | `lease_factor`, `rest_s_hardware` | 브라우저에서 휴지 시간이 대기열 추정에 반영되는 것 확인 | 🔎 |
| 건강 점수 0.4/0.3/0.3, 0.5 미만이면 degraded로 배정 제외 | `inventory.py` | `test_roles_are_enforced`(degraded면 CULTURE_DEGRADED) | ✅ |
| 정책 변경은 두 사람 (제안자 ≠ 승인자) | `policies.py` | `test_policy_change_needs_a_second_person` | ✅ |
| 재시작해도 작업 유지, 실행 중이던 것은 중단으로 표시 | `recover` | `test_restart_keeps_jobs_and_marks_interrupted_runs` | ✅ |
| 로컬 밖으로 열 때는 토큰 필수 | `main.py` | `test_exposed_host_needs_a_token`, `test_token_required_when_configured` | ✅ |
| 스케줄러 공정 분배, 배양체 점수 = 건강 × (1 − 오늘 사용률), 같은 점수면 도착 순서 | `culture_scores`, `_fair_order` | `test_a_rested_culture_goes_before_one_that_has_been_worked_hard_today`, `test_the_same_score_keeps_arrival_order_and_the_queue_says_where_a_run_stands`, `test_a_culture_without_a_health_score_or_a_cap_is_not_put_last` | ✅ |
| 실행 후 기준선이 30% 넘게 떨어지면 그 배양체에서 같은 템플릿 자동 보류, 운영자가 사유를 남겨야 해제 | `activity_drop`, `Inventory.hold`, `template_holds` | `test_a_template_that_leaves_a_culture_less_active_is_held_until_an_operator_releases_it`, `test_a_run_already_queued_waits_for_the_release`, `test_a_hold_survives_a_restart`, `test_a_drop_is_told_from_counting_noise` | ✅ 시뮬레이터. 30%가 실제 배양체에 맞는지는 확인하지 못함 |
| 게이트웨이 키가 있으면 배정·취소·업로드 메시지에 서버가 HMAC 서명하고, 에이전트는 서명이 없거나 맞지 않으면 실행하지 않음 | `sign_message`, `verify_message`, `AgentHub.frame` | `test_a_signature_covers_everything_in_the_message`, `test_an_unsigned_assignment_is_refused_and_nothing_is_run`, `test_an_unsigned_cancel_does_not_stop_a_run`, `test_an_agent_given_the_gateway_key_runs_what_the_gateway_signed`, `test_an_agent_holding_another_gateway_key_turns_every_assignment_down`, `test_an_agent_that_wants_signed_assignments_is_refused_by_a_gateway_that_cannot_sign` | ✅ 키를 정했을 때. 정하지 않으면 예전처럼 장비 토큰과 TLS에 의존 |

### Part B 연구 트랙

| 요구사항 | 구현 | 검증 | 상태 |
| --- | --- | --- | --- |
| 모든 실행에 배양체 ID, DIV, 직전 자극량, 템플릿·서버·에이전트 버전 (프로토콜 5번) | 배정 시 `jobs.provenance` 기록, 작업 화면에 표시 | `test_provenance_recorded_on_every_run` | ✅ (DIV는 배양체에 `plated_at`이 있을 때) |
| 시뮬레이터 대조군 (판독기가 자극 산물만 배우는지) | 모든 결과에 `simulated` 표시, 같은 템플릿을 sim에서 실행 | `test_agent_runs_a_job_and_uploads_a_verified_result` | ✅ |
| 사전등록: 질문·가설·프로토콜·군별 계획 횟수를 실행 전에 등록하고 지문으로 고정 | `Studies.register`, 스키마 6 | `test_a_study_is_registered_with_its_protocol_fixed_in_a_digest`, `test_the_registration_is_in_the_audit_log_before_any_run` | ✅ |
| 윤리 승인(IRB) 기록: 기관·승인 번호·승인일·만료일을 등록 지문에 고정, 만료 시 새 실행 배정 거부, 레이크 표에 동반 | `StudyApproval`, `approval_state`, `Studies.allocate`, 스키마 7 | `test_a_study_records_the_approval_it_runs_under_and_fixes_it_in_the_digest`, `test_an_approval_that_has_run_out_cannot_be_registered`, `test_an_approval_that_runs_out_stops_new_runs_and_leaves_the_finished_ones_alone`, `test_a_lab_can_require_an_approval_on_every_study`, `test_the_exported_tables_say_which_approval_the_runs_were_carried_out_under` | ✅ |
| 대조군 배치: 군은 서버가 정하고, 계획에서 벗어난 실행은 거부하고 기록 | `Studies.allocate`, `Studies.plan`, `Jobs._under_study` | `test_the_server_gives_a_run_its_arm_and_balances_over_the_arms`, `test_a_run_that_would_depart_from_the_plan_is_refused_and_recorded` | ✅ |
| 혼합 효과 분석: 배양체를 임의효과로 둔 선형모형(REML), 군별 추정·대조군과의 차이·구간, between-within 자유도, 얇은 설계는 숫자 대신 사유 | `cellenv.mixed`, `cellenv analyze`, `GET /studies/{id}/analysis` | `test_mixed.py` (명시적 행렬 적합과 대조, t분포 값, 임계 설계 5종), `test_the_arms_are_compared_with_the_culture_as_a_random_effect` | ✅ |
| 연구 데이터 레이크 (Parquet 내보내기): 여러 실행을 실행·시행·채널 표로, 매니페스트와 어긋난 실행은 제외 | `cellenv.lake`, `cellenv lake`, `GET /studies/{id}/lake` | `test_two_runs_become_rows_of_runs_trials_and_channels`, `test_a_run_whose_files_no_longer_match_its_manifest_is_left_out`, `test_the_finished_runs_of_a_study_come_out_as_one_zip_of_tables` | ✅ |
| 실험 오케스트레이터, 디지털 트윈 | | | ⬜ |
| 연구용 `@0.x` 템플릿과 윤리 심의 번호 등록 | | | ⬜ |

## 확인 (Validation) 시나리오

2026-12-18에 로컬 서버(:8700)와 CL1 모양 시뮬레이터 에이전트로 돌렸다.

| 시나리오 | 결과 |
| --- | --- |
| 진폭 2.8 µA로 작성 → 안전 패널이 거부 사유와 "2.5 µA로 맞추기"를 보여줌 → 고쳐서 CL1-A에 제출 → 완료 | 통과 |
| 차단 채널 7을 고름 → 제출 전 거부, 사유와 출처 층 표시 | 통과 |
| reservoir_features를 CL1-A에서 실행 → 결과 행렬, 실행 기록(배양체, 직전 자극량) 표시 | 통과 |
| `cellenv login` → `cellenv check`(거부 시 종료 코드 2와 수정안) → `cellenv submit --wait` | 통과 |
| 콘솔 11개 화면 `make ui-smoke` | 11/11 |
| 모든 GET API를 실제로 호출 | 20개, 서버 오류 0 |

## 이번 점검에서 고친 것

| 문제 | 원인 | 조치 |
| --- | --- | --- |
| 템플릿 목록과 reservoir_features 작성 화면이 렌더 오류로 깨짐 | 이 템플릿의 채널 파라미터 이름이 `input_channels`라 카탈로그의 `channels`가 비어 있었음 | 카탈로그가 두 이름을 다 읽고 어느 파라미터인지 알려줌, 화면은 비어 있어도 안전하게 |
| 작업 상세를 열면 같은 요청을 수십 번 보냄 | 과거 이벤트를 다시 받을 때 이벤트마다 작업을 새로 읽음 | 0.5초에 한 번으로 묶음 |
| 텍스트 로그에 상태 코드와 소요 시간이 빠짐 | 텍스트 형식이 추가 필드를 버림 | JSON과 같은 필드를 key=value로 |
| `make package` 뒤 개발 서버가 옛 화면을 내보낼 수 있음 | 패키지용 복사본이 남음 | 패키징 후 복사본 삭제 |
| 오류 응답 모양이 엔드포인트마다 다름 | 문자열과 객체가 섞임 | 한 형식으로 통일, 코드 항상 포함 |
| 장비 쪽 거부와 배양체 악화의 코드가 프로토콜 명세와 다름 | | HW_REJECTED, CULTURE_DEGRADED로 맞춤 |
