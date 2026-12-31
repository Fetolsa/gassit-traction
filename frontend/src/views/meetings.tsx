import { useEffect, useState } from 'react'
import { call } from '../api'
import { useApp } from '../ctx'
import { SLOTS, ampm, both } from '../times'
import { fd } from '../util'
import { CallPanel } from './call'
import { MeetingRecorder } from './voice'
import { Asked } from './asked'

/* Meetings: every call belongs to a meeting. Upcoming (locked) meetings, meetings being scheduled,
   and "meet now about a problem" for the unplanned ones, which always name the problem they are about. */

const at = (date: string, hhmm: string) => new Date(`${date}T${hhmm}:00+01:00`).getTime()  // Lagos is UTC+1 all year
const live = (m: any) => { const now = Date.now(); return now >= at(m.date, m.start) - 15 * 60000 && now <= at(m.date, m.end) }

export function MeetingsHub() {
  const { st, toast, refresh } = useApp()
  const [o, setO] = useState<any>(null)
  const [open, setOpen] = useState<string | null>(null)
  const [newp, setNewp] = useState<{ on: boolean; issue: string; text: string }>({ on: false, issue: '', text: '' })
  const load = () => call('api.hub.overview').then(setO).catch(() => {})
  useEffect(() => { load(); const t = window.setInterval(load, 30000); return () => clearInterval(t) }, [])
  if (!st.me.leader || !o) return null
  const startProblem = async () => {
    try {
      await call('api.hub.meet_now', newp.issue ? { issue: newp.issue } : { problem: newp.text })
      setNewp({ on: false, issue: '', text: '' }); await load(); toast('Meeting started. The team has been told. Join below.')
    } catch (e: any) { toast(e.message, 'Meeting', true) }
  }
  const nothing = !o.upcoming.length && !o.scheduling.length && !o.problem_meetings.length
  return <div className="card hub" style={{ gridColumn: '1/-1' }}>
    <div className="hd"><h3 style={{ margin: 0 }}>Meetings</h3>
      {!newp.on && <button className="lk" onClick={() => setNewp({ ...newp, on: true })}>Meet now about a problem</button>}</div>

    {newp.on && <div className="mt">
      <p className="m">An unplanned meeting is always about one problem: name it, discuss it, solve it. It ends with 7-day actions or the problem marked solved.</p>
      {o.problems.length > 0 && <label>From the problems list<select value={newp.issue} onChange={e => setNewp({ ...newp, issue: e.target.value })}>
        <option value="">Choose, or type a new one below</option>{o.problems.map((p: any) => <option key={p.name} value={p.name}>{p.title}</option>)}</select></label>}
      {!newp.issue && <label>The problem<input value={newp.text} maxLength={140} placeholder="e.g. Agege ran out of 12.5 kg cylinders again" onChange={e => setNewp({ ...newp, text: e.target.value })} /></label>}
      <div className="row"><button className="pri" disabled={!newp.issue && newp.text.trim().length < 5} onClick={startProblem}>Start the meeting</button>
        <button className="lk" onClick={() => setNewp({ on: false, issue: '', text: '' })}>Cancel</button></div></div>}

    {o.problem_meetings.map((m: any) => <div className="mt" key={m.target}>
      <div className="t">Problem: {m.title}</div><div className="m">Started by {m.by}. Identify the real problem, discuss it, solve it.</div>
      <CallPanel target={m.target} label={`Problem: ${m.title}`} />
      <CloseProblem name={m.target.slice(5)} onDone={() => { load(); refresh() }} />
      <MeetingRecorder target={m.target} label="this meeting in person" quiet /></div>)}

    {o.upcoming.map((m: any) => <div className="mt" key={m.target}>
      <div className="t">{m.title}</div>
      <div className="m">{fd(m.date)} · {both(m.start, m.end, m.date)}{m.facilitator ? ` · ${m.facilitator} facilitates` : ''}{m.invited ? ` · only ${m.invited.join(' and ')}` : ''}</div>
      {m.prep_due && !m.my_prep && m.status === 'Input' && <p className="tag warn" style={{ display: 'inline-block' }}>Your preparation is due {fd(m.prep_due)}</p>}
      {m.time_change?.state === 'open' && <TimeChange m={m} me={st.me.name} onDone={load} />}
      {live(m) && m.kind !== 'weekly' && <RunDay m={m} />}
      {live(m) && m.kind === 'weekly' && <button className="pri" onClick={() => { location.hash = '#l10' }}>{m.open ? 'Open the meeting screen' : 'Start the weekly meeting'}</button>}
      {live(m) ? <CallPanel target={m.target} label={m.title} /> : null}
      <div className="row" style={{ flexWrap: 'wrap' }}>
        <button onClick={() => setOpen(open === m.target ? null : m.target)}>{open === m.target ? 'Hide the pack' : 'Get ready'}</button>
        {m.window && m.time_change?.state !== 'open' && !live(m) && <ProposeTime m={m} onDone={load} />}</div>
      <GuestLink target={m.target} title={m.title} />
      {open === m.target && <Pack target={m.target} />}
      <MeetingRecorder target={m.target} label="it in person" quiet reviewOnly={!live(m)} /></div>)}

    {o.scheduling.map((m: any) => <div className="mt" key={m.target}>
      <div className="t">{m.title} <span className="tag">being scheduled</span></div>
      <div className="m">{m.voted} of {m.of} have voted on the dates ({m.quorum} needed to lock){m.facilitator_of ? ` · facilitator: ${m.facilitator_voted} of ${m.facilitator_of} registered have voted` : ''}</div>
      <button className="lk" onClick={() => { location.hash = m.kind === 'fd' ? '#team' : '#vto' }}>Vote</button></div>)}

    {(st.notes_waiting || []).filter((n: any) => !o.upcoming.some((m: any) => m.target === n.target) && !o.problem_meetings.some((m: any) => m.target === n.target))
      .map((n: any) => <MeetingRecorder key={n.target} target={n.target} label={n.title} quiet reviewOnly />)}
    {nothing && <p className="m">No meetings yet. Calls always belong to a meeting: a scheduled one, or a problem you name with "Meet now about a problem".</p>}
  </div>
}

export function Pack({ target }: { target: string }) {
  const { toast } = useApp()
  const [p, setP] = useState<any>(null), [q, setQ] = useState('')
  useEffect(() => { call('api.hub.pack', { target }).then(setP).catch((e: any) => toast(e.message, 'Pack', true)) }, [target])  // eslint-disable-line react-hooks/exhaustive-deps
  if (!p) return <p className="m">Loading…</p>
  return <div className="pack">
    {p.lead && <p style={{ marginTop: 0 }}><b>{p.lead}</b> leads{p.facilitator ? `; ${p.facilitator} keeps time and the problems list` : ''}.</p>}
    <Asked p={p} target={target} />
    {p.outcomes?.length > 0 && <><h4>The meeting is done when we have</h4><ol>{p.outcomes.map((x: string) => <li key={x}>{x}</li>)}</ol></>}
    <h4>Agenda <span className="m">(Lagos time)</span></h4>
    <table className="gw"><tbody>{p.agenda.map(([a, b, label]: string[]) => <tr key={a}><td style={{ whiteSpace: 'nowrap' }}>{ampm(a)}–{ampm(b)}</td><td>{label}</td></tr>)}</tbody></table>
    <h4>To come prepared</h4><ul>{p.my_part.map((x: string) => <li key={x}>{x}</li>)}</ul>
    {p.insights?.length > 0 && <><h4>What the numbers suggest</h4><ul>{p.insights.map((x: string) => <li key={x}>{x}</li>)}</ul></>}
    {p.problems?.length > 0 && <><h4>Problems list so far</h4><p className="m">The team picks the top 3 in the meeting.</p><ul>{p.problems.map((x: string) => <li key={x}>{x}</li>)}</ul></>}
    <h4>Questions for the meeting</h4>
    {p.questions.length ? <ul>{p.questions.map((x: any) => <li key={x.name}>{x.title} <span className="m">· {x.raised_by}</span></li>)}</ul> : <p className="m">None yet.</p>}
    <div className="row"><input value={q} maxLength={140} placeholder="A question or problem you want covered" onChange={e => setQ(e.target.value)} />
      <button disabled={q.trim().length < 3} onClick={async () => { try { const qs = await call('api.hub.add_question', { target, text: q }); setP({ ...p, questions: qs }); setQ(''); toast('Added. Everyone has been told.') } catch (e: any) { toast(e.message, 'Question', true) } }}>Add</button></div>
  </div>
}

function ProposeTime({ m, onDone }: { m: any; onDone: () => void }) {
  const { toast } = useApp()
  const [on, setOn] = useState(false), [a, setA] = useState(m.start), [b, setB] = useState(m.end), [why, setWhy] = useState('')
  const slots = SLOTS.filter(t => t >= m.window[0] && t <= m.window[1])
  if (!on) return <button className="lk" onClick={() => setOn(true)}>Suggest another time</button>
  return <div className="mt" style={{ width: '100%' }}>
    <p className="m">Any time inside the agreed window ({ampm(m.window[0])} to {ampm(m.window[1])} Lagos). It changes once enough of the team approves.</p>
    <div className="row"><label style={{ flex: 1 }}>From<select value={a} onChange={e => setA(e.target.value)}>{slots.slice(0, -1).map(t => <option key={t} value={t}>{ampm(t)}</option>)}</select></label>
      <label style={{ flex: 1 }}>To<select value={b} onChange={e => setB(e.target.value)}>{slots.slice(1).map(t => <option key={t} value={t}>{ampm(t)}</option>)}</select></label></div>
    <p className="m">{both(a, b, m.date)}</p>
    <label>Why? <span className="m">(optional)</span><input value={why} maxLength={200} onChange={e => setWhy(e.target.value)} /></label>
    <div className="row"><button className="pri" disabled={b <= a || (a === m.start && b === m.end)} onClick={async () => {
      try { await call('api.hub.propose_time', { session: m.kind, start: a, end: b, reason: why }); toast('Suggested. Everyone has been asked to approve or reject.'); setOn(false); onDone() }
      catch (e: any) { toast(e.message, 'Time', true) } }}>Suggest it</button><button className="lk" onClick={() => setOn(false)}>Cancel</button></div></div>
}

function TimeChange({ m, me, onDone }: { m: any; me: string; onDone: () => void }) {
  const { toast } = useApp()
  const tc = m.time_change, mine = tc.votes?.[me]
  const yes = Object.values(tc.votes || {}).filter(v => v === 'yes').length, no = Object.values(tc.votes || {}).filter(v => v === 'no').length
  const ans = async (x: string) => { try { await call('api.hub.answer_time', { session: m.kind, answer: x }); toast('Thanks, recorded.'); onDone() } catch (e: any) { toast(e.message, 'Time', true) } }
  return <div className="tc">
    <b>{tc.by} suggests {ampm(tc.start)} to {ampm(tc.end)} Lagos</b> <span className="m">({both(tc.start, tc.end, m.date).split(' · ')[1] || ''})</span>
    {tc.reason && <div className="m">“{tc.reason}”</div>}
    <div className="m">{yes} approve · {no} reject</div>
    {!mine ? <div className="row"><button className="pri" onClick={() => ans('yes')}>Approve</button><button onClick={() => ans('no')}>Reject</button></div>
      : <div className="m">You {mine === 'yes' ? 'approved' : 'rejected'}. <button className="lk" onClick={() => ans(mine === 'yes' ? 'no' : 'yes')}>Change my answer</button></div>}
  </div>
}

/* Closing a problem meeting the EOS way: solved means someone owns what happens next. */
function CloseProblem({ name, onDone }: { name: string; onDone: () => void }) {
  const { st, toast } = useApp()
  const [mode, setMode] = useState<'' | 'solved' | 'open'>(''), [act, setAct] = useState(''), [own, setOwn] = useState(''), [dec, setDec] = useState('')
  const go = async () => {
    try {
      await call('api.hub.end_meeting', { name, solved: mode === 'solved' ? 1 : 0, action: act, owner: own, outcome: dec })
      toast(mode === 'solved' ? 'Closed: solved. The team has been told.' : 'Closed. The problem stays on the list for the weekly meeting.'); onDone()
    } catch (e: any) { toast(e.message, 'Meeting', true) }
  }
  if (!mode) return <div className="row"><button onClick={() => setMode('solved')}>Close: solved</button><button className="lk" onClick={() => setMode('open')}>Close: not solved yet</button></div>
  const okSolved = (act.trim().length > 3 && own) || dec.trim().length > 4
  return <div className="mt">
    {mode === 'solved' ? <p className="m">Solved means someone owns what happens next. Add the 7-day action, or write the decision if nothing more needs doing.</p>
      : <p className="m">Note where it got to; it stays on the problems list for the weekly meeting. Add an action if someone is taking a next step.</p>}
    <label>7-day action<input value={act} maxLength={140} placeholder="e.g. Agree a weekly 12.5 kg top-up with the Agege hub" onChange={e => setAct(e.target.value)} /></label>
    {act.trim() && <label>Owner<select value={own} onChange={e => setOwn(e.target.value)}><option value="">Choose</option>{(st.leaders || []).map((x: string) => <option key={x}>{x}</option>)}</select></label>}
    <label>{mode === 'solved' ? 'Decision' : 'Where it got to'} <span className="m">(optional if there is an action)</span><input value={dec} maxLength={300} onChange={e => setDec(e.target.value)} /></label>
    <div className="row"><button className="pri" disabled={mode === 'solved' ? !okSolved : !!(act.trim() && !own)} onClick={go}>Close the meeting</button><button className="lk" onClick={() => setMode('')}>Back</button></div>
  </div>
}

/* The Set-up Day and Vision Days, live: where we are on the agenda by the clock, what is next, and where in the app that part is done. */
const WHERE_ON: [RegExp, string, string][] = [[/who does what/i, '#ac', 'Open Who does what'], [/90-day/i, '#rocks', 'Open 90-day priorities'],
  [/weekly numbers/i, '#scorecard', 'Open Weekly numbers'], [/meeting rhythm/i, '#l10', 'Open the weekly meeting set-up'], [/problems/i, '#issues', 'Open Problems to solve'],
  [/core values|core focus|10-year|marketing|3-year|1-year|set-up day tools/i, '#vto', 'Open Vision and plan']]
function RunDay({ m }: { m: any }) {
  const [p, setP] = useState<any>(null), [, tick] = useState(0)
  useEffect(() => { call('api.hub.pack', { target: m.target }).then(setP).catch(() => {}) }, [m.target, m.start, m.end])
  useEffect(() => { const t = window.setInterval(() => tick(x => x + 1), 30000); return () => clearInterval(t) }, [])
  if (!p) return null
  const now = Date.now(), items = p.agenda.map(([a, b, label]: string[]) => ({ a, b, label, s: at(m.date, a), e: at(m.date, b) }))
  const i = items.findIndex((x: any) => now >= x.s && now < x.e), cur = items[i], next = items[i + 1]
  const link: any = cur && m.kind !== 'meet' && (String(m.kind).startsWith('q') ? [null, '#quarter', 'Open the quarterly review'] : WHERE_ON.find(([re]) => re.test(cur.label)))
  return <div className="pack">
    {!cur ? <p className="m">{now < items[0].s ? `Starts at ${ampm(items[0].a)} Lagos time. Join the call from 15 minutes before.` : 'Time is up. Facilitator: mark the day held on the session card, then everyone confirms they are in.'}</p>
      : <><div className="m">Now, until {ampm(cur.b)} ({Math.max(0, Math.round((cur.e - now) / 60000))} min left)</div><h4 style={{ margin: '2px 0 8px' }}>{cur.label}</h4>
        {link && <button onClick={() => { location.hash = link[1] }}>{link[2]}</button>}
        {/questions/i.test(cur.label) && (p.questions.length ? <ul>{p.questions.map((q: any) => <li key={q.name}>{q.title} <span className="m">· {q.raised_by}</span></li>)}</ul> : <p className="m">No questions were sent in.</p>)}
        {next && <p className="m" style={{ marginTop: 8 }}>Next at {ampm(next.a)}: {next.label}</p>}</>}
    <details open={m.kind === 'meet'} style={{ marginTop: 8 }}><summary className="m">Full agenda</summary><ul>{items.map((x: any, k: number) => <li key={x.a} style={{ fontWeight: k === i ? 700 : 400 }}>{ampm(x.a)} {x.label}</li>)}</ul></details>
  </div>
}

/* Top of Home: the next meeting within 2 days, what it covers, who runs it, and what to read first. */
export function NextUp() {
  const [o, setO] = useState<any>(null), [p, setP] = useState<any>(null), [more, setMore] = useState(false), [rv, setRv] = useState<any>(null)
  useEffect(() => { call('api.hub.overview').then(setO).catch(() => {}); call('api.hub.review').then(setRv).catch(() => {}) }, [])
  const m = o?.upcoming?.find((x: any) => at(x.date, x.end) > Date.now() && at(x.date, x.start) - Date.now() < 48 * 3600000)
  useEffect(() => { if (m) call('api.hub.pack', { target: m.target }).then(setP).catch(() => {}) }, [m?.target])  // eslint-disable-line react-hooks/exhaustive-deps
  if (!m) return null
  const d = new Date(m.date + 'T12:00:00'), today = new Date().toISOString().slice(0, 10)
  const when = m.date === today ? 'Today' : (at(m.date, '00:00') - Date.now() < 36 * 3600000 ? 'Tomorrow' : d.toLocaleDateString('en-GB', { weekday: 'long' }))
  return <div className="card upnext" style={{ gridColumn: '1/-1' }}>
    <span className="m">Next meeting</span>
    <h3 style={{ margin: '2px 0 4px' }}>{m.title}{m.kind === 'fd' && p?.agenda?.length <= 4 ? ', part 2' : ''}</h3>
    <p style={{ margin: 0 }}><b>{when}</b>, {fd(m.date)} · {both(m.start, m.end, m.date)}</p>
    {m.facilitator && <p className="m" style={{ margin: '2px 0 0' }}>{m.facilitator} facilitates</p>}
    {p && <ol className="ag">{p.agenda.map(([a, , label]: string[]) => <li key={a}><span className="m">{ampm(a)}</span> {label}</li>)}</ol>}
    <div className="row" style={{ flexWrap: 'wrap' }}>
      {rv && rv.target === m.target && <button className="pri" onClick={() => document.getElementById('review')?.scrollIntoView({ behavior: 'smooth' })}>Read the draft 2027 goals</button>}
      <button onClick={() => setMore(!more)}>{more ? 'Hide' : 'Add a question for the meeting'}</button></div>
    {more && <Pack target={m.target} />}
  </div>
}

/* For anyone invited to a meeting by name (staff included): when it is, the agenda, and the call once it opens. */
export function MyInvites() {
  const [ms, setMs] = useState<any[]>([]), [, tick] = useState(0), [open, setOpen] = useState('')
  useEffect(() => { if (ms.length && !open) setOpen(ms[0].target) }, [ms])  // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { const f = () => call('api.hub.my_meetings').then(setMs).catch(() => {}); f(); const t = window.setInterval(() => { f(); tick(x => x + 1) }, 30000); return () => clearInterval(t) }, [])
  if (!ms.length) return null
  return <div className="card upnext" style={{ gridColumn: '1/-1' }}>
    <span className="m">Your meetings</span>
    {ms.map(m => live(m) ? <Focus key={m.target} m={m} /> : <div className="mt" key={m.target}>
      <div className="t">{m.title}</div>
      <div className="m">{fd(m.date)} · {both(m.start, m.end, m.date)} · with {m.invited.join(', ')}</div>
      {live(m) ? <CallPanel target={m.target} label={m.title} /> : <p className="m">The call opens here 15 minutes before the start.</p>}
      <button className="lk" onClick={() => setOpen(open === m.target ? '' : m.target)}>{open === m.target ? 'Hide the agenda' : 'See the agenda'}</button>
      {open === m.target && <Pack target={m.target} />}
    </div>)}
  </div>
}

/* A meeting on now: nothing else on the page. The item running now, the call, recording, the full agenda. */
export function useLiveMeeting() {
  const [m, setM] = useState<any>(null)
  useEffect(() => {
    const f = () => call('api.hub.my_meetings').then((ms: any[]) => setM(ms.find(x => live(x)) || null)).catch(() => {})
    f(); const t = window.setInterval(f, 30000); return () => clearInterval(t)
  }, [])
  return m
}
export function Focus({ m, onExit }: { m: any; onExit?: () => void }) {
  return <div className="card focus" style={{ gridColumn: '1/-1' }}>
    <div className="hd"><div><span className="m">Meeting on now</span><h3 style={{ margin: '2px 0' }}>{m.title}</h3>
      <div className="m">{both(m.start, m.end, m.date)} · {m.invited.join(', ')}</div></div>
      {onExit && <button className="lk" onClick={onExit}>Show the rest of the app</button>}</div>
    <RunDay m={m} />
    <CallPanel target={m.target} label={m.title} />
    <GuestLink target={m.target} title={m.title} />
    <MeetingRecorder target={m.target} label="the meeting in the room" quiet />
  </div>
}

/* Leaders: a link for someone outside the team to join this call by name, no account needed. */
export function GuestLink({ target, title }: { target: string; title?: string }) {
  const { st, toast } = useApp()
  const [g, setG] = useState<any>(null)
  if (!st.me.leader) return null
  if (!g) return <button className="lk" onClick={async () => { try { setG(await call('api.rtc.guest_link', { target })) } catch (e: any) { toast(e.message, 'Guest link', true) } }}>Invite a guest (link)</button>
  return <div className="mt"><p className="m">Anyone with this link can join this call by typing their name, until {g.until.slice(11)} on {g.until.slice(0, 10)}. They hear and speak, and see shared screens; nothing else in the app.</p>
    <div className="row"><input readOnly value={g.url} onFocus={e => e.target.select()} />
      <button onClick={() => { navigator.clipboard?.writeText(g.url); toast('Link copied.') }}>Copy</button>
      <a className="btn" href={'https://wa.me/?text=' + encodeURIComponent(`You're invited to a Gassit meeting${title ? ': ' + title : ''}. Join the call here (type your name, allow the microphone): ${g.url}`)} target="_blank" rel="noreferrer">Send on WhatsApp</a></div></div>
}
