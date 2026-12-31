import { useEffect, useRef, useState } from 'react'
import { call, logout } from '../api'
import { MeetingsHub } from './meetings'
import { ReviewCard } from './review'
import { StatusCard } from './status'
import { Focus, MyInvites, NextUp, useLiveMeeting } from './meetings'
import { SessionPanel } from './vision'
import { openTour } from './tour'
import { PRESETS, SLOTS, Zone, ampm, both, cityOf, fromZone, inZone, lagosToMine, myTz, myZone, oddHours, sameAsLagos } from '../times'
import { can, useApp } from '../ctx'
import { addDays, fd, fmt, goalText, iso, monday, pd, status } from '../util'
import { Flame, GateList, Lock, StepBox } from './common'

const TOOL_LABEL: Record<string, string> = { team: 'Team', ac: 'Who does what', rocks: '90-day priorities', l10: 'Weekly meeting', scorecard: 'Weekly numbers', vto: 'Vision and plan', process: 'Process' }
const RULES = [
  'Onboard everyone once: role, entity, reports-to, WhatsApp and email. EOS rolls out tier by tier, so the leadership team (and the Board) are invited now; staff are captured now and invited at roll-out after step 7. The leaders also agree the Set-up Day date.',
  'Structure first, names second. Agree the functions and the five roles of each, with no names in the boxes. Then put one name in each role and check Get it, Want it, Capacity to do it. One name can hold two roles; one role never has two names.',
  '3 to 7 company priorities for the next 90 days, each owned by one leader and done or not done by quarter end.',
  'The weekly meeting: same day, same time, same agenda, 90 minutes, started and ended on time. Everyone knows how we solve problems: spot it, discuss it, solve it.',
  '5 to 15 weekly numbers that give the leadership team an absolute pulse on the business, each with one owner and a goal. A number is only tracked once its data is clean and verified.',
  'Core values, core focus, 10-year target and marketing strategy. Agree the date, each leader answers privately, Claude brings the answers together, the team settles the differences in the session, then everyone confirms they are in.',
  '3-year picture, 1-year plan, 90-day priorities checked against the plan, and the long-term list of problems, worked the same way as Day 1. The vision and plan is then complete.',
  'Master the weekly meeting as a leadership team (about 3 months), hold the quarterly review, and run the Values check. Then roll out to each department.',
  'Document how we do things so they are followed by all, and give every person one meaningful, manageable number.',
]

export const lastWeek = () => iso(addDays(monday(new Date()), -7))

export function Journey() {
  const { st, nav, act, notify, busy } = useApp()
  return <>
    <h2>Our journey</h2>
    <p className="sub">The Gassit Way follows EOS in the order the book Traction sets out. Each step must be finished and signed off before the next one opens. No step can be skipped.</p>
    <div className="pd">{st.steps.map((_: any, i: number) => <i key={i} className={i < st.step ? 'd' : i === st.step ? 'c' : ''} />)}</div>
    <ol className="jr">{st.steps.map((s: any, i: number) => {
      const cls = i < st.step ? 'dn' : i === st.step ? 'cu' : 'lo'
      const so = st.signoffs.find((x: any) => x.step === i)
      return <li key={i} className={cls}>
        <div className="n">{i < st.step ? '✓' : i}</div>
        <div>
          <div className="ph">{s.phase}</div>
          <div className="hd"><b style={{ fontSize: 18 }}>{s.title}</b><span className={`tag ${i < st.step ? 'ok' : ''}`}>{i < st.step ? 'Signed off' : i === st.step ? 'Now' : 'Locked'}</span></div>
          {i === st.step ? <>
            <p className="rule">{RULES[i]}</p>
            {i < 8 && <GateList gates={st.gates} />}
            <div className="row">
              <button className="pri" onClick={() => nav(s.tool)}>Open {TOOL_LABEL[s.tool] || s.tool}</button>
              {i < 8 && st.gates_ok && can.approver(st) && <button disabled={busy} onClick={async () => {
                if (await act('api.state.sign_off')) notify(`Step ${i} signed off.`)
              }}>Sign off and unlock step {i + 1}</button>}
            </div>
          </> : i < st.step ? <p className="m" style={{ margin: '4px 0 0' }}>Signed off{so ? ` by ${so.signed_by} on ${fd(so.signed_on)}` : ''}.</p>
            : <p className="m" style={{ margin: '4px 0 0' }}>Opens after step {i - 1} is signed off.</p>}
        </div>
      </li>
    })}</ol>
  </>
}

export function LockedView({ v }: { v: string }) {
  const { st, nav } = useApp()
  const s = st.unlock[v] ?? 0
  return <div className="lockv"><Lock /><h2>Not open yet</h2>
    <p className="sub" style={{ margin: '0 auto 16px' }}>This opens at step {s}: {st.steps[s].title}. Gassit is on step {Math.min(st.step, 8)}: {st.steps[Math.min(st.step, 8)].title}.</p>
    <button className="pri" onClick={() => nav('journey')}>See the journey</button></div>
}

export function Waiting() {
  const { st } = useApp()
  return <><div className="grid" style={{ marginBottom: 16 }}><MyInvites /></div>
    <div className="lockv"><Flame className="flame" light /><h2>Welcome, {st.me.name}</h2>
    <p className="sub" style={{ margin: '0 auto' }}>Gassit is setting up EOS with the leadership team first. Meetings you are invited to show above. The rest of the app opens when your department starts, at roll-out; you'll get a WhatsApp message then.</p></div></>
}

/* Admin: which nudge medium works */
function NudgeReport() {
  const [r, setR] = useState<any>(null)
  useEffect(() => { call('eos.nudge.report').then(setR).catch(() => setR(null)) }, [])
  if (!r) return null
  const any = r.channels.some((c: any) => c.sent)
  return <div className="card"><h3>Nudges: which medium works</h3>
    {!any ? <p className="m">No nudges yet. Anyone with something waiting is nudged every 3 hours (6 am to 10 pm their time, at most 4 a day). Results show here.</p> : <>
      <div className="scroll"><table className="gw"><thead><tr><th>Medium</th><th>Sent</th><th>Opened</th><th>Led to action</th><th>Typically done in</th></tr></thead>
        <tbody>{r.channels.filter((c: any) => c.sent).map((c: any) => <tr key={c.channel}><th>{c.channel === 'App' ? 'App notification' : c.channel}</th><td>{c.sent}</td>
          <td>{c.opened} ({Math.round(100 * c.opened / c.sent)}%)</td><td>{c.acted}</td><td>{c.median_hours == null ? '—' : `${c.median_hours} h`}</td></tr>)}</tbody></table></div>
      <ul className="lst">{r.people.map((p: any) => <li key={p.member}><div className="t">{p.member}</div>
        <div className="m">{p.sent} nudge{p.sent === 1 ? '' : 's'} · responds best to {p.best === 'App' ? 'app notifications' : p.best || 'not known yet'}{p.waiting.length ? ` · still to do: ${p.waiting.join(', ')}` : ' · nothing waiting'}</div></li>)}</ul></>}
  </div>
}

/* What this person has to do now, and where to do it */
type Act = { t: string; why?: string; go: () => void; todo?: string }
export function myActions(st: any): Act[] {
  const out: Act[] = []
  const me = st.me.name, ap = !!st.me.approver, leader = !!st.me.leader
  if (st.me.is_administrator || st.me.board) return out
  if (leader && !st.me.committed) out.push({ t: 'Take the welcome tour and say “I\'m in”', why: 'About 3 minutes.', go: openTour })
  const step = st.step
  for (const s of st.sessions || []) {
    const q = String(s.key).startsWith('q')
    const steps = s.key === 'fd' ? [0, 1, 2, 3, 4] : s.key === 'v5' ? [5] : q ? [3, 4, 5, 6, 7, 8] : [6]
    if (!steps.includes(step) || s.held) continue
    const where = () => location.hash = s.key === 'fd' ? '#team' : q ? '#quarter' : '#vto'
    const name = s.type
    if (!s.date) {
      if (!s.options.length) { if (ap) out.push({ t: `Propose 2 dates for the ${name}`, go: where }) }
      else {
        const mine = s.options.every((o: string) => s.votes.some((v: any) => v.member === me && v.date === o))
        const L0: string[] = st.leaders, nv = L0.filter(m => s.options.every((o: string) => s.votes.some((v: any) => v.member === m && v.date === o))).length
        const first = [...s.options].sort()[0], byD = new Date(first + 'T12:00:00'); byD.setDate(byD.getDate() - 2)
        const by = byD <= new Date() ? 'today' : `${fd(byD.toISOString().slice(0, 10))}, 12 noon`
        if (leader && !mine) out.push({ t: `Vote on the ${name} dates by ${by}`, why: `${nv} of ${L0.length} have voted. The date is locked once ${st.date_quorum || 3} have.`, go: where })
        const L: string[] = st.leaders, all = L.every(m => s.options.every((o: string) => s.votes.some((v: any) => v.member === m && v.date === o)))
        if (ap && nv >= (st.date_quorum || 3)) out.push({ t: `Lock the ${name} date`, why: `${nv} of ${L0.length} have voted, enough to lock it. Pick the exact time; everyone is told at once.`, go: where })
      }
    }
    const f = s.facilitator
    if (f && !f.facilitator && f.can_vote) {
      if (!f.done && !f.my_vote) out.push({ t: `Vote for the ${name} facilitator`, why: `${(f.voted || []).length} of ${(f.people || []).length} have voted. Votes stay hidden until everyone has.`, go: where })
      if (f.done && f.tied?.length && !(f.agree?.confirmed || []).includes(me))
        out.push({ t: `Agree the facilitator: ${f.tied.join(' or ')}`, why: 'The vote was tied.', go: where })
    }
    if (s.date && leader && s.status === 'Input' && !s.my_submitted)
      out.push({ t: `Hand in your ${name} preparation`, why: s.input_due ? `Due ${fd(s.input_due)}. Private until everyone has handed in.` : undefined, go: where })
    if (s.date && ap && s.status === 'Input' && s.submitted?.length === st.leaders.length) out.push({ t: `Bring the ${name} preparation together`, go: where })
    if (s.date && leader && s.status === 'Pre-read') out.push({ t: `Read the ${name} reading before ${fd(s.date)}`, go: where })
  }
  for (const a of st.after_part || []) {
    const kind = String(a.key).split(':')[0]
    const hash = kind === 'todo' ? '#todos' : '#home'
    if (kind === 'todo') { const d = (st.todos || []).find((x: any) => x.name === String(a.key).split(':')[1]); out.push({ t: d ? d.title : a.t, why: d ? `7-day action, due ${fd(d.due_date)}. Done, or not done?` : undefined, todo: d?.name, go: () => {} }); continue }
    out.push({ t: a.t, why: a.why ? a.why[0].toUpperCase() + a.why.slice(1) + '.' : undefined, go: () => { location.hash = hash; if (kind === 'review') document.getElementById('review')?.scrollIntoView({ behavior: 'smooth' }); else if (hash === '#home') window.scrollTo(0, 400) } })
  }
  if (ap && st.step < 8 && st.gates_ok) out.push({ t: `Sign off step ${st.step}: ${st.steps[st.step].title}`, why: 'Everything is ticked.', go: () => location.hash = '#' + st.steps[st.step].tool })
  return out
}

export function Home() {
  const { st, nav, act } = useApp()
  const me = st.me.name, s = Math.min(st.step, 8), lw = lastWeek()
  const [vals, setVals] = useState<Record<string, string>>({})
  const ms = st.measurables || []
  const todo = ms.filter((m: any) => m.owner_member === me && m.source === 'Manual' && m.ready && !m.entries.some((e: any) => e.week_start === lw && e.value !== null))
  const rocks = (st.rocks || []).filter((r: any) => r.owner_member === me)
  const todos = (st.todos || []).filter((d: any) => d.owner_member === me)
  const myc = (st.cleanup || []).filter((x: any) => (x.owner_member === me && !['Done', 'Verified'].includes(x.status)) || (x.verifier === me && x.status === 'Done'))
  const left = st.gates.filter((g: any) => !g.ok).length
  const acts = myActions(st)
  const liveM = useLiveMeeting(), [showAll, setShowAll] = useState(false)
  if (liveM && !showAll) return <div className="hg"><Focus m={liveM} onExit={() => setShowAll(true)} /></div>
  return <>
    <div className="row sp" style={{ alignItems: 'flex-start' }}><div><h2>Hello, {me}</h2>{st.me.seat && <p className="sub">{st.me.seat}</p>}</div>
      <button className="ico" aria-label="Sign out" title="Sign out" onClick={async () => { await logout(); location.reload() }}>
        <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M15 4h3a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-3M10 17l5-5-5-5M15 12H4" /></svg></button></div>
    <div className="hg">
      {st.me.leader ? <NextUp /> : <MyInvites />}
      {!st.me.is_administrator && !st.me.board && <div className="card next" style={{ gridColumn: '1/-1' }}>
        <span className="m">Your part</span>
        {acts.length ? <ol className="yp">{acts.map((a, i) => <li key={i}>{a.todo
          ? <div className="ypt"><b>{a.t}</b>{a.why && <span>{a.why}</span>}<div className="row" style={{ marginTop: 8 }}>
              <button className="pri" onClick={() => act('api.tools.set_todo_status', { todo: a.todo, status: 'Done' }, 'Marked done.')}>Done</button>
              <button onClick={() => act('api.tools.set_todo_status', { todo: a.todo, status: 'Not done' }, 'Marked not done. It comes up in the next weekly meeting.')}>Not done</button></div></div>
          : <button onClick={a.go}><b>{a.t}</b>{a.why && <span>{a.why}</span>}</button>}</li>)}</ol>
          : <><b>You're all set for now</b><span className="m">We'll let you know when it's your turn.</span></>}
      </div>}
      {(st.me.leader || st.me.board) && <StatusCard />}
      {st.me.leader && <ReviewCard />}
      {st.me.leader && <MeetingsHub />}
      <div className="card" style={{ gridColumn: '1/-1' }}>
        <span className="m">Where the team is · step {s} of 8</span><h3 style={{ margin: '2px 0 8px' }}>{st.steps[s].title}</h3>
        <div className="pd">{st.steps.map((_: any, i: number) => <i key={i} style={{ background: i < st.step ? 'var(--gr)' : i === st.step ? 'var(--sky)' : 'var(--ln)' }} />)}</div>
        <span className="m">{st.step < 8 ? (left ? `${left} thing${left === 1 ? '' : 's'} still to happen before this step is done` : 'Everything is in place for sign-off') : 'Core EOS tools in place'}</span><br />
        <button className="lk" onClick={() => nav('journey')}>See what's left</button>
      </div>
      {st.step >= 5 && <div className="card"><h3>Numbers to enter</h3>
        {todo.length ? <div className="lst">{todo.map((m: any) => <div className="ni" key={m.name}>
          <div><div className="t">{m.title}</div><div className="m">{goalText(m)} · week of {fd(lw)}</div></div>
          <input type="number" step="any" inputMode="decimal" aria-label={m.title} value={vals[m.name] || ''} onChange={e => setVals({ ...vals, [m.name]: e.target.value })} />
          <button className="pri" onClick={() => vals[m.name] !== undefined && vals[m.name] !== '' && act('api.tools.set_entry', { measurable: m.name, week: lw, value: vals[m.name] }, 'Saved.')}>Save</button>
        </div>)}</div> : <p className="ok" style={{ margin: 0 }}>All your numbers are in.</p>}</div>}
      {st.step >= 2 && <div className="card"><h3>My 90-day priorities</h3>
        {rocks.length ? <ul className="lst">{rocks.map((r: any) => { const d = r.milestones.filter((x: any) => x.done).length; return <li key={r.name}>
          <div className="t">{r.title}</div><div className="m">{d}/{r.milestones.length} milestones · due {fd(r.due_date)}</div>
          {st.step >= 3 && <div className="seg" style={{ marginTop: 8 }}>{['On track', 'Off track'].map(k => <button key={k} className={r.status === k ? 'on' : ''} onClick={() => act('api.tools.set_rock_status', { rock: r.name, status: k })}>{k}</button>)}</div>}
        </li> })}</ul> : <p className="m" style={{ margin: 0 }}>No 90-day priorities yet.</p>}</div>}
      {(st.step >= 3 || todos.length > 0) && <div className="card"><h3>My 7-day actions</h3>
        {todos.length ? <ul className="lst">{todos.map((d: any) => <li key={d.name} className={d.status === 'Done' ? 'done' : ''}>
          <label className="ck"><input type="checkbox" checked={d.status === 'Done'} onChange={() => act('api.tools.set_todo_status', { todo: d.name, status: d.status === 'Done' ? 'Open' : 'Done' })} />
            <span><span className="t">{d.title}</span><br /><span className="m">due {fd(d.due_date)}</span></span></label></li>)}</ul> : <p className="m" style={{ margin: 0 }}>Nothing due.</p>}</div>}
      {st.step >= 4 && st.me.leader && <div className="card"><h3>Data clean-up</h3>
        <p className="m">{ms.filter((m: any) => m.ready).length} of {ms.length} numbers tracking.</p>
        {myc.length ? <ul className="lst">{myc.map((x: any) => <li key={x.name}><div className="t">{x.title}</div>
          <div className="m">{x.verifier === me && x.status === 'Done' ? 'Waiting for you to verify' : `Yours · ${x.status}`} · due {fd(x.due_date)}</div></li>)}</ul>
          : <p className="ok" style={{ margin: 0 }}>Nothing waiting on you.</p>}</div>}
      {st.step >= 5 && st.me.leader && <>
        <div className="card dk"><h3>Off goal last week</h3><ul className="lst">{ms.filter((m: any) => status(m, m.entries.find((e: any) => e.week_start === lw)?.value) === 'r').map((m: any) =>
          <li key={m.name}><div className="t">{m.title}</div><div className="m">{m.owner_member} · {fmt(m, m.entries.find((e: any) => e.week_start === lw)?.value)} vs {goalText(m)}</div></li>)}</ul></div>
        <div className="card dk"><h3>Open issues: {(st.issues || []).filter((x: any) => x.status === 'Open').length}</h3><ul className="lst">{(st.issues || []).filter((x: any) => x.status === 'Open').slice(0, 4).map((x: any) =>
          <li key={x.name}><div className="t">{x.title}</div><div className="m">{x.owner_member}</div></li>)}</ul></div>
      </>}
    </div>
  </>
}

/* ---------------- Team ---------------- */
const STATUS_CLASS: Record<string, string> = { 'Held until roll-out': 'st-hold', Invited: 'st-inv', 'Signed in': 'st-active', 'App installed': 'st-app', 'Notifications on': 'st-push', Deactivated: 'st-off' }

export function Team() {
  const { st, setSheet, act } = useApp()
  const adm = can.admin(st), L = st.team, on = L.filter((x: any) => !['Deactivated', 'Held until roll-out'].includes(x.status))
  const c = (k: string) => on.filter((x: any) => x.status === k).length
  const wa = (x: any) => x.whatsapp ? <a href={`https://wa.me/${String(x.whatsapp).replace(/\D/g, '')}`} style={{ color: 'var(--sky)' }}>{x.whatsapp}</a> : null
  const missing = (x: any) => { if (!st.me.leader && !st.me.board) return ''; const m = [!/^\+\d[\d\s]{7,}$/.test(x.whatsapp || '') && 'WhatsApp', !x.email && x.member_role !== 'Member' && 'email'].filter(Boolean); return m.join(', ') }
  const actions = (x: any) => adm && <div className="row">
    <button onClick={() => setSheet({ k: 'mem', n: x.name })}>Edit</button>
    {!['Held until roll-out', 'Deactivated'].includes(x.status) && <button disabled={!x.whatsapp && !x.email} title={!x.whatsapp && !x.email ? 'Add WhatsApp or email first' : ''} onClick={() => act('api.team.invite', { member: x.name }, `Invite sent to ${x.name}.`)}>{x.status === 'Invited' ? 'Send invite' : 'Resend invite'}</button>}
  </div>
  return <>
    <div className="row sp"><h2>Team</h2>{adm && <button className="pri" onClick={() => setSheet({ k: 'mem', n: null })}>Add member</button>}</div>
    <p className="sub">{st.step === 0 ? 'Step 0, onboard the team: add everyone with their WhatsApp and email, and whether they are on the leadership team. Roles come later, from Who does what. Invite the leaders and the Board now and agree the Set-up Day date; staff are invited at roll-out.' : 'Everyone at Gassit on the platform.'}</p>
    <StepBox step={0} />
    {st.step <= 4 && !st.sessions?.find((x: any) => x.key === 'fd')?.held && <SessionPanel k="fd" />}
    {adm && <NudgeReport />}
    <div className="kpis"><div><b>{on.length}</b><span>on the platform</span></div><div><b>{on.length - c('Invited')}</b><span>signed in</span></div>
      <div><b>{c('Notifications on')}</b><span>notifications on</span></div><div><b>{L.filter((x: any) => x.status === 'Held until roll-out').length}</b><span>join at roll-out</span></div></div>
    <div className="wide scroll"><table className="sc"><thead><tr><th>Name</th><th>Role / job</th><th>Role</th><th>Entity</th><th>Reports to</th>{st.me.leader && <><th>Email</th><th>WhatsApp</th></>}<th>Status</th>{adm && <th />}</tr></thead>
      <tbody>{L.map((x: any) => <tr key={x.name} className={['Deactivated', 'Held until roll-out'].includes(x.status) ? 'xo' : ''}>
        <th>{x.name}</th><td>{x.seat}</td><td>{x.member_role}</td><td>{x.entity}</td><td>{x.reports_to}</td>
        {st.me.leader && <><td>{x.email}</td><td>{wa(x)}</td></>}
        <td><span className={'tag ' + STATUS_CLASS[x.status]}>{x.status}</span>{x.committed ? <span className="tag ok" style={{ marginLeft: 6 }}>I'm in</span> : null}{missing(x) && <span className="tag wt" style={{ marginLeft: 6 }}>Missing {missing(x)}</span>}</td>{adm && <td>{actions(x)}</td>}</tr>)}</tbody></table></div>
    <div className="narrow mcs">{L.map((x: any) => <div key={x.name} className={'card ' + (['Deactivated', 'Held until roll-out'].includes(x.status) ? 'xo' : '')} style={{ margin: 0 }}>
      <div className="hd"><div><div className="t">{x.name}</div><div className="m">{x.seat} · {x.member_role}</div></div><span className={'tag ' + STATUS_CLASS[x.status]}>{x.status}</span></div>{x.committed ? <span className="tag ok">I'm in</span> : null}{missing(x) && <span className="tag wt">Missing {missing(x)}</span>}
      <p className="m" style={{ margin: '8px 0' }}>{x.entity}{x.reports_to ? ` · reports to ${x.reports_to}` : ''}{st.me.leader && <><br />{x.email}<br />{wa(x)}</>}</p>{actions(x)}</div>)}</div>
  </>
}

/* ---------------- Date poll ---------------- */
const named = (o: Record<string, string>, q: string) => new Proxy(o, { get: (t, p: string) => t[p] ?? (String(p).startsWith('q') ? q : String(p)) })
const SN: Record<string, string> = named({ fd: 'Set-up Day', v5: 'Vision Day 1', v6: 'Vision Day 2' }, 'Quarterly review')
const TOPIC: Record<string, string> = named({ fd: 'Who does what, 90-day priorities, Meeting rhythm, Weekly numbers', v5: 'Core values, core focus, 10-year target, marketing strategy', v6: '3-year picture, 1-year plan, 90-day priorities, issues' }, 'Score the quarter, check the vision, set the next 90-day priorities, solve the big problems')

/* ---------------- Session documents (pre-reading) ---------------- */
export function SessionDocs({ k }: { k: string }) {
  const { st, act, busy, toast } = useApp()
  const fileRef = useRef<HTMLInputElement>(null)
  const s = st.sessions.find((x: any) => x.key === k)
  if (!s || !(st.me.leader || st.me.board)) return null
  const docs: any[] = s.docs || []
  const ap = can.approver(st)
  if (!docs.length && !ap) return null
  const kb = (n: number) => n > 1048576 ? `${(n / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round(n / 1024))} KB`
  const upload = (e: any) => {
    const f: File | undefined = e.target.files?.[0]; e.target.value = ''
    if (!f) return
    if (f.size > 15 * 1048576) { toast('That file is larger than 15 MB.', 'Not added', true); return }
    const r = new FileReader()
    r.onload = () => act('api.sessions.add_document', { session: k, filename: f.name, filedata: String(r.result) }, `${f.name} added to the ${SN[k]} reading.`)
    r.readAsDataURL(f)
  }
  return <div className="card"><h3>Reading: {SN[k]}</h3>
    <p className="m">Read these before the session.</p>
    <ul className="lst">{docs.length ? docs.map(d => <li key={d.name}><div className="hd">
      <div><a className="t" style={{ color: 'var(--sky)' }} href={`/api/method/gassit_traction.api.sessions.document?file=${encodeURIComponent(d.name)}`} target="_blank" rel="noopener">{d.file_name}</a>
        <div className="m">{kb(d.size || 0)} · added {fd(String(d.added).slice(0, 10))}</div></div>
      {ap && <button className="lk" disabled={busy} onClick={() => act('api.sessions.remove_document', { file: d.name }, 'Removed.')}>Remove</button>}</div></li>)
      : <li className="m">No documents yet.</li>}</ul>
    {ap && <div className="row" style={{ marginTop: 8 }}><button disabled={busy} onClick={() => fileRef.current?.click()}>Add a document</button>
      <input ref={fileRef} type="file" accept=".pdf,.docx,.xlsx,.pptx,.png,.jpg,.jpeg" style={{ display: 'none' }} onChange={upload} aria-label="Choose a document" /></div>}
  </div>
}

export function PollCard({ k }: { k: string }) {
  const { st, act, notify, busy } = useApp()
  const s = st.sessions.find((x: any) => x.key === k)
  const [pick, setPick] = useState('')
  const [edit, setEdit] = useState(false)
  const blank = () => [{ date: '', start: '09:00', end: '13:00' }, { date: '', start: '09:00', end: '13:00' }]
  const [ds, setDs] = useState<{ date: string; start: string; end: string }[]>(blank)
  const [zone, setZone] = useState<Zone>(myZone)
  const [custom, setCustom] = useState<boolean[]>([false, false])
  const [reason, setReason] = useState('')
  const [t0, setT0] = useState(''), [t1, setT1] = useState('')
  if (!s) return null
  const W = (o: string) => (s.windows || {})[o] || ['09:00', '17:00']
  const ready = ds.every(d => d.date && d.start && d.end && d.end > d.start) && ds[0].date !== ds[1].date
  const setRow = (i: number, v: Partial<{ date: string; start: string; end: string }>) => { const x = [...ds]; x[i] = { ...x[i], ...v }; setDs(x) }
  const propose = () => <div className="card"><h3>Propose dates: {SN[k]}</h3>
    <p className="m">{TOPIC[k]}. Offer 2 dates, each with a time. The leaders then mark each one Works, Could or Can't.</p>
    {!sameAsLagos('') && <div className="row" style={{ alignItems: 'center', gap: 8, marginBottom: 12, flexWrap: 'wrap' }}><span className="m">Pick times in</span>
      <div className="seg">{(['Lagos', 'Mine'] as Zone[]).map(z => <button key={z} type="button" className={zone === z ? 'on' : ''} onClick={() => setZone(z)}>{z === 'Lagos' ? 'Lagos time' : `My time (${cityOf(myTz())})`}</button>)}</div></div>}
    {ds.map((d, i) => {
      const preset = PRESETS.find(p => p.start === d.start && p.end === d.end)
      const isCustom = custom[i] || !preset
      const day = d.date
      const warn = d.end > d.start ? oddHours(d.start, d.end, day) : ''
      return <div key={i} className="opt">
        <div className="t">Option {i + 1}</div>
        <input type="date" aria-label={`Option ${i + 1} date`} value={d.date} onChange={e => setRow(i, { date: e.target.value })} />
        <div className="chips">{PRESETS.map(p => <button key={p.label} type="button" className={!isCustom && preset === p ? 'on' : ''}
          onClick={() => { setRow(i, { start: p.start, end: p.end }); setCustom(c => c.map((x, j) => j === i ? false : x)) }}>
          <b>{p.label}</b><span>{ampm(inZone(p.start, zone, day))} to {ampm(inZone(p.end, zone, day))}</span></button>)}
          <button type="button" className={isCustom ? 'on' : ''} onClick={() => setCustom(c => c.map((x, j) => j === i ? true : x))}><b>Custom</b><span>choose times</span></button></div>
        {isCustom && <div className="row" style={{ gap: 6, alignItems: 'center' }}>
          <select aria-label={`Option ${i + 1} start`} value={inZone(d.start, zone, day)} onChange={e => setRow(i, { start: fromZone(e.target.value, zone, day) })}>
            {SLOTS.map(t => <option key={t} value={t}>{ampm(t)}</option>)}</select>
          <span className="m">to</span>
          <select aria-label={`Option ${i + 1} end`} value={inZone(d.end, zone, day)} onChange={e => setRow(i, { end: fromZone(e.target.value, zone, day) })}>
            {SLOTS.map(t => <option key={t} value={t}>{ampm(t)}</option>)}</select></div>}
        <p className={d.end > d.start ? 'm' : 'm bad'} style={{ margin: '6px 0 0' }}>{d.end > d.start ? both(d.start, d.end, day) : 'In Lagos time this ends before it starts. Choose a later end.'}</p>
        {warn && <p className="m bad" style={{ margin: '2px 0 0' }}>Heads up: that is {warn}.</p>}
      </div>
    })}
    {ds[0].date && ds[0].date === ds[1].date && <p className="m bad">Choose two different dates.</p>}
    {s.options.length > 0 && <label>Why are you changing them? <span className="m">(optional, goes in the message to everyone)</span>
      <input value={reason} maxLength={200} placeholder="e.g. to give everyone time to prepare before we start on 4 January" onChange={e => setReason(e.target.value)} /></label>}
    {s.options.length > 0 && <p className="m">Everyone is told straight away that the dates changed. Votes on dates you drop no longer count.</p>}
    <div className="row"><button className="pri" disabled={busy || !ready} onClick={async () => {
      if (await act('api.sessions.set_options', { session: k, dates: ds, reason }, s.options.length ? 'New dates offered. Everyone has been told. Now mark your own row.' : 'Dates offered. Now mark your own row: tap each date.')) { setEdit(false); setReason('') } }}>{s.options.length ? 'Change the dates' : 'Offer these dates'}</button>
      {s.options.length > 0 && <button className="lk" onClick={() => setEdit(false)}>Cancel</button>}</div></div>
  if (!s.date && can.approver(st) && (edit || !s.options.length)) return propose()
  if (!s.date && !s.options.length) return <div className="card"><h3>{SN[k]}</h3><p className="m">{TOPIC[k]}. Waiting for the Visionary or Integrator to propose dates.</p></div>
  if (s.date) return <div className="card"><div className="hd"><h3 style={{ margin: 0 }}>{SN[k]}</h3><span className="tag ok">Booked</span></div>
    <p style={{ margin: '8px 0 0' }}><b>{fd(s.date)}</b> · {both(s.window[0], s.window[1], s.date)} · {TOPIC[k]}</p>
    <p className="m" style={{ margin: '4px 0 0' }}>Invites sent by WhatsApp and email.{s.input_due ? ` Private input due ${fd(s.input_due)}; reading ${fd(s.preread_date)}.` : ''}</p></div>
  const L: string[] = st.leaders
  const vote = (m: string, o: string) => s.votes.find((v: any) => v.member === m && v.date === o)?.answer
  const sc = (o: string) => L.reduce((a, m) => a + (({ Works: 2, Could: 1 } as any)[vote(m, o) || ''] || 0), 0)
  const voted = L.filter(m => s.options.every((o: string) => vote(m, o))).length
  const best = [...s.options].sort((a, b) => sc(b) - sc(a))[0]
  const dd = pick || best, Q: number = st.date_quorum || 3
  const slots = (a: string, b: string) => SLOTS.filter(t => t >= a && t <= b)
  const next = (a?: string) => a === 'Works' ? 'Could' : a === 'Could' ? "Can't" : 'Works'
  return <div className="card"><h3>Agree the date: {SN[k]}</h3>
    <p className="m">{TOPIC[k]}. Tap the buttons in your own row to mark each option Works, Could or Can't. Tap again to change.</p>
    {L.includes(st.me.name) && !s.options.every((o: string) => vote(st.me.name, o)) && <p className="tag warn" style={{ display: 'inline-block', margin: '0 0 8px' }}>Your vote is still needed: tap the buttons in the “{st.me.name}” row</p>}
    <div className="scroll"><table className="gw"><thead><tr><th>Leader</th>{s.options.map((o: string) => <th key={o}>{fd(o)}<div className="m" style={{ fontWeight: 400 }}>{ampm(W(o)[0])} to {ampm(W(o)[1])} Lagos{!sameAsLagos(o) && <><br />{ampm(lagosToMine(W(o)[0], o))} to {ampm(lagosToMine(W(o)[1], o))} your time</>}</div></th>)}</tr></thead>
      <tbody>{L.map(m => <tr key={m} className={m === st.me.name ? 'mine' : ''}><th>{m === st.me.name ? `${m} (you)` : m}</th>{s.options.map((o: string) => { const a = vote(m, o); return <td key={o}>
        <button className={`yn ${a === 'Works' ? 'y' : a === "Can't" ? 'n' : ''}`} disabled={m !== st.me.name || busy}
          onClick={() => act('api.sessions.vote', { session: k, option_date: o, answer: next(a) }, `Saved: ${next(a)} for ${fd(o)}.`)}>{a || (m === st.me.name ? 'Tap' : '—')}</button></td> })}</tr>)}
        <tr><th>Score</th>{s.options.map((o: string) => <td key={o}><b>{sc(o)}</b></td>)}</tr></tbody></table></div>
    <p className="m">{voted} of {L.length} have voted.{voted < Q ? ` The date can be locked once ${Q} have.` : ' Enough votes to lock the date.'}</p>
    {can.approver(st) && <div className="lockbox">
      <label>Date<select aria-label="Date" value={pick || best} onChange={e => { setPick(e.target.value); setT0(''); setT1('') }}>
        {s.options.map((o: string) => <option key={o} value={o}>{fd(o)} · score {sc(o)}</option>)}</select></label>
      <div className="row" style={{ gap: 6, alignItems: 'flex-end', flexWrap: 'wrap' }}>
        <label style={{ flex: 1 }}>From<select value={t0 || W(dd)[0]} onChange={e => setT0(e.target.value)}>{slots(W(dd)[0], W(dd)[1]).slice(0, -1).map(t => <option key={t} value={t}>{ampm(t)}</option>)}</select></label>
        <label style={{ flex: 1 }}>To<select value={t1 || W(dd)[1]} onChange={e => setT1(e.target.value)}>{slots(W(dd)[0], W(dd)[1]).slice(1).map(t => <option key={t} value={t}>{ampm(t)}</option>)}</select></label></div>
      <p className="m">{both(t0 || W(dd)[0], t1 || W(dd)[1], dd)}. Narrow the window you offered to the actual meeting time.</p>
      <div className="row" style={{ flexWrap: 'wrap' }}><button className="pri" disabled={voted < Q || busy || (t1 || W(dd)[1]) <= (t0 || W(dd)[0])} onClick={async () => {
        if (await act('api.sessions.confirm_date', { session: k, session_date: dd, start: t0 || W(dd)[0], end: t1 || W(dd)[1] })) notify(`${SN[k]} locked: ${fd(dd)}, ${ampm(t0 || W(dd)[0])} to ${ampm(t1 || W(dd)[1])} Lagos. Everyone has been told and invites sent.`)
      }}>Lock the date and tell everyone</button>
      <button className="lk" onClick={() => { setDs(s.options.slice(0, 2).map((o: string) => ({ date: o, start: W(o)[0], end: W(o)[1] })).concat(blank()).slice(0, 2)); setEdit(true) }}>Change the dates</button></div></div>}
  </div>
}
export { SN, pd }
