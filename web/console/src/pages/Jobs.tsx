import { Link, useNavigate, useSearchParams } from 'react-router'
import { api } from '../api/client'
import { useApi } from '../api/useApi'
import { ago, dur } from '../app/format'
import { SimulatedTag, StatusBadge } from '../components/experiment/StatusBadge'
import { reason, STATE, t, templateName } from '../i18n'

export function Jobs() {
  const [q, setQ] = useSearchParams()
  const nav = useNavigate()
  const state = q.get('state') ?? '', template = q.get('template') ?? ''
  const { data, error } = useApi(() => api.jobs({ state, template, limit: 200 }), [state, template], 3000)
  return (
    <>
      <div className="head"><div><h1>{t('실행 기록', 'Runs')}</h1><p className="muted">{t('지금까지 제출한 실험입니다. 누르면 진행 상황과 결과를 볼 수 있습니다.', 'Every experiment submitted so far. Open one for its progress and results.')}</p></div></div>
      {error && <div className="alert">{error}</div>}
      <section className="card stack">
        <div className="row">
          <select value={state} aria-label={t('상태로 거르기', 'Filter by state')} onChange={(e) => setQ({ ...Object.fromEntries(q), state: e.target.value })}>
            <option value="">{t('모든 상태', 'All states')}</option>{Object.entries(STATE).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
          {template && <button className="btn sm ghost" onClick={() => setQ({ state })}>{t('템플릿', 'Template')}: {templateName(template)} ✕</button>}
        </div>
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
            {data?.length === 0 && <tr><td colSpan={5} className="muted">{state || template ? t('조건에 맞는 실행이 없습니다.', 'No runs match.') : <>{t('아직 실행한 실험이 없습니다.', 'Nothing has been run yet.')} <Link to="/compose">{t('첫 실험 만들기', 'Write the first experiment')}</Link></>}</td></tr>}
          </tbody>
        </table></div>
      </section>
    </>
  )
}
