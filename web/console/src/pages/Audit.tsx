import { useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import { api, download } from '../api/client'
import type { ChainStatus as CS } from '../api/types'
import { useApi } from '../api/useApi'
import { short, time } from '../app/format'
import { StatusBadge } from '../components/experiment/StatusBadge'
import { ChainStatus } from '../components/safety/ChainStatus'
import { STAGE } from '../i18n/ko'

const PAGE = 50

export function Audit() {
  const [sp] = useSearchParams()
  const [f, setF] = useState({ q: '', decision: '', code: '', stage: '', period: '', job: sp.get('job') ?? '' })
  const [page, setPage] = useState(0)
  const list = useApi(() => api.audit({ ...f, limit: PAGE, offset: page * PAGE }), [f, page], 5000)
  const [chain, setChain] = useState<CS | null>(null)
  const first = useApi(api.verifyAudit, [])
  const c = chain ?? first.data
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => { setPage(0); setF({ ...f, [k]: e.target.value }) }
  const total = list.data?.total ?? 0
  return (
    <>
      <div className="head"><div><h1>감사 로그</h1><p className="muted">제출, 판정, 배정, 장비 승인, 결과, 정책 변경이 한 줄씩 이어진 해시 체인으로 남습니다.</p></div>
        <button className="btn ghost" onClick={() => download('/api/v1/audit/export.csv', 'cellenv-audit.csv')}>CSV 내보내기</button></div>
      <section className="card row between">
        <ChainStatus c={c} />
        <button className="btn ghost" onClick={() => api.verifyAudit().then(setChain)}>다시 검증</button>
      </section>
      <section className="card stack">
        <div className="row">
          <input placeholder="메시지, 작업, 배양체 검색" value={f.q} onChange={set('q')} style={{ flex: 1, minWidth: 200 }} />
          <select value={f.decision} onChange={set('decision')}><option value="">모든 판정</option><option value="pass">통과</option><option value="deny">거부</option><option value="record">기록</option></select>
          <select value={f.stage} onChange={set('stage')}><option value="">모든 단계</option>{Object.entries(STAGE).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
          <input placeholder="코드 (예: AMPLITUDE)" value={f.code} onChange={set('code')} style={{ width: 170 }} />
          <select value={f.period} onChange={set('period')}><option value="">전체 기간</option><option value="today">24시간</option><option value="7d">7일</option><option value="30d">30일</option></select>
          {f.job && <button className="btn sm ghost" onClick={() => setF({ ...f, job: '' })}>작업 {f.job.slice(-6)} ✕</button>}
        </div>
        <table>
          <thead><tr><th>#</th><th>시각</th><th>단계</th><th>판정</th><th>코드</th><th>내용</th><th>작업</th><th>hash</th></tr></thead>
          <tbody>{list.data?.items.map((a) => (
            <tr key={a.seq}><td className="small muted">{a.seq}</td><td className="small">{time(a.ts)}</td><td className="small">{STAGE[a.stage] ?? a.stage}</td>
              <td><StatusBadge s={a.decision} /></td><td className="mono">{a.code ?? ''}</td><td className="small">{a.message}</td>
              <td className="small">{a.job_id && <Link to={`/jobs/${a.job_id}`}>{a.job_id.slice(-6)}</Link>}</td>
              <td className="mono muted">{short(a.hash)}</td></tr>))}</tbody>
        </table>
        <div className="row between small">
          <span className="muted">{total}건 중 {total ? page * PAGE + 1 : 0}–{Math.min(total, (page + 1) * PAGE)}</span>
          <div className="row"><button className="btn sm ghost" disabled={page === 0} onClick={() => setPage(page - 1)}>이전</button>
            <button className="btn sm ghost" disabled={(page + 1) * PAGE >= total} onClick={() => setPage(page + 1)}>다음</button></div>
        </div>
      </section>
    </>
  )
}
