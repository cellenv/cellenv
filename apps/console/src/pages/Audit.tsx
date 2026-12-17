import { useState } from 'react'
import { api } from '../api/client'
import type { AuditCheck } from '../api/types'
import { useApi } from '../api/useApi'

export function Audit() {
  const { data: jobs } = useApi(api.jobs)
  const [checks, setChecks] = useState<Record<string, AuditCheck>>({})
  const verify = async (id: string) => setChecks({ ...checks, [id]: await api.verifyAudit(id) })
  const ran = (jobs ?? []).filter(j => j.output_dir)
  return (
    <>
      <header className="head"><h1>감사 로그</h1></header>
      <section className="card">
        <table>
          <thead><tr><th>작업</th><th>템플릿</th><th>검증</th></tr></thead>
          <tbody>{ran.map(j => (
            <tr key={j.id}><td>{j.id}</td><td>{j.template}</td>
              <td>{checks[j.id] ? (checks[j.id].intact ? `정상 (${checks[j.id].entries})` : '변조 의심')
                : <button className="btn ghost" onClick={() => verify(j.id)}>체인 검증</button>}</td></tr>
          ))}</tbody>
        </table>
      </section>
    </>
  )
}
