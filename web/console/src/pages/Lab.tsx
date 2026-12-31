import { Fragment, useState } from 'react'
import { Link } from 'react-router'
import { api } from '../api/client'
import { useApi } from '../api/useApi'
import { ago, num, time } from '../app/format'
import { useMe } from '../app/Layout'
import { Series } from '../components/charts/Series'
import { Copy } from '../components/Copy'
import { DescriptionForm, DescriptionText } from '../components/experiment/CultureDescription'
import { SimulatedTag, StatusBadge } from '../components/experiment/StatusBadge'
import { BudgetMeter } from '../components/safety/BudgetMeter'
import { DeviceShelf } from '../components/plan/DeviceShelf'
import type { Device, Hold } from '../api/types'
import { ROLE, VERDICT, t, templateName, problem } from '../i18n'

/** Shown once, right after creation: the server keeps only a hash. */
function Secret({ label, value, onClose }: { label: string; value: string; onClose: () => void }) {
  return (
    <div className="note stack" style={{ gap: 6 }}>
      <b>{label}</b><span className="mono" style={{ wordBreak: 'break-all' }}>{value}</span>
      <span className="small">{t('이 화면에서 한 번만 표시됩니다. 서버에는 해시만 저장되어 다시 확인할 수 없습니다.', 'Shown only once. The server stores only a hash.')}</span>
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
            <input value={note} maxLength={500} onChange={(e) => setNote(e.target.value)} placeholder={t('확인 내용', 'What you checked')}
              aria-label={`${label} ${templateName(h.template)} ${t('보류 해제 사유', 'reason for release')}`} />
            <button className="btn sm" disabled={!note.trim()}>{t('해제', 'Release')}</button>
          </form></details>)}
    </div>
  )
}

const KNOWN_CALLS = ['stim', 'observe', 'record', 'close']

/** Whether a validation on this device is measured against anything, as the server decides it too. */
function needsDeclaration(d: Device): boolean {
  return d.kind !== 'sim' && ((d.info ?? {}) as Record<string, unknown>).backend !== 'replay'
}

/** The validation record that still stands for this device, or why a run would be refused.
 *
 * Whether a real device may be run on at all is this one line, so it sits on the device's own row rather
 * than in the run list, where an operator would have to know to look for it. */
function ValidationLine({ d }: { d: Device }) {
  const v = d.validation
  if (!v) {
    // A device that is gated on a validation says so; one that is not has simply never been validated.
    if (!needsDeclaration(d)) return null
    return <div className="small" style={{ color: 'var(--bad)' }}>{t('검증 기록 없음 — 실제 실험은 거부됩니다.', 'No validation that stands -- runs are refused.')}</div>
  }
  return (
    <div className="small">
      <span className={`badge ${v.verdict === 'pass' ? 'b-ok' : 'b-bad'}`}>{VERDICT[v.verdict] ?? v.verdict}</span>{' '}
      <Link to={`/jobs/${v.job_id}`}>{t('검증', 'Validation')}</Link>
      {v.measured_at ? <span className="muted"> · {ago(v.measured_at)}</span> : null}
      {v.round_trip_p99_ms !== null && v.round_trip_p99_ms !== undefined
        ? <span className="muted"> · {t('왕복', 'round trip')} {num(v.round_trip_p99_ms)} ms</span> : null}
    </div>
  )
}

/** What the lab has said this device is, on the device's own row, and the way to open the form. */
function DeclarationLine({ d, canManage, open, onOpen }: { d: Device; canManage: boolean; open: boolean; onOpen: () => void }) {
  const said = (d.info ?? {}) as Record<string, unknown>
  const has = !!d.declared && Object.keys(d.declared).length > 0
  if (!needsDeclaration(d)) {
    // A declaration is not required here, but a lab that wrote one anyway is shown it: a validation on
    // this device was measured against it.
    return <div className="small muted">{has ? <>{t('명세', 'Spec')}: {d.declared?.layout} · {d.declared?.channel_count}{t('채널', ' channels')}</>
      : said.backend === 'replay' ? t('재생 장비는 명세가 필요 없습니다', 'A replay needs no declared spec')
        : t('시뮬레이터는 명세가 필요 없습니다', 'A simulator needs no declared spec')}</div>
  }
  return (
    <div className="small stack" style={{ gap: 2, marginTop: 4 }}>
      {has ? <span>{t('명세', 'Spec')}: {d.declared?.layout} · {d.declared?.channel_count}{t('채널', ' channels')} · {(d.declared?.calls ?? []).join(', ')}</span>
        : <span style={{ color: 'var(--bad)' }}>{canManage ? t('명세가 없어 검증을 실행할 수 없습니다.', 'No declared spec, so a validation cannot run.')
          : t('명세 없음. 운영자에게 등록을 요청하세요.', 'No declared spec. Ask an operator to register one.')}</span>}
      {canManage && <button className="btn sm ghost" style={{ alignSelf: 'start' }} aria-expanded={open} onClick={onOpen}>
        {open ? t('닫기', 'Close') : has ? t('명세 다시 등록', 'Redeclare') : t('명세 등록', 'Declare')}</button>}
    </div>
  )
}

/** The three fields a validation is measured against, on a row of their own under the device.
 *
 * The device's own answers are shown beside the fields and never into them. A declaration filled in from
 * what the device reports compares the device with itself, and item 1 of every validation then passes
 * without anybody having checked anything -- which is the whole reason the lab writes this down. The
 * fields sit in a row of their own because inside the device's row they pushed the table past its card,
 * and an operator could no longer see which device they were declaring. */
function DeclarationForm({ d, onSave, onDone }: { d: Device; onSave: (v: Record<string, unknown> | null) => Promise<unknown>; onDone: () => void }) {
  const said = (d.info ?? {}) as Record<string, unknown>
  const saidLayout = typeof said.layout === 'string' ? said.layout : null
  const saidCount = typeof said.device_channel_count === 'number' ? said.device_channel_count
    : typeof said.channel_count === 'number' ? said.channel_count : null
  const has = !!d.declared && Object.keys(d.declared).length > 0
  const [form, setForm] = useState({ layout: '', channel_count: '', calls: '' })
  const [warn, setWarn] = useState<string | null>(null)
  const edit = (f: Partial<typeof form>) => { setForm({ ...form, ...f }); setWarn(null) }
  const calls = form.calls.split(',').map((c) => c.trim()).filter(Boolean)
  const count = Number(form.channel_count)
  const ready = form.layout.trim().length > 0 && Number.isInteger(count) && count >= 1 && calls.length > 0
  const value = { layout: form.layout.trim(), channel_count: count, calls }

  const differences = () => {
    const out: string[] = []
    if (saidLayout && saidLayout !== value.layout) out.push(t(`배열: 장비는 ${saidLayout}이라고 합니다`, `array: the device says ${saidLayout}`))
    if (saidCount !== null && saidCount !== value.channel_count) out.push(t(`채널 수: 장비는 ${saidCount}개라고 합니다`, `channel count: the device says ${saidCount}`))
    // A validation reads the calls an adapter implements, and an adapter implements these. A name outside
    // them can only fail item 1 -- which is not the device disagreeing, so it is not said to be.
    const odd = calls.filter((c) => !KNOWN_CALLS.includes(c))
    if (odd.length > 0) out.push(t(`호출: 어댑터에 없는 이름입니다 (${odd.join(', ')})`, `calls: not operations an adapter has (${odd.join(', ')})`))
    return out
  }
  const save = () => {
    const diff = differences()
    if (diff.length > 0 && warn === null) { setWarn(diff.join(' · ')); return }
    // The fields are emptied once the server has it: a declaration thrown away on a failed save is one an
    // operator has to type again. The page says what went wrong; this only stops an unhandled rejection.
    onSave(value).then(() => { setWarn(null); setForm({ layout: '', channel_count: '', calls: '' }); onDone() }, () => {})
  }

  return (
    <div className="stack small" style={{ gap: 6 }}>
      <div className="row" style={{ gap: 6, flexWrap: 'wrap' }}>
        <input style={{ maxWidth: 190 }} value={form.layout} onChange={(e) => edit({ layout: e.target.value })}
          placeholder={t('배열 (예: mea-60)', 'Array (e.g. mea-60)')} aria-label={`${d.name} ${t('배열', 'array')}`} />
        <input style={{ maxWidth: 130 }} value={form.channel_count} inputMode="numeric" onChange={(e) => edit({ channel_count: e.target.value })}
          placeholder={t('채널 수', 'Channel count')} aria-label={`${d.name} ${t('채널 수', 'channel count')}`} />
        <input style={{ maxWidth: 220 }} value={form.calls} onChange={(e) => edit({ calls: e.target.value })}
          placeholder={t('호출 (예: stim, observe)', 'Calls (e.g. stim, observe)')} aria-label={`${d.name} ${t('호출', 'calls')}`} />
        <button className="btn sm" disabled={!ready} onClick={save}>{warn ? t('그대로 등록', 'Declare anyway') : t('등록', 'Declare')}</button>
        {has && <button className="btn sm ghost" onClick={() => onSave(null).then(onDone, () => {})}>{t('철회', 'Withdraw')}</button>}
      </div>
      <span className="muted">{t('장비가 알려 준 값', 'What the device says')}: {saidLayout ?? '—'} · {saidCount ?? '—'}
        {t('채널. 칸은 연구실이 배선한 대로 직접 적습니다.', ' channels. Write the fields from how the lab wired it.')}</span>
      {warn && <span style={{ color: 'var(--bad)' }}>{t('등록 전에 확인하세요', 'Check before declaring')}: {warn}. {t('그대로 등록하려면 다시 누르세요.', 'Press again to declare it anyway.')}</span>}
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
  const [declaring, setDeclaring] = useState<string | null>(null)
  const can = (a: string) => me?.can.includes(a)
  const run = (p: Promise<unknown>) => p.then(() => { setErr(null); cultures.reload(); devices.reload(); users.reload() }, (e: Error) => setErr(problem(e)))

  return (
    <>
      <div className="head"><div><h1 className="in-bar">{t('배양체·장비', 'Cultures and devices')}</h1><p className="muted">{t('배양체의 상태와 건강 점수, 장비 연결, 사용자를 관리합니다.', 'Culture status and health, device agent connections, and users.')}</p></div></div>
      {err && <div className="alert">{err}</div>}
      {secret && <Secret {...secret} onClose={() => setSecret(null)} />}
      <DeviceShelf devices={devices.data ?? []} />
      <section className="card stack">
        <h2 style={{ margin: 0 }}>{t('배양체', 'Cultures')}</h2>
        <div className="scroll"><table>
          <thead><tr><th>{t('배양체', 'Culture')}</th><th>{t('장비', 'Device')}</th><th>{t('상태', 'Status')}</th><th>{t('건강 점수 (최근 14회)', 'Health score (last 14)')}</th><th>{t('오늘 사용 전하', 'Charge today')}</th><th></th></tr></thead>
          <tbody>{cultures.data?.map((c) => (
            <tr key={c.id}>
              <td><b>{c.label}</b> <SimulatedTag on={c.simulated} />{c.notes && <div className="small muted">{c.simulated && c.notes === 'virtual culture on the simulator' ? t('시뮬레이터 가상 배양체', c.notes) : c.notes}</div>}
                <div className="small"><DescriptionText d={c.description} /></div>
                {can('culture.manage') && (
                  <details className="small"><summary className="muted">{c.description ? t('설명 수정', 'Edit description') : t('종과 세포주 입력', 'Add species and cell line')}</summary>
                    <DescriptionForm key={JSON.stringify(c.description)} d={c.description} label={c.label} onSave={(v) => run(api.describeCulture(c.id, v))} /></details>)}</td>
              <td className="nowrap">{devices.data?.find((d) => d.id === c.device_id)?.name}</td>
              <td><StatusBadge s={c.status} />{c.rest_until * 1000 > Date.now() && <div className="small muted">{t(`${time(c.rest_until)}까지`, `until ${time(c.rest_until)}`)}</div>}
                {c.holds?.map((h) => <HeldTemplate key={h.job_id} h={h} label={c.label} onRelease={can('culture.manage') ? (note) => run(api.releaseTemplate(c.id, h.template, note)) : undefined} />)}</td>
              <td style={{ width: 170, minWidth: 110 }}><b>{c.health === null ? '—' : c.health.toFixed(2)}</b>
                {c.history && c.history.length > 1 && <Series a={c.history.map((h) => h.health * 100)} height={50} bare label={t('건강 점수 추이', 'Health over time')} />}</td>
              <td style={{ width: 210, minWidth: 170 }}><BudgetMeter used={c.budget?.used_nc ?? 0} cap={c.budget?.cap_nc ?? null} /></td>
              <td>{can('culture.manage') && (
                <select value="" onChange={(e) => e.target.value && run(api.setCulture(c.id, e.target.value))} aria-label={`${c.label} ${t('상태 변경', 'change status')}`}>
                  <option value="">{t('상태 변경', 'Change status')}</option><option value="active">{t('활성', 'Active')}</option><option value="resting">{t('휴식 중', 'Resting')}</option>
                  <option value="degraded">{t('상태 나쁨', 'Degraded')}</option><option value="retired">{t('폐기', 'Retired')}</option></select>)}</td>
            </tr>))}</tbody>
        </table></div>
        <div className="small muted">{t('대기열은 배양체 점수가 높은 순서로, 점수가 같으면 제출 순서로 실행됩니다. 배양체 점수 = 건강 점수 × (1 − 일일 전하 사용률)', 'Queued runs are taken by culture score = health × (1 − the share of today’s charge used), highest first, and by arrival time within the same score.')}</div>
        <div className="small muted">{t('건강 점수 = 0.4 × 활성 채널 비율 + 0.3 × 발화율 안정성 + 0.3 × 반응성. 0.5 미만이면 “상태 나쁨”으로 변경되고 한도가 축소됩니다.', 'Health = 0.4 × share of active channels + 0.3 × firing-rate stability + 0.3 × responsiveness. Below 0.5 the culture becomes degraded and the limits shrink.')}</div>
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
              <Fragment key={d.id}><tr className="kept"><td><b className="nowrap">{d.name}</b><div className="small muted nowrap">{d.kind} · {d.driver === 'inproc' ? t('서버 내장', 'built in') : t('에이전트', 'agent')}</div></td>
                <td><StatusBadge s={d.status} /><div className="small muted">{d.driver === 'agent' && d.last_seen ? ago(d.last_seen) : ''}</div></td>
                <td className="small">{d.agent_version ?? '—'}{d.templates && <div className="muted">{Object.entries(d.templates).map(([k, v]) => `${k}@${v}`).join(', ')}</div>}</td>
                <td className="small">{d.queue?.ahead ?? 0}</td>
                <td>{can('device.manage') && d.driver === 'agent' && <button className="btn sm ghost" onClick={() => run(api.setDevice(d.id, !d.enabled))}>{d.enabled ? t('사용 중지', 'Disable') : t('다시 사용', 'Enable')}</button>}</td></tr>
                {/* What the lab said about this device and what was measured on it are sentences, not columns:
                    they read across the card rather than in the width of the device's name. */}
                <tr><td colSpan={5} style={{ paddingTop: 0 }}>
                  <div className="row" style={{ gap: '2px 16px', flexWrap: 'wrap', alignItems: 'baseline' }}>
                    <ValidationLine d={d} />
                    <DeclarationLine d={d} canManage={!!can('device.manage')} open={declaring === d.id}
                      onOpen={() => setDeclaring(declaring === d.id ? null : d.id)} />
                  </div></td></tr>
                {declaring === d.id && needsDeclaration(d) && can('device.manage') && (
                  <tr><td colSpan={5}>
                    <DeclarationForm d={d} onDone={() => setDeclaring(null)}
                      onSave={(v) => api.declareDevice(d.id, v).then(() => { setErr(null); devices.reload() },
                        (e: Error) => { setErr(problem(e)); throw e })} />
                  </td></tr>)}
              </Fragment>))}</tbody>
          </table></div>
          {can('device.manage') && (
            <div className="row">
              <input style={{ flex: '1 1 150px' }} placeholder={t('장비 이름 (예: CL1-A)', 'Device name (e.g. CL1-A)')} value={newDev.name} onChange={(e) => setNewDev({ ...newDev, name: e.target.value })} />
              <select value={newDev.kind} onChange={(e) => setNewDev({ ...newDev, kind: e.target.value })}><option value="cl1">CL1</option><option value="sim">{t('시뮬레이터', 'Simulator')}</option></select>
              <button className="btn" disabled={!newDev.name} onClick={() => api.addDevice(newDev.name, newDev.kind).then((d) => {
                setSecret({ label: `${d.name} ${t('에이전트 토큰', 'agent token')} (CELLENV_AGENT_TOKEN)`, value: d.token }); setNewDev({ ...newDev, name: '' }); devices.reload()
              }, (e: Error) => setErr(problem(e)))}>{t('등록', 'Register')}</button>
            </div>)}
          <div className="small muted">{t('장비가 연결된 컴퓨터에서 실행할 명령', 'Run on the computer the device is connected to')}: <span className="mono" style={{ overflowWrap: 'anywhere' }}>CELLENV_AGENT_TOKEN=… cellenv-agent-cl --gateway {location.origin}</span></div>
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
            <div className="small muted">{t('승인자는 정책 변경을 승인하고, 운영자는 배양체와 장비를 관리합니다. 본인이 제안한 정책은 직접 승인할 수 없습니다.', 'Approvers approve policy changes; operators manage cultures and devices. Nobody can approve their own policy proposal.')}</div>
          </section>)}
      </div>
    </>
  )
}
