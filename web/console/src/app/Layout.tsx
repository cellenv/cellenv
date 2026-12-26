import { createContext, useContext } from 'react'
import { NavLink, Outlet } from 'react-router'
import { api } from '../api/client'
import type { Me } from '../api/types'
import { useApi } from '../api/useApi'
import { ChainStatus } from '../components/safety/ChainStatus'
import { LANG, ROLE, setLang, t } from '../i18n'

export const MeCtx = createContext<Me | null>(null)
export const useMe = () => useContext(MeCtx)

const NAV: [string, string, string?][] = [
  ['/', t('대시보드', 'Dashboard')], ['/catalog', t('템플릿', 'Templates')], ['/compose', t('작업대', 'Workbench')], ['/jobs', t('실행 기록', 'Runs')], ['/studies', t('연구', 'Studies')],
  ['/policy', t('안전 정책', 'Safety policy'), t('안전', 'Safety')], ['/audit', t('감사 로그', 'Audit log')], ['/ontology', t('온톨로지', 'Ontology')], ['/lab', t('배양체·장비', 'Cultures and devices'), t('운영', 'Operations')],
]

export function Layout() {
  const me = useApi(api.me, [])
  const chain = useApi(api.verifyAudit, [], 30000)
  const pol = useApi(() => api.policies('lab'), [], 60000)
  return (
    <MeCtx.Provider value={me.data}>
      <div className="shell">
        <nav className="side" aria-label={t('주 메뉴', 'Main menu')}>
          <div className="brand"><div className="logo">C</div><div><b>Cellenv Console</b><div className="small muted">{me.data?.lab ?? t('연구실', 'Lab')} · {t('설치형', 'self-hosted')}</div></div></div>
          {NAV.map(([to, label, group]) => (
            <span key={to} style={{ display: 'contents' }}>
              {group && <div className="group">{group}</div>}
              <NavLink to={to} end={to === '/'}>{label}</NavLink>
            </span>
          ))}
          <div className="foot">
            {pol.data?.active_lab && <span>{t('연구실 정책', 'Lab policy')} {pol.data.active_lab.version}</span>}
            <ChainStatus c={chain.data} compact />
            {me.data && <span>{me.data.name} · {ROLE[me.data.role]}</span>}
            <button className="btn sm ghost" onClick={() => setLang(LANG === 'ko' ? 'en' : 'ko')}
                    aria-label={t('언어: 한국어. English로 바꾸기', 'Language: English. Switch to Korean')}>
              {LANG === 'ko' ? 'English' : '한국어'}</button>
          </div>
        </nav>
        <main>{me.error ? <div className="alert">{t('서버에 연결할 수 없습니다', 'Cannot reach the server')}: {me.error}</div> : <Outlet />}</main>
      </div>
    </MeCtx.Provider>
  )
}
