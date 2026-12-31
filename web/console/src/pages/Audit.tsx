import { useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import { api, download } from '../api/client'
import type { ChainStatus as CS } from '../api/types'
import { useApi } from '../api/useApi'
import { num, short, time } from '../app/format'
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
  const range = `${total ? page * PAGE + 1 : 0}–${Math.min(total, (page + 1) * PAGE)}`
  return (
    <>
      <div className="head"><div><h1 className="in-bar">{t('감사 로그', 'Audit log')}</h1><p className="muted">{t('제출부터 결과까지의 모든 검사와 정책 변경을 순서대로 기록합니다. 각 기록은 해시로 연결되어 변조 여부를 확인할 수 있습니다. 내용은 영어 원문으로 표시됩니다.', 'Every check and policy change, from submission to result, in order. Entries are chained by hash, so a change in the middle shows.')}</p></div>
        <button className="btn ghost" onClick={() => download('/api/v1/audit/export.csv', 'cellenv-audit.csv')}>{t('CSV 내보내기', 'Export CSV')}</button></div>
      <section className="card row between">
        <ChainStatus c={c} />
        <button className="btn ghost" onClick={() => api.verifyAudit().then(setChain)}>{t('다시 확인', 'Check again')}</button>
      </section>
      <section className="card stack">
        <div className="row">
          <input placeholder={t('내용, 실행, 배양체 검색', 'Search messages, runs, cultures')} value={f.q} onChange={set('q')} style={{ flex: 1, minWidth: 200 }} />
          <select aria-label={t('판정', 'Decision')} value={f.decision} onChange={set('decision')}><option value="">{t('모든 판정', 'All decisions')}</option><option value="pass">{t('통과', 'Pass')}</option><option value="deny">{t('거부', 'Deny')}</option><option value="record">{t('기록', 'Record')}</option></select>
          <select aria-label={t('단계', 'Stage')} value={f.stage} onChange={set('stage')}><option value="">{t('모든 단계', 'All stages')}</option>{Object.entries(STAGE).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
          <input placeholder={t('코드 (예: AMPLITUDE)', 'Code (e.g. AMPLITUDE)')} value={f.code} onChange={set('code')} style={{ width: 170 }} />
          <select aria-label={t('기간', 'Period')} value={f.period} onChange={set('period')}><option value="">{t('전체 기간', 'All time')}</option><option value="today">{t('최근 24시간', 'Last 24 hours')}</option><option value="7d">{t('최근 7일', 'Last 7 days')}</option><option value="30d">{t('최근 30일', 'Last 30 days')}</option></select>
          {f.job && <button className="btn sm ghost" onClick={() => { setPage(0); setF({ ...f, job: '' }) }}>{t('실행', 'Run')} {f.job.slice(-6)} ✕</button>}
        </div>
        <div className="scroll"><table>
          <thead><tr><th>#</th><th>{t('시각', 'Time')}</th><th>{t('단계', 'Stage')}</th><th>{t('판정', 'Decision')}</th><th>{t('코드', 'Code')}</th><th>{t('내용', 'Message')}</th><th>{t('실행', 'Run')}</th><th>{t('해시', 'Hash')}</th></tr></thead>
          <tbody>{list.data?.items.map((a) => (
            <tr key={a.seq}><td className="small muted">{a.seq}</td><td className="small nowrap">{time(a.ts)}</td><td className="small nowrap">{STAGE[a.stage] ?? a.stage}</td>
              <td><StatusBadge s={a.decision} /></td><td className="mono">{a.code ?? ''}</td><td className="small" style={{ minWidth: 220 }}>{a.message}</td>
              <td className="small">{a.job_id && <Link to={`/jobs/${a.job_id}`}>{a.job_id.slice(-6)}</Link>}</td>
              <td className="mono muted">{short(a.hash)}</td></tr>))}
            {total === 0 && list.data && <tr><td colSpan={8} className="muted">{t('조건에 해당하는 기록이 없습니다.', 'No entries match.')}</td></tr>}</tbody>
        </table></div>
        <div className="row between small">
          <span className="muted">{t(`전체 ${num(total)}건 중 ${range}`, `${range} of ${num(total)}`)}</span>
          <div className="row"><button className="btn sm ghost" disabled={page === 0} onClick={() => setPage(page - 1)}>{t('이전', 'Previous')}</button>
            <button className="btn sm ghost" disabled={(page + 1) * PAGE >= total} onClick={() => setPage(page + 1)}>{t('다음', 'Next')}</button></div>
        </div>
      </section>
    </>
  )
}
