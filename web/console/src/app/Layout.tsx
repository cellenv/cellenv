import { createContext, useContext, useEffect } from 'react'
import { Link, NavLink, Outlet, useLocation } from 'react-router'
import { api } from '../api/client'
import type { Me, Overview } from '../api/types'
import { useApi } from '../api/useApi'
import { Corridor } from '../components/plan/Corridor'
import { HomeRoom } from '../components/plan/HomeRoom'
import { ROOM, SCREEN } from '../components/plan/names'
import { RoomIcon } from '../components/plan/RoomIcon'
import { ChainStatus } from '../components/safety/ChainStatus'
import { LANG, ROLE, setLang, t } from '../i18n'
import { position, ROOMS, roomOf, type RoomId } from './rooms'
import '../styles/plan.css'

export const MeCtx = createContext<Me | null>(null)
export const useMe = () => useContext(MeCtx)

/** One line about a room whose door is closed. */
function closed(id: RoomId, o: Overview | null): string {
  if (id === 'gate' && o) { const n = Object.values(o.rejected_today).reduce((a, b) => a + b, 0); return t(`오늘 거부 ${n}건`, `${n} rejected today`) }
  if (id === 'inc' && o) return t(`실행 중 ${o.counts.RUNNING ?? 0}건, 대기 ${o.queue.length}건`, `${o.counts.RUNNING ?? 0} running, ${o.queue.length} waiting`)
  return ROOMS.find((r) => r.id === id)!.paths.map((p) => SCREEN[p]).join(', ')
}

/** The lab as a floor plan. At `/` every room stands open with what matters in it; a screen opens the room it
 *  belongs to, the others fold back to walls, and the corridor along the top stays the way from one to another. */
export function Layout() {
  const { pathname } = useLocation()
  const at = roomOf(pathname), home = pathname === '/'
  const me = useApi(api.me, [])
  const pol = useApi(() => api.policies('lab'), [], 60000)
  const { data: o, error } = useApi(api.overview, [], home ? 3000 : 10000)
  useEffect(() => { window.scrollTo(0, 0) }, [pathname])
  const p = o ? position(o, Date.now() / 1000) : { stage: 'idle' as const, at: null, job: null }
  return (
    <MeCtx.Provider value={me.data}>
      <a className="skip" href="#room">{t('본문으로 건너뛰기', 'Skip to the content')}</a>
      <header className="sign">
        <Link to="/" className="brand"><b>Cellenv Console</b> <span>{me.data?.lab ?? t('연구실', 'Lab')} · {t('설치형', 'self-hosted')}</span></Link>
        {pol.data?.active_lab && <span>{t('연구실 정책', 'Lab policy')} {pol.data.active_lab.version}</span>}
        <Link to="/audit" className="chain"><ChainStatus c={o?.chain ?? null} compact /></Link>
        {me.data && <span>{me.data.name} · {ROLE[me.data.role]}</span>}
        <button className="btn ghost sm" onClick={() => setLang(LANG === 'ko' ? 'en' : 'ko')}
                aria-label={t('언어: 한국어. English로 전환', 'Language: English. Switch to Korean')}>
          {LANG === 'ko' ? 'English' : '한국어'}</button>
      </header>
      <main className={`plan ${home ? 'home' : `in-${at ?? 'none'}`}${p.stage === 'refused' ? ' refused' : ''}`}>
        <Corridor o={o} p={p} at={home ? null : at ?? 'rec'} />
        {me.error || home && error ? <div className="alert fault">{t('서버에 연결할 수 없습니다', 'Cannot reach the server')}: {me.error ?? error}</div>
          : ROOMS.map(({ id, n, paths }) => {
          const name = <><span className="n">{n}</span> {ROOM[id]}</>
          if (!home && id !== at) return (
            // The corridor has the same way in, in words: this one is for a pointer.
            <Link key={id} to={paths[0]} className={`room wall ${id}`} aria-hidden="true" tabIndex={-1}><RoomIcon id={id} /><span><b>{name}</b><small>{closed(id, o)}</small></span></Link>)
          const tabs = paths.length > 1 || home
          return (
            <section key={id} id={home ? undefined : 'room'} className={`room ${id}${home ? '' : ' entered'}`} aria-label={ROOM[id]}>
              <div className="room-head">
                <RoomIcon id={id} /><div className="name">{home ? <h2>{name}</h2> : <b>{name}</b>}
                  {tabs && <div className="ways">{paths.map((to) => <NavLink key={to} to={to}>{SCREEN[to]}</NavLink>)}</div>}</div>
                {!home && <Link className="btn ghost back" to="/">{t('전체 보기', 'Floor plan')}</Link>}
              </div>
              <div className="room-body">{!home ? <Outlet /> : o ? <HomeRoom id={id} o={o} p={p} /> : <span className="muted">{t('불러오는 중…', 'Loading…')}</span>}</div>
            </section>)
        })}
      </main>
    </MeCtx.Provider>
  )
}
