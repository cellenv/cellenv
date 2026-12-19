import { useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import { api, download } from '../api/client'
import type { ChainStatus as CS } from '../api/types'
import { useApi } from '../api/useApi'
import { short, time } from '../app/format'
import { StatusBadge } from '../components/experiment/StatusBadge'
import { ChainStatus } from '../components/safety/ChainStatus'
import { STAGE, t } from '../i18n'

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
      <div className="head"><div><h1>{t('감사 로그', 'Audit log')}</h1><p className="muted">{t('제출, 판정, 배정, 장비 승인, 결과, 정책 변경이 한 줄씩 이어진 해시 체인으로 남습니다.', 'Submissions, checks, assignments, device checks, results and policy changes, one line each, in a hash chain.')}</p></div>
        <button className="btn ghost" onClick={() => download('/api/v1/audit/export.csv', 'cellenv-audit.csv')}>{t('CSV 내보내기', 'Export CSV')}</button></div>
      <section className="card row between">
        <ChainStatus c={c} />
        <button className="btn ghost" onClick={() => api.verifyAudit().then(setChain)}>{t('다시 검증', 'Verify again')}</button>
      </section>
      <section className="card stack">
        <div className="row">
          <input placeholder={t('메시지, 작업, 배양체 검색', 'Search messages, jobs, cultures')} value={f.q} onChange={set('q')} style={{ flex: 1, minWidth: 200 }} />
          <select value={f.decision} onChange={set('decision')}><option value="">{t('모든 판정', 'All decisions')}</option><option value="pass">{t('통과', 'Pass')}</option><option value="deny">{t('거부', 'Deny')}</option><option value="record">{t('기록', 'Record')}</option></select>
          <select value={f.stage} onChange={set('stage')}><option value="">{t('모든 단계', 'All stages')}</option>{Object.entries(STAGE).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
          <input placeholder={t('코드 (예: AMPLITUDE)', 'Code (e.g. AMPLITUDE)')} value={f.code} onChange={set('code')} style={{ width: 170 }} />
          <select value={f.period} onChange={set('period')}><option value="">{t('전체 기간', 'All time')}</option><option value="today">{t('24시간', '24 hours')}</option><option value="7d">{t('7일', '7 days')}</option><option value="30d">{t('30일', '30 days')}</option></select>
          {f.job && <button className="btn sm ghost" onClick={() => setF({ ...f, job: '' })}>{t('작업', 'Job')} {f.job.slice(-6)} ✕</button>}
        </div>
        <table>
          <thead><tr><th>#</th><th>{t('시각', 'Time')}</th><th>{t('단계', 'Stage')}</th><th>{t('판정', 'Decision')}</th><th>{t('코드', 'Code')}</th><th>{t('내용', 'Message')}</th><th>{t('작업', 'Job')}</th><th>hash</th></tr></thead>
          <tbody>{list.data?.items.map((a) => (
            <tr key={a.seq}><td className="small muted">{a.seq}</td><td className="small">{time(a.ts)}</td><td className="small">{STAGE[a.stage] ?? a.stage}</td>
              <td><StatusBadge s={a.decision} /></td><td className="mono">{a.code ?? ''}</td><td className="small">{a.message}</td>
              <td className="small">{a.job_id && <Link to={`/jobs/${a.job_id}`}>{a.job_id.slice(-6)}</Link>}</td>
              <td className="mono muted">{short(a.hash)}</td></tr>))}</tbody>
        </table>
        <div className="row between small">
          <span className="muted">{t(`${total}건 중`, `of ${total}:`)} {total ? page * PAGE + 1 : 0}–{Math.min(total, (page + 1) * PAGE)}</span>
          <div className="row"><button className="btn sm ghost" disabled={page === 0} onClick={() => setPage(page - 1)}>{t('이전', 'Previous')}</button>
            <button className="btn sm ghost" disabled={(page + 1) * PAGE >= total} onClick={() => setPage(page + 1)}>{t('다음', 'Next')}</button></div>
        </div>
      </section>
    </>
  )
}
