# Changelog

형식: [Keep a Changelog](https://keepachangelog.com/ko/1.1.0/). 패키지별 SemVer.

## [Unreleased]

### Added
- `cellenv-server` 0.1.0: 설치형 로컬 서버 (FastAPI). 작업 제출·조회, 결과 manifest, 감사 체인 검증, 정책, 장비 API (`/api/v1`).
- 작업 기록 SQLite 저장과 재시작 복구, 배양체 일일 예산 파일 저장.
- JSON 로그와 요청 ID, `/health`·`/ready`, API 토큰 인증, 감사 기록 HMAC 서명 설정.
- 콘솔 (Vite + React + TS): 대시보드, 실험 작성, 작업, 작업 상세, 안전 정책, 감사 로그.
- 배포 묶음: 콘솔을 포함한 `cellenv-server` wheel, Dockerfile, compose.yaml.
- `cellenv`: `LocalRunner.run_one(job)` 공개 API.

- 공개 준비: LICENSE·NOTICE·제3자 고지, SECURITY·CONTRIBUTING·CODE_OF_CONDUCT·TRADEMARKS·CITATION, PyPI 메타데이터, 릴리스 워크플로, `make license-report`.

### Changed
- 저장소를 `packages/` (라이브러리) + `services/server`, `web/console` (애플리케이션) 구조로 정리.
- 연구실 정책 예시를 `examples/policies/lab-policy.example.json`으로 이동.

## 프로토타입 v3 (2026-12-17)
- `cellenv-envelope`, `cellenv`, `cellenv-cl` 첫 프로토타입.
