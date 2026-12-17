import { useState } from 'react'
import { useNavigate } from 'react-router'
import { api } from '../api/client'
import { useApi } from '../api/useApi'

export function Compose() {
  const { data: templates } = useApi(api.templates)
  const [template, setTemplate] = useState('stim_response')
  const [params, setParams] = useState('{"channels": [27, 28], "trials": 20}')
  const [error, setError] = useState<string | null>(null)
  const { data: schema } = useApi(() => api.template(template), [template])
  const nav = useNavigate()

  async function submit() {
    setError(null)
    let parsed: Record<string, unknown>
    try { parsed = JSON.parse(params) } catch { setError('파라미터가 올바른 JSON이 아닙니다.'); return }
    const job = await api.submit({ template, params: parsed })
    if (job.state === 'REJECTED') setError(job.error)   // safety/schema check said no: show why, stay here
    else nav(`/jobs/${job.id}`)
  }

  return (
    <>
      <header className="head"><h1>실험 작성</h1></header>
      <section className="card form">
        <label>템플릿
          <select value={template} onChange={e => setTemplate(e.target.value)}>
            {templates?.map(t => <option key={t.id} value={t.id}>{t.id} v{t.version}</option>)}
          </select>
        </label>
        <label>파라미터 (JSON)
          <textarea rows={6} value={params} onChange={e => setParams(e.target.value)} />
        </label>
        {error && <div className="alert" role="alert">{error}</div>}
        <button className="btn" onClick={submit}>제출</button>
      </section>
      <section className="card"><h2>파라미터 스키마와 안전 범위</h2>
        <pre>{schema ? JSON.stringify({ params: schema.params, envelope: schema.envelope }, null, 2) : '…'}</pre>
      </section>
    </>
  )
}
