import { Link } from 'react-router'
import { api } from '../api/client'
import { useApi } from '../api/useApi'
import { dur } from '../app/format'
import { PARAM, TEMPLATE_ABOUT, TEMPLATE_TITLE, t as tr } from '../i18n'

export function Catalog() {
  const { data } = useApi(api.templates, [])
  return (
    <>
      <div className="head"><div><h1 className="in-bar">{tr('템플릿', 'Templates')}</h1><p className="muted">{tr('검토를 마친 실험 절차입니다. 값만 변경해 사용하며, 사용한 버전은 결과에 기록됩니다.', 'Reviewed experiment procedures. Change only the values; the version is recorded with every result.')}</p></div></div>
      <div className="cols">
        {data?.map((t) => (
          <section key={t.id} className="card stack">
            <div className="row between"><h2 style={{ margin: 0 }}>{TEMPLATE_TITLE[t.id] ?? (t.title || t.id)}</h2><span className="mono muted">{t.id}@{t.version}</span></div>
            <div>{TEMPLATE_ABOUT[t.id] ?? t.description}</div>
            <div className="small muted">
              {t.estimated_duration_s !== null && `${tr('기본값으로', 'By default')} ${dur(t.estimated_duration_s)} · `}{!t.stimulates ? tr('자극 없음 (기록만)', 'No stimulation (recording only)') : t.channels ? tr(`자극 채널 ${t.channels.min ?? 1}–${t.channels.max ?? ''}개`, `${t.channels.min ?? 1}–${t.channels.max ?? 'any'} stimulation channels`) : tr('자극 있음', 'Stimulates')}
            </div>
            <div className="small">{tr('설정 항목', 'Settings')}: {Object.keys(t.params.properties).map((k) => PARAM[k] ?? k).join(', ')}</div>
            <div className="row" style={{ marginTop: 'auto' }}>
              <Link className="btn" to={`/compose?template=${t.id}`}>{tr('실험 만들기', 'Use this template')}</Link>
              <Link className="btn ghost" to={`/jobs?template=${t.id}`}>{tr('지난 실행', 'Past runs')}</Link>
            </div>
          </section>))}
      </div>
    </>
  )
}
