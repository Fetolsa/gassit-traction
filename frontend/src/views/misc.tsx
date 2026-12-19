import { ChangePassword } from './account'
import { openTour } from './tour'
import { PasskeyManage } from './passkey'
import { useEffect, useState } from 'react'
import { call, logout } from '../api'
import { can, useApp } from '../ctx'
import { MF, MO, addDays, fd, fmt, goalText, iso, pd, status } from '../util'
import { Opts, chime } from './common'
import { lastWeek } from './journey'
import { val, weeks } from './scorecard'

/* ---------------- Calendar ---------------- */
type Ev = { d: Date; ty: string; t: string; sub: string; done?: boolean; mine: boolean }
function events(st: any): Ev[] {
  const me = st.me.name, leader = st.me.leader, E: Ev[] = []
  const add = (d: Date | null, ty: string, t: string, sub: string, mine = leader, done = false) => { if (d) E.push({ d, ty, t, sub, mine, done }) }
  for (const s of st.sessions) {
    if (s.date) add(pd(s.date), 'e', s.type, 'Leadership team')
    if (s.input_due) add(pd(s.input_due), 'e', 'Private input due', s.type)
    if (s.preread_date) add(pd(s.preread_date), 'e', 'Reading shared', s.type)
  }
  if (st.quarter?.start) add(pd(st.quarter.start), 'e', `${st.quarter.name} 90-day priorities start`, '90 days', true)
  if (st.quarter?.end) add(pd(st.quarter.end), 'e', `${st.quarter.name} ends`, '90-day priorities done or not done', true)
  if (st.l10?.day && st.quarter?.end) {
    const di = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'].indexOf(st.l10.day)
    let d = pd(st.quarter.start) || new Date(); while (d.getDay() !== di) d = addDays(d, 1)
    for (; d <= (pd(st.quarter.end) as Date); d = addDays(d, 7)) add(d, 'm', 'weekly meeting', `${st.l10.time} WAT · leadership team`)
  }
  for (const r of st.rocks || []) for (const x of r.milestones) add(pd(x.due_date), 'r', x.description, `90-day priority: ${r.title} · ${r.owner_member}`, r.owner_member === me, !!x.done)
  for (const x of st.todos || []) add(pd(x.due_date), 'd', x.title, `7-day action · ${x.owner_member}`, x.owner_member === me, x.status === 'Done')
  for (const x of st.cleanup || []) add(pd(x.due_date), 'd', x.title, `Data clean-up · ${x.owner_member}`, x.owner_member === me, x.status === 'Verified')
  return E.sort((a, b) => +a.d - +b.d)
}
export function Calendar() {
  const { st, scope } = useApp()
  const now = new Date()
  const [ym, setYm] = useState<[number, number]>([now.getFullYear(), now.getMonth()])
  const [sel, setSel] = useState(iso(now)), [cf, setCf] = useState('all')
  const E = events(st).filter(e => (cf === 'all' || e.ty === cf) && (scope === 'all' || e.mine))
  const [y, mo] = ym, first = new Date(y, mo, 1), off = (first.getDay() + 6) % 7
  const n = Math.ceil((off + new Date(y, mo + 1, 0).getDate()) / 7) * 7
  const cells = Array.from({ length: n }, (_, i) => new Date(y, mo, 1 - off + i))
  const day = E.filter(e => iso(e.d) === sel), up = E.filter(e => iso(e.d) > sel).slice(0, 6)
  const Row = ({ e, d }: { e: Ev; d?: boolean }) => <li className={'ev' + (e.done ? ' done' : '')}><i className={'ty-' + e.ty} /><div><div className="t">{e.t}</div><div className="m">{d ? fd(e.d) + ' · ' : ''}{e.sub}</div></div></li>
  return <>
    <div className="row sp"><h2>Calendar</h2></div>
    <div className="row" style={{ margin: '6px 0 14px' }}><div className="tog" role="group" aria-label="Filter">{[['all', 'All'], ['e', 'EOS sessions'], ['m', 'weekly meetings'], ['r', 'Milestones'], ['d', '7-day actions']].map(([k, l]) =>
      <button key={k} className={cf === k ? 'on' : ''} onClick={() => setCf(k)}>{l}</button>)}</div></div>
    <div className="calw"><div className="card">
      <div className="row sp" style={{ marginBottom: 10 }}><button aria-label="Previous month" onClick={() => setYm(mo === 0 ? [y - 1, 11] : [y, mo - 1])}>‹</button>
        <h3 style={{ margin: 0 }}>{MF[mo]} {y}</h3><button aria-label="Next month" onClick={() => setYm(mo === 11 ? [y + 1, 0] : [y, mo + 1])}>›</button></div>
      <div className="cal">{['M', 'T', 'W', 'T', 'F', 'S', 'S'].map((d, i) => <div key={i} className="dw">{d}</div>)}
        {cells.map(d => { const k = iso(d), ev = E.filter(e => iso(e.d) === k); return <button key={k} onClick={() => setSel(k)} aria-label={`${fd(d)}, ${ev.length} items`}
          className={`${d.getMonth() !== mo ? 'x ' : ''}${k === iso(now) ? 'td ' : ''}${k === sel ? 'sel' : ''}`}>{d.getDate()}<span className="dots">{ev.slice(0, 4).map((e, i) => <i key={i} className={'ty-' + e.ty} />)}</span></button> })}</div>
      <div className="lgd"><span><i className="ty-e" />EOS sessions</span><span><i className="ty-m" />weekly meetings</span><span><i className="ty-r" />90-day priority milestones</span><span><i className="ty-d" />7-day actions and clean-up</span></div></div>
      <div><h3>{fd(sel)}</h3><ul className="lst">{day.length ? day.map((e, i) => <Row key={i} e={e} />) : <li className="m">Nothing on this day.</li>}</ul>
        <h3 style={{ marginTop: 20 }}>Coming up</h3><ul className="lst">{up.length ? up.map((e, i) => <Row key={i} e={e} d />) : <li className="m">Nothing more scheduled.</li>}</ul></div></div>
  </>
}

/* ---------------- Messages ---------------- */
const CH = ['WhatsApp', 'Email', 'WhatsApp and email']
export function Messages() {
  const { st, act } = useApp()
  const people: string[] = st.team.filter((x: any) => !['Deactivated', 'Held until roll-out'].includes(x.status)).map((x: any) => x.name)
  const groups: Record<string, string[]> = { 'Leadership team': st.leaders, Everyone: people }
  const [to, setTo] = useState<string[]>([]), [ch, setCh] = useState('WhatsApp'), [tpl, setTpl] = useState('custom'), [body, setBody] = useState('')
  const tog = (L: string[]) => setTo(L.every(n => to.includes(n)) ? to.filter(n => !L.includes(n)) : [...new Set([...to, ...L])])
  const preview = tpl === 'custom' ? body : (st.templates[tpl] || '').replace('{name}', to[0] || st.me.name).replace('{url}', location.origin + '/traction')
  return <>
    <h2>Messages</h2><p className="sub">WhatsApp from Gassit's business number and email from Gassit's address. Every message is logged with its status.</p>
    <div className="mw">{can.leader(st) && <div className="card"><h3>New message</h3>
      <p className="m" style={{ margin: '0 0 6px' }}>To</p>
      <div className="chips">{Object.entries(groups).map(([g, L]) => <button key={g} className={L.every(n => to.includes(n)) ? 'on' : ''} onClick={() => tog(L)}>{g}</button>)}</div>
      <div className="chips" style={{ marginTop: 6 }}>{people.map(n => <button key={n} className={to.includes(n) ? 'on' : ''} onClick={() => tog([n])}>{n}</button>)}</div>
      <p className="m" style={{ margin: '14px 0 6px' }}>Send by</p><div className="seg">{CH.map(c => <button key={c} className={ch === c ? 'on' : ''} onClick={() => setCh(c)}>{c}</button>)}</div>
      <label className="m" style={{ display: 'block', margin: '14px 0 6px' }}>Template<select value={tpl} onChange={e => setTpl(e.target.value)}>
        <option value="custom">Free text</option>{Object.keys(st.templates).map(k => <option key={k} value={k}>{k.replace(/_/g, ' ')} · approved by Meta</option>)}</select></label>
      <label className="m" style={{ display: 'block', margin: '14px 0 6px' }}>{tpl === 'custom' ? 'Message' : 'Preview'}
        <textarea readOnly={tpl !== 'custom'} value={preview} onChange={e => setBody(e.target.value)} /></label>
      {tpl === 'custom' && ch !== 'Email' && <p className="wt" style={{ margin: '8px 0 0' }}>WhatsApp free text only reaches people who messaged Gassit in the last 24 hours; the rest get it by email.</p>}
      <button className="pri big" style={{ marginTop: 10 }} disabled={!to.length || (tpl === 'custom' && !body.trim())}
        onClick={async () => { if (await act('api.tools.send_message', { recipients: to, channel: ch, template: tpl, body }, `${ch} sent to ${to.length === 1 ? to[0] : to.length + ' people'}.`)) { setTo([]); setBody('') } }}>
        Send to {to.length ? `${to.length} ${to.length === 1 ? 'person' : 'people'}` : '…'}</button></div>}
      <div><h3>Activity</h3><ul className="lst">{st.messages.length ? st.messages.map((m: any) => <li key={m.name}><div className="hd"><div><div className="t">To {m.recipients}</div>
        <div className="m">{m.channel}{m.template !== 'custom' ? ' · ' + m.template.replace(/_/g, ' ') : ''} · {fd(m.creation)} {String(m.creation).slice(11, 16)}</div></div>
        <span className="tag">{m.read_count ? `Read ${m.read_count}` : m.delivered_count ? `Delivered ${m.delivered_count}` : m.sent_count ? `Sent ${m.sent_count}` : m.failed_count ? `${m.failed_count} failed` : 'Sending…'}</span></div>
        <p className="m" style={{ margin: '6px 0 0' }}>{m.body}</p></li>) : <li className="m">No messages yet.</li>}</ul></div></div>
  </>
}

/* ---------------- More ---------------- */
const MORE: [string, string][] = [['team', 'Team'], ['ac', 'Who does what'], ['rocks', '90-day priorities'], ['l10', 'Weekly meeting'], ['issues', 'Problems to solve'], ['todos', '7-day actions'], ['vto', 'Vision and plan'], ['people', 'Values check'], ['messages', 'Messages'], ['process', 'How we do things']]
export function More() {
  const { st, nav, setSheet } = useApp()
  const list = MORE.filter(([k]) => st.me.leader || !['team', 'ac', 'vto', 'people', 'process'].includes(k))
  return <><h2>More</h2><div className="mo">
    {list.map(([k, l]) => <a key={k} href={'#' + k} onClick={e => { e.preventDefault(); nav(k) }}>{l}<span>{can.unlocked(st, k) ? '' : `Opens at step ${st.unlock[k]}`}</span></a>)}
    <a href="#" onClick={e => { e.preventDefault(); openTour() }}>About The Gassit Way<span>The tour, the road ahead, your part</span></a>
    {st.me.admin && <a href="#settings" onClick={e => { e.preventDefault(); nav('settings') }}>Settings<span>WhatsApp, email, Claude</span></a>}
    <button onClick={() => setSheet({ k: 'prof' })}>{st.me.name}<span>{st.me.seat}</span></button>
    <button onClick={async () => { await logout(); location.reload() }}>Sign out<span>›</span></button></div></>
}

/* ---------------- Sheets ---------------- */
const NT0 = ['Numbers due', 'To-dos due', 'Verify requests', 'L10 starting', 'EOS steps', 'Team messages']
// Stored keys stay as they are; these are the words people see
const NTL: Record<string, string> = { 'Numbers due': 'Weekly numbers due', 'To-dos due': '7-day actions due', 'Verify requests': 'Checks to verify', 'L10 starting': 'Weekly meeting starting', 'EOS steps': 'Steps and sessions', 'Team messages': 'Team messages', 'Team activity': 'Team activity (who signed in, voted, handed in)' }
const b64 = (s: string) => { const p = '='.repeat((4 - s.length % 4) % 4), b = atob((s + p).replace(/-/g, '+').replace(/_/g, '/')); return Uint8Array.from([...b].map(c => c.charCodeAt(0))) }

function Profile() {
  const { st, setSheet, act, notify, toast, nav } = useApp()
  const NT = st.me.admin ? [...NT0, 'Team activity'] : NT0
  const [prefs, setPrefs] = useState<Record<string, any>>(() => Object.fromEntries(NT.map(t => [t, st.me.prefs?.[t] || { p: true, w: t !== 'Team activity' && ['Numbers due', 'L10 starting', 'EOS steps', 'Team messages'].includes(t), e: false }])))
  const setP = (t: string, k: string) => { const n = { ...prefs, [t]: { ...prefs[t], [k]: !prefs[t][k] } }; setPrefs(n); call('api.team.save_prefs', { prefs: n }).catch(() => toast('Could not save.', 'Not done', true)) }
  const turnOn = async () => {
    try {
      if (!('Notification' in window) || !('serviceWorker' in navigator)) { toast('This browser cannot show notifications. On iPhone, add Gassit to your Home Screen first.', 'Notifications', true); return }
      const p = await Notification.requestPermission()
      if (p !== 'granted') { toast('Notifications were not allowed. You can allow them in your phone settings.', 'Notifications', true); return }
      const reg = await navigator.serviceWorker.ready
      if (!st.vapid_public_key) { toast('Push is not set up on the server yet.', 'Notifications', true); return }
      const sub = await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: b64(st.vapid_public_key) })
      await act('api.team.push_subscribe', { subscription: sub.toJSON(), user_agent: navigator.userAgent }, 'Notifications are on.')
    } catch (e: any) { toast(e.message || 'Could not turn on notifications.', 'Notifications', true) }
  }
  return <>
    <div className="row sp"><h3 style={{ margin: 0 }}>{st.me.name}</h3><button onClick={() => setSheet(null)}>Close</button></div>
    <p className="m">{st.me.seat} · {st.me.role}</p>
    <h3 style={{ marginTop: 16 }}>Notifications</h3>
    <div className="scroll"><table className="nt"><thead><tr><th /><th>Push</th><th>WhatsApp</th><th>Email</th></tr></thead>
      <tbody>{NT.map(t => <tr key={t}><th>{NTL[t]}</th>{['p', 'w', 'e'].map(k => <td key={k}><input type="checkbox" aria-label={`${t} ${k}`} checked={!!prefs[t][k]} disabled={t === 'Team activity' && k !== 'p'} title={t === 'Team activity' && k !== 'p' ? 'Phone notification only' : undefined} onChange={() => setP(t, k)} /></td>)}</tr>)}</tbody></table></div>
    <div className="row" style={{ margin: '12px 0' }}><button className="pri" onClick={turnOn}>Turn on notifications on this device</button><button onClick={async () => {
        try { const r = await call('api.team.test_push', {}); toast(r.sent ? `Test sent to ${r.sent} of ${r.devices} device${r.devices > 1 ? 's' : ''}. It should arrive in a few seconds.` : `Not sent: ${r.failed.join('; ')}`, 'Notifications', !r.sent) }
        catch (e: any) { toast(e.message || 'Could not send the test.', 'Notifications', true) } }}>Send a test notification</button>
      <button onClick={() => notify('Test: this is the Gassit chime.')}>Play the Gassit chime</button></div>
    <p className="m">Notifications show the Gassit name and flame. The app plays the Gassit chime when it is open; on the lock screen the Gassit sound comes with the Android and iPhone app.</p>
    <h3 style={{ marginTop: 16 }}>Install on your phone</h3>
    <p className="m">Android: open this page in Chrome, tap the menu, then Install app. iPhone: open it in Safari, tap Share, then Add to Home Screen. iPhone notifications only work after this step.</p>
    <PasskeyManage />
    <h3 style={{ marginTop: 16 }}>Account</h3>
    <div className="row" style={{ marginBottom: 12 }}><ChangePassword />{st.me.admin && <button onClick={() => { setSheet(null); nav('settings') }}>Settings</button>}</div>
    <button className="big" onClick={async () => { await logout(); location.reload() }}>Sign out</button>
  </>
}

function MemberForm({ n }: { n: string | null }) {
  const { st, setSheet, act } = useApp()
  const m = n ? st.team.find((x: any) => x.name === n) : null
  const [f, setF] = useState({ member_name: m?.name || '', seat: m?.seat || '', member_role: m?.member_role || 'Member', entity: m?.entity || 'Gassit Corporate',
    reports_to: m?.reports_to || '', email: m?.email || '', whatsapp: m?.whatsapp || '+234 ' })
  const set = (k: string) => (e: any) => setF({ ...f, [k]: e.target.value })
  const [pv, setPv] = useState<{ subject: string; text: string } | null>(null)
  return <>
    <div className="row sp"><h3 style={{ margin: 0 }}>{n ? `Edit ${n}` : 'Add a member'}</h3><button onClick={() => setSheet(null)}>Close</button></div>
    <label>Name<input value={f.member_name} readOnly={!!n} onChange={set('member_name')} /></label>
    <label>Job title today (optional; roles come from Who does what)<input value={f.seat} onChange={set('seat')} /></label>
    <div className="two"><label>Role<select value={f.member_role} onChange={set('member_role')}><Opts list={['Member', 'Leader', 'Admin', 'Board']} /></select></label>
      <label>Entity<select value={f.entity} onChange={set('entity')}><Opts list={['Gassit Epe', 'Gassit Logistics', 'Gassit B2B', 'Gassit Corporate']} /></select></label></div>
    <label>Reports to<select value={f.reports_to} onChange={set('reports_to')}><Opts list={st.team.map((x: any) => x.name).filter((x: string) => x !== n)} blank="Board" /></select></label>
    <label>Email<input type="email" value={f.email} onChange={set('email')} /></label>
    <label>WhatsApp number<input type="tel" value={f.whatsapp} onChange={set('whatsapp')} /></label>
    <p className="m">{st.step >= 8 ? 'The invite goes by WhatsApp and email.' : 'Leaders and Board are invited now. Members are captured now and invited at roll-out, after step 7.'} Board sees everything and gets summaries, but is not on the leadership team.</p>
    {n && <div style={{ margin: '0 0 12px' }}><button className="lk" onClick={async () => setPv(pv ? null : await call('api.team.preview_welcome', { member: n }))}>{pv ? 'Hide' : 'Preview'} the welcome email {n} will get</button>
      {pv && <div className="card" style={{ marginTop: 8, background: 'var(--pn2)' }}><b>{pv.subject}</b><pre style={{ whiteSpace: 'pre-wrap', font: 'inherit', fontSize: 14, margin: '8px 0 0' }}>{pv.text}</pre></div>}</div>}
    <div className="row"><button className="pri" style={{ flex: 1 }} onClick={async () => { if (await act('api.team.save_member', { ...f, existing: n || undefined }, n ? 'Saved.' : `${f.member_name} added.`)) setSheet(null) }}>{n ? 'Save' : 'Add member'}</button>
      {n && n !== st.me.name && <button onClick={async () => { if (await act('api.team.set_active', { member: n, active: m?.status === 'Deactivated' ? 1 : 0 })) setSheet(null) }}>{m?.status === 'Deactivated' ? 'Reactivate' : 'Deactivate'}</button>}</div>
  </>
}

function Trend({ id }: { id: string }) {
  const { st, setSheet } = useApp()
  const m = (st.measurables || []).find((x: any) => x.name === id)
  if (!m) return null
  const W = weeks(), vs = W.map(w => val(m, w)), mx = Math.max(...vs.map(v => v || 0), m.goal || 0) * 1.15 || 1
  const canE = m.ready && (m.source === 'Manual' ? (m.owner_member === st.me.name || st.me.leader) : st.me.leader)
  return <>
    <div className="row sp"><h3 style={{ margin: 0 }}>{m.title}</h3><button onClick={() => setSheet(null)}>Close</button></div>
    <p className="m">{m.owner_member} · {goalText(m)} · {m.source === 'Auto' ? 'auto from ERPNext' : 'entered by owner'}{!m.ready && <> · <span className="wt">not tracking yet</span></>}</p>
    <div className="ch">{m.goal !== null && <div className="gln" style={{ bottom: `calc((100% - 20px) * ${(m.goal / mx).toFixed(3)} + 20px)` }}><span>{fmt(m, m.goal)}</span></div>}
      {W.map((w, i) => <button key={w} className={'bc ' + status(m, vs[i])} onClick={() => canE && setSheet({ k: 'cell', m: m.name, w })} aria-label={`${fd(w)}: ${fmt(m, vs[i]) || 'missing'}`}>
        <i style={{ height: `calc((100% - 20px) * ${((vs[i] || 0) / mx).toFixed(3)})` }} /><span>{pd(w)!.getDate()} {MO[pd(w)!.getMonth()].slice(0, 1)}</span></button>)}</div>
    {canE ? <button className="pri big" onClick={() => setSheet({ k: 'cell', m: m.name, w: lastWeek() })}>{val(m, lastWeek()) === null ? 'Enter' : m.source === 'Auto' ? 'Override' : 'Edit'} last week</button>
      : <p className="m">{m.ready ? 'Only the owner or a leader can change this.' : 'Starts tracking once its data clean-up is verified.'}</p>}
  </>
}

function Cell({ id, w }: { id: string; w: string }) {
  const { st, setSheet, act } = useApp()
  const m = (st.measurables || []).find((x: any) => x.name === id)
  const [v, setV] = useState(''), [r, setR] = useState('')
  useEffect(() => { const x = m ? val(m, w) : null; setV(x === null || x === undefined ? '' : String(x)) }, [id, w])  // eslint-disable-line react-hooks/exhaustive-deps
  if (!m) return null
  const au = m.source === 'Auto'
  return <>
    <div className="row sp"><h3 style={{ margin: 0 }}>{m.title}</h3><button onClick={() => setSheet(null)}>Close</button></div>
    <p className="m">Week of {fd(w)} · {au ? 'from ERPNext; an override needs a reason and is logged' : 'entered by ' + m.owner_member}</p>
    <label>Value<input type="number" step="any" inputMode="decimal" autoFocus value={v} onChange={e => setV(e.target.value)} /></label>
    {au && <label>Reason for override<input value={r} onChange={e => setR(e.target.value)} /></label>}
    <div className="row"><button className="pri" style={{ flex: 1 }} onClick={async () => { if (await act('api.tools.set_entry', { measurable: id, week: w, value: v, reason: r }, 'Saved.')) setSheet({ k: 'tr', m: id }) }}>Save</button>
      <button onClick={() => setSheet({ k: 'tr', m: id })}>Back</button></div>
  </>
}

export function SheetView() {
  const { sheet } = useApp()
  if (!sheet) return null
  if (sheet.k === 'prof') return <Profile />
  if (sheet.k === 'mem') return <MemberForm n={sheet.n} />
  if (sheet.k === 'tr') return <Trend id={sheet.m} />
  if (sheet.k === 'cell') return <Cell id={sheet.m} w={sheet.w} />
  return null
}
