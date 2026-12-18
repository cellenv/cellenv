import { createContext, useContext } from 'react'
import { NavLink, Outlet } from 'react-router'
import { api } from '../api/client'
import type { Me } from '../api/types'
import { useApi } from '../api/useApi'
import { ChainStatus } from '../components/safety/ChainStatus'
import { ROLE } from '../i18n/ko'

export const MeCtx = createContext<Me | null>(null)
export const useMe = () => useContext(MeCtx)

const NAV: [string, string, string?][] = [
  ['/', '대시보드'], ['/catalog', '템플릿'], ['/compose', '실험 작성'], ['/jobs', '작업'],
  ['/policy', '안전 정책', '안전'], ['/audit', '감사 로그'], ['/lab', '배양체·장비', '운영'],
]

export function Layout() {
  const me = useApi(api.me, [])
  const chain = useApi(api.verifyAudit, [], 30000)
  const pol = useApi(() => api.policies('lab'), [], 60000)
  return (
    <MeCtx.Provider value={me.data}>
      <div className="shell">
        <nav className="side" aria-label="주 메뉴">
          <div className="brand"><div className="logo">M</div><div><b>Cellenv Console</b><div className="small muted">{me.data?.lab ?? '연구실'} · 설치형</div></div></div>
          {NAV.map(([to, label, group]) => (
            <span key={to} style={{ display: 'contents' }}>
              {group && <div className="group">{group}</div>}
              <NavLink to={to} end={to === '/'}>{label}</NavLink>
            </span>
          ))}
          <div className="foot">
            {pol.data?.active_lab && <span>정책 {pol.data.active_lab.version} · cellenv-envelope/1</span>}
            <ChainStatus c={chain.data} compact />
            {me.data && <span>{me.data.name} · {ROLE[me.data.role]}</span>}
          </div>
        </nav>
        <main>{me.error ? <div className="alert">서버에 연결할 수 없습니다: {me.error}</div> : <Outlet />}</main>
      </div>
    </MeCtx.Provider>
  )
}
