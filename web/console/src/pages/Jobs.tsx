import { useNavigate, useSearchParams } from 'react-router'
import { api } from '../api/client'
import { useApi } from '../api/useApi'
import { ago, dur } from '../app/format'
import { SimulatedTag, StatusBadge } from '../components/experiment/StatusBadge'
import { STATE, t } from '../i18n'

export function Jobs() {
  const [q, setQ] = useSearchParams()
  const nav = useNavigate()
  const state = q.get('state') ?? '', template = q.get('template') ?? ''
  const { data } = useApi(() => api.jobs({ state, template, limit: 200 }), [state, template], 3000)
  return (
    <>
      <div className="head"><div><h1>{t('작업', 'Jobs')}</h1><p className="muted">{t('제출한 실험 전체. 행을 누르면 진행 상황과 결과로 갑니다.', 'Every submitted experiment. Click a row for progress and results.')}</p></div></div>
      <section className="card stack">
        <div className="row">
          <select value={state} onChange={(e) => setQ({ ...Object.fromEntries(q), state: e.target.value })}>
            <option value="">{t('모든 상태', 'All states')}</option>{Object.entries(STATE).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
          {template && <button className="btn sm ghost" onClick={() => setQ({ state })}>{t('템플릿', 'Template')} {template} ✕</button>}
        </div>
        <table>
          <thead><tr><th>{t('작업', 'Jobs')}</th><th>{t('장비 · 배양체', 'Device · culture')}</th><th>{t('상태', 'State')}</th><th>{t('사유', 'Reason')}</th><th>{t('예상', 'Estimate')}</th><th>{t('제출', 'Submitted')}</th></tr></thead>
          <tbody>{data?.map((j) => (
            <tr key={j.id} className="click" onClick={() => nav(`/jobs/${j.id}`)}>
              <td><b>{j.template}</b> <span className="mono muted">{j.id}</span> <SimulatedTag on={j.simulated} /></td>
              <td>{j.device_name} · {j.culture_label}</td>
              <td><StatusBadge s={j.state} /></td>
              <td className="small">{j.code ?? ''}</td>
              <td className="small muted">{dur(j.estimate_s)}</td>
              <td className="small muted">{ago(j.created_at)}</td>
            </tr>))}</tbody>
        </table>
      </section>
    </>
  )
}
