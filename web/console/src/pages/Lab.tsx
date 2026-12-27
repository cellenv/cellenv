import { useState } from 'react'
import { Link } from 'react-router'
import { api } from '../api/client'
import { useApi } from '../api/useApi'
import { ago, time } from '../app/format'
import { useMe } from '../app/Layout'
import { Series } from '../components/charts/Series'
import { Copy } from '../components/Copy'
import { DescriptionForm, DescriptionText } from '../components/experiment/CultureDescription'
import { SimulatedTag, StatusBadge } from '../components/experiment/StatusBadge'
import { BudgetMeter } from '../components/safety/BudgetMeter'
import type { Hold } from '../api/types'
import { ROLE, t, templateName, problem } from '../i18n'

/** Shown once, right after creation: the server keeps only a hash. */
function Secret({ label, value, onClose }: { label: string; value: string; onClose: () => void }) {
  return (
    <div className="note stack" style={{ gap: 6 }}>
      <b>{label}</b><span className="mono" style={{ wordBreak: 'break-all' }}>{value}</span>
      <span className="small">{t('지금 한 번만 보입니다. 서버에는 해시만 저장하므로 다시 볼 수 없습니다.', 'Shown only now. The server stores only a hash.')}</span>
      <div className="row"><Copy text={value} label={t('복사', 'Copy')} />
        <button className="btn sm ghost" onClick={onClose}>{t('닫기', 'Close')}</button></div>
    </div>
  )
}

/** Why a template is held on this culture and, for an operator, the way to release it: say what was checked. */
function HeldTemplate({ h, label, onRelease }: { h: Hold; label: string; onRelease?: (note: string) => void }) {
  const [note, setNote] = useState('')
  return (
    <div className="small stack" style={{ gap: 4 }}>
      <span><b>{templateName(h.template)}</b> {t('보류', 'on hold')}: <Link to={`/jobs/${h.job_id}`}>{t(`활동 ${Math.round(100 * (1 - h.post_hz / h.pre_hz))}% 감소`, `activity fell ${Math.round(100 * (1 - h.post_hz / h.pre_hz))}%`)}</Link></span>
      {onRelease && (
        <details><summary className="muted">{t('보류 해제', 'Release')}</summary>
          <form className="row" onSubmit={(e) => { e.preventDefault(); onRelease(note.trim()) }}>
            <input value={note} maxLength={500} onChange={(e) => setNote(e.target.value)} placeholder={t('확인한 내용', 'What you checked')}
              aria-label={`${label} ${templateName(h.template)} ${t('보류 해제 사유', 'reason for release')}`} />
            <button className="btn sm" disabled={!note.trim()}>{t('해제', 'Release')}</button>
          </form></details>)}
    </div>
  )
}

export function Lab() {
  const me = useMe()
  const cultures = useApi(() => api.cultures(undefined, true), [], 5000)
  const devices = useApi(api.devices, [], 5000)
  const users = useApi(() => (me?.can.includes('user.manage') ? api.users() : Promise.resolve([])), [me])
  const [secret, setSecret] = useState<{ label: string; value: string } | null>(null)
  const [newCul, setNewCul] = useState({ label: '', device: 'sim-01' })
  const [newDev, setNewDev] = useState({ name: '', kind: 'cl1' })
  const [newUser, setNewUser] = useState({ name: '', role: 'researcher' })
  const [err, setErr] = useState<string | null>(null)
  const can = (a: string) => me?.can.includes(a)
  const run = (p: Promise<unknown>) => p.then(() => { setErr(null); cultures.reload(); devices.reload(); users.reload() }, (e: Error) => setErr(problem(e)))

  return (
    <>
      <div className="head"><div><h1>{t('배양체·장비', 'Cultures and devices')}</h1><p className="muted">{t('배양체의 상태와 건강 점수, 장비 연결, 사용자를 관리합니다.', 'Culture status and health, device agent connections, and users.')}</p></div></div>
      {err && <div className="alert">{err}</div>}
      {secret && <Secret {...secret} onClose={() => setSecret(null)} />}
      <section className="card stack">
        <h2 style={{ margin: 0 }}>{t('배양체', 'Cultures')}</h2>
        <div className="scroll"><table>
          <thead><tr><th>{t('배양체', 'Culture')}</th><th>{t('장비', 'Device')}</th><th>{t('상태', 'Status')}</th><th>{t('건강 점수 (최근 14회)', 'Health score (last 14)')}</th><th>{t('오늘 준 전하', 'Charge today')}</th><th></th></tr></thead>
          <tbody>{cultures.data?.map((c) => (
            <tr key={c.id}>
              <td><b>{c.label}</b> <SimulatedTag on={c.simulated} />{c.notes && <div className="small muted">{c.simulated && c.notes === 'virtual culture on the simulator' ? t('시뮬레이터의 가상 배양체', c.notes) : c.notes}</div>}
                <div className="small"><DescriptionText d={c.description} /></div>
                {can('culture.manage') && (
                  <details className="small"><summary className="muted">{c.description ? t('설명 고치기', 'Edit description') : t('종과 세포주 입력', 'Add species and cell line')}</summary>
                    <DescriptionForm key={JSON.stringify(c.description)} d={c.description} label={c.label} onSave={(v) => run(api.describeCulture(c.id, v))} /></details>)}</td>
              <td className="nowrap">{devices.data?.find((d) => d.id === c.device_id)?.name}</td>
              <td><StatusBadge s={c.status} />{c.rest_until * 1000 > Date.now() && <div className="small muted">{t(`${time(c.rest_until)}까지`, `until ${time(c.rest_until)}`)}</div>}
                {c.holds?.map((h) => <HeldTemplate key={h.job_id} h={h} label={c.label} onRelease={can('culture.manage') ? (note) => run(api.releaseTemplate(c.id, h.template, note)) : undefined} />)}</td>
              <td style={{ width: 170, minWidth: 110 }}><b>{c.health === null ? '—' : c.health.toFixed(2)}</b>
                {c.history && c.history.length > 1 && <Series a={c.history.map((h) => h.health * 100)} height={50} bare label={t('건강 점수 추이', 'Health over time')} />}</td>
              <td style={{ width: 210, minWidth: 170 }}><BudgetMeter used={c.budget?.used_nc ?? 0} cap={c.budget?.cap_nc ?? null} /></td>
              <td>{can('culture.manage') && (
                <select value="" onChange={(e) => e.target.value && run(api.setCulture(c.id, e.target.value))} aria-label={`${c.label} ${t('상태 바꾸기', 'change status')}`}>
                  <option value="">{t('상태 바꾸기', 'Change status')}</option><option value="active">{t('활성', 'Active')}</option><option value="resting">{t('휴식 중', 'Resting')}</option>
                  <option value="degraded">{t('상태 나쁨', 'Degraded')}</option><option value="retired">{t('폐기', 'Retired')}</option></select>)}</td>
            </tr>))}</tbody>
        </table></div>
        <div className="small muted">{t('대기열 순서는 배양체 점수 = 건강 점수 × (1 − 오늘 쓴 전하 비율)이 높은 쪽부터입니다. 점수가 같으면 먼저 제출한 쪽부터입니다.', 'Queued runs are taken by culture score = health × (1 − the share of today’s charge used), highest first, and by arrival time within the same score.')}</div>
        <div className="small muted">{t('건강 점수 = 0.4 × 활성 채널 비율 + 0.3 × 발화율 안정성 + 0.3 × 반응성. 0.5보다 낮아지면 “상태 나쁨”으로 바뀌고 한도가 줄어듭니다.', 'Health = 0.4 × share of active channels + 0.3 × firing-rate stability + 0.3 × responsiveness. Below 0.5 the culture becomes degraded and the limits shrink.')}</div>
        {can('culture.manage') && (
          <div className="row">
            <input placeholder={t('새 배양체 (예: C-08)', 'New culture (e.g. C-08)')} value={newCul.label} onChange={(e) => setNewCul({ ...newCul, label: e.target.value })} />
            <select value={newCul.device} onChange={(e) => setNewCul({ ...newCul, device: e.target.value })}>{devices.data?.map((d) => <option key={d.id}>{d.name}</option>)}</select>
            <button className="btn" disabled={!newCul.label} onClick={() => run(api.addCulture(newCul.label, newCul.device)).then(() => setNewCul({ ...newCul, label: '' }))}>{t('등록', 'Register')}</button>
          </div>)}
      </section>
      <div className="cols">
        <section className="card stack">
          <h2 style={{ margin: 0 }}>{t('장비', 'Devices')}</h2>
          <div className="scroll"><table>
            <thead><tr><th>{t('장비', 'Device')}</th><th>{t('연결', 'Connection')}</th><th>{t('버전', 'Version')}</th><th>{t('대기열', 'Queue')}</th><th></th></tr></thead>
            <tbody>{devices.data?.map((d) => (
              <tr key={d.id}><td className="nowrap"><b>{d.name}</b><div className="small muted">{d.kind} · {d.driver === 'inproc' ? t('서버에 내장', 'built in') : t('에이전트', 'agent')}</div></td>
                <td><StatusBadge s={d.status} /><div className="small muted">{d.driver === 'agent' && d.last_seen ? ago(d.last_seen) : ''}</div></td>
                <td className="small">{d.agent_version ?? '—'}{d.templates && <div className="muted">{Object.entries(d.templates).map(([k, v]) => `${k}@${v}`).join(', ')}</div>}</td>
                <td className="small">{d.queue?.ahead ?? 0}</td>
                <td>{can('device.manage') && d.driver === 'agent' && <button className="btn sm ghost" onClick={() => run(api.setDevice(d.id, !d.enabled))}>{d.enabled ? t('사용 중지', 'Disable') : t('다시 사용', 'Enable')}</button>}</td></tr>))}</tbody>
          </table></div>
          {can('device.manage') && (
            <div className="row">
              <input placeholder={t('장비 이름 (예: CL1-A)', 'Device name (e.g. CL1-A)')} value={newDev.name} onChange={(e) => setNewDev({ ...newDev, name: e.target.value })} />
              <select value={newDev.kind} onChange={(e) => setNewDev({ ...newDev, kind: e.target.value })}><option value="cl1">CL1</option><option value="sim">{t('시뮬레이터', 'Simulator')}</option></select>
              <button className="btn" disabled={!newDev.name} onClick={() => api.addDevice(newDev.name, newDev.kind).then((d) => {
                setSecret({ label: `${d.name} ${t('에이전트 토큰', 'agent token')} (CELLENV_AGENT_TOKEN)`, value: d.token }); setNewDev({ ...newDev, name: '' }); devices.reload()
              }, (e: Error) => setErr(problem(e)))}>{t('등록', 'Register')}</button>
            </div>)}
          <div className="small muted">{t('장비가 연결된 컴퓨터에서 실행', 'Run on the computer the device is connected to')}: <span className="mono" style={{ overflowWrap: 'anywhere' }}>CELLENV_AGENT_TOKEN=… cellenv-agent-cl --gateway {location.origin}</span></div>
        </section>
        {can('user.manage') && (
          <section className="card stack">
            <h2 style={{ margin: 0 }}>{t('사용자', 'Users')}</h2>
            <table><thead><tr><th>{t('이름', 'Name')}</th><th>{t('역할', 'Role')}</th></tr></thead>
              <tbody>{users.data?.map((u) => <tr key={u.id}><td>{u.name}</td><td>{ROLE[u.role]}</td></tr>)}</tbody></table>
            <div className="row">
              <input placeholder={t('이름', 'Name')} value={newUser.name} onChange={(e) => setNewUser({ ...newUser, name: e.target.value })} />
              <select value={newUser.role} onChange={(e) => setNewUser({ ...newUser, role: e.target.value })}>{Object.entries(ROLE).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
              <button className="btn" disabled={!newUser.name} onClick={() => api.addUser(newUser.name, newUser.role).then((u) => {
                setSecret({ label: `${u.name} ${t('API 토큰', 'API token')}`, value: u.token }); setNewUser({ ...newUser, name: '' }); users.reload()
              }, (e: Error) => setErr(problem(e)))}>{t('추가', 'Add')}</button>
            </div>
            <div className="small muted">{t('승인자는 정책 변경을 승인하고, 운영자는 배양체와 장비를 관리합니다. 자신이 제안한 정책은 스스로 승인할 수 없습니다.', 'Approvers approve policy changes; operators manage cultures and devices. Nobody can approve their own policy proposal.')}</div>
          </section>)}
      </div>
    </>
  )
}
