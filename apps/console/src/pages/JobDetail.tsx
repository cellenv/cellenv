import { useParams } from 'react-router'
import { api } from '../api/client'
import { useApi } from '../api/useApi'
import { StateBadge } from '../components/StateBadge'

export function JobDetail() {
  const { id = '' } = useParams()
  const { data: job } = useApi(() => api.job(id), [id], 1000)
  const done = job?.state === 'COMPLETED' || job?.state === 'FAILED'
  const { data: manifest } = useApi(() => (done ? api.manifest(id) : Promise.resolve(null)), [id, done])
  const { data: audit } = useApi(() => (done ? api.verifyAudit(id) : Promise.resolve(null)), [id, done])
  if (!job) return <p className="muted">불러오는 중…</p>
  return (
    <>
      <header className="head"><h1>작업 {job.id}</h1><StateBadge state={job.state} /></header>
      {job.error && <div className="alert">{job.error}</div>}
      <section className="card"><h2>요약</h2><pre>{JSON.stringify(job.summary ?? job.params, null, 2)}</pre></section>
      {audit && <section className="card"><h2>감사 기록</h2>
        <p>{audit.intact ? '무결성 확인됨' : `변조 의심: seq ${audit.first_bad_seq}`} · 항목 {audit.entries}개</p></section>}
      {manifest && <section className="card"><h2>결과 manifest</h2><pre>{JSON.stringify(manifest, null, 2)}</pre></section>}
    </>
  )
}
