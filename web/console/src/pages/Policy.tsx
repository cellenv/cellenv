import { api } from '../api/client'
import { useApi } from '../api/useApi'

export function Policy() {
  const { data } = useApi(api.policy)
  return (
    <>
      <header className="head"><h1>안전 정책</h1></header>
      <section className="card">
        <p>출처: <b>{data?.source === 'template-only' ? '연구실 정책 없음 (템플릿 한도만 적용)' : data?.source}</b></p>
        {data?.policy && <pre>{JSON.stringify(data.policy, null, 2)}</pre>}
        <p className="muted small">서버 실행 시 MOSA_POLICY_FILE로 연구실 정책 파일을 지정합니다. 예시 수치는 검증된 안전 기준이 아닙니다.</p>
      </section>
    </>
  )
}
