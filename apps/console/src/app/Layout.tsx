import { NavLink, Outlet } from 'react-router'
import { api } from '../api/client'
import { useApi } from '../api/useApi'

const NAV = [
  ['/', '대시보드'], ['/compose', '실험 작성'], ['/jobs', '작업'], ['/policy', '안전 정책'], ['/audit', '감사 로그'],
] as const

export function Layout() {
  const { data: health, error } = useApi(api.health)
  return (
    <div className="shell">
      <nav className="side" aria-label="주 메뉴">
        <div className="brand"><div className="logo">M</div><div><b>Mosa Console</b><div className="muted small">설치형</div></div></div>
        {NAV.map(([to, label]) => <NavLink key={to} to={to} end={to === '/'}>{label}</NavLink>)}
        <div className="muted small foot">
          {error ? '서버 연결 안 됨' : health ? `server ${health.version} · ${health.backend}` : '연결 중…'}
        </div>
      </nav>
      <main><Outlet /></main>
    </div>
  )
}
