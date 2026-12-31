import { Link, useNavigate, useSearchParams } from 'react-router'
import { api } from '../api/client'
import { useApi } from '../api/useApi'
import { ago, dur } from '../app/format'
import { SimulatedTag, StatusBadge } from '../components/experiment/StatusBadge'
import { Spines } from '../components/plan/Spines'
import { reason, STATE, t, templateName } from '../i18n'

export function Jobs() {
  const [q, setQ] = useSearchParams()
  const nav = useNavigate()
  const state = q.get('state') ?? '', template = q.get('template') ?? ''
  const { data, error } = useApi(() => api.jobs({ state, template, limit: 200 }), [state, template], 3000)
  return (
    <>
      <div className="head"><div><h1 className="in-bar">{t('실행 기록', 'Runs')}</h1><p className="muted">{t('제출한 실험 목록입니다. 선택하면 진행 상황과 결과를 확인할 수 있습니다.', 'Every experiment submitted so far. Open one for its progress and results.')}</p></div></div>
      {error && <div className="alert">{error}</div>}
      <section className="card stack">
        <div className="row">
          <select value={state} aria-label={t('상태 필터', 'Filter by state')} onChange={(e) => setQ({ ...Object.fromEntries(q), state: e.target.value })}>
            <option value="">{t('모든 상태', 'All states')}</option>{Object.entries(STATE).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
          {template && <button className="btn sm ghost" onClick={() => setQ({ state })}>{t('템플릿', 'Template')}: {templateName(template)} ✕</button>}
        </div>
        {!!data?.length && <Spines jobs={data.slice(0, 60)} quiet />}
        <div className="scroll"><table>
          <thead><tr><th>{t('실험', 'Experiment')}</th><th>{t('장비 · 배양체', 'Device · culture')}</th><th>{t('상태', 'State')}</th><th className="opt">{t('예상 소요 시간', 'Expected time')}</th><th>{t('제출', 'Submitted')}</th></tr></thead>
          <tbody>{data?.map((j) => (
            <tr key={j.id} className="click" onClick={() => nav(`/jobs/${j.id}`)}>
              <td><Link className="plain" to={`/jobs/${j.id}`} onClick={(e) => e.stopPropagation()}>{templateName(j.template)}</Link> <SimulatedTag on={j.simulated} /><div className="mono muted">{j.id}</div></td>
              <td className="nowrap">{j.device_name} · {j.culture_label}</td>
              <td><StatusBadge s={j.state} />{j.code && j.state !== 'COMPLETED' && <div className="small muted" title={j.code} style={{ marginTop: 3 }}>{reason(j.code)?.text}</div>}</td>
              <td className="small muted nowrap opt">{dur(j.estimate_s)}</td>
              <td className="small muted nowrap">{ago(j.created_at)}</td>
            </tr>))}
            {data?.length === 0 && <tr><td colSpan={5} className="muted">{state || template ? t('조건에 해당하는 실행이 없습니다.', 'No runs match.') : <>{t('실행한 실험이 없습니다.', 'No runs yet.')} <Link to="/compose">{t('첫 실험 만들기', 'Create the first experiment')}</Link></>}</td></tr>}
          </tbody>
        </table></div>
      </section>
    </>
  )
}
