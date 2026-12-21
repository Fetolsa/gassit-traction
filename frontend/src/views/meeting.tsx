import { useEffect, useRef, useState } from 'react'
import { call } from '../api'
import { can, useApp } from '../ctx'
import { fd, fmt, goalText, mmss, status } from '../util'
import { ampm, mine } from '../times'
import { MeetingRecorder } from './voice'
import { CallPanel } from './call'
import { Opts, ScopeTog, StepBox } from './common'
import { lastWeek } from './journey'

const SEG: [string, number][] = [['Segue', 5], ['Weekly numbers', 5], ['Priorities review', 5], ['Headlines', 5], ['7-day action list', 5], ['spot, discuss, solve', 60], ['Conclude', 5]]

/* ---------------- Issues ---------------- */
export function IssueList({ ids, meeting }: { ids?: boolean; meeting?: string }) {
  const { st, act, scope } = useApp()
  const [t, setT] = useState(''), [o, setO] = useState(st.me.name)
  const [sol, setSol] = useState<string | null>(null), [todo, setTodo] = useState(''), [to, setTo] = useState('')
  const me = st.me.name
  const open = (st.issues || []).filter((x: any) => x.status === 'Open' && (ids || scope === 'all' || x.owner_member === me || x.raised_by === me))
  const closed = (st.issues || []).filter((x: any) => x.status !== 'Open')
  const people = st.team.filter((x: any) => !['Deactivated', 'Held until roll-out'].includes(x.status)).map((x: any) => x.name)
  return <>
    <div className="add"><input placeholder="Raise an issue" aria-label="New issue" value={t} onChange={e => setT(e.target.value)} />
      <select aria-label="Owner" value={o} onChange={e => setO(e.target.value)}><Opts list={people} /></select>
      <button className="pri" disabled={!t.trim()} onClick={async () => { if (await act('api.tools.add_issue', { title: t, owner_member: o }, 'Issue added.')) setT('') }}>Add</button></div>
    <ul className="lst">{open.length ? open.map((x: any) => <li key={x.name} className={x.top_three ? 'top3' : ''}>
      <div className="t">{x.title}</div><div className="m">{x.owner_member} owns · raised by {x.raised_by} <span className="tag">{x.source}</span></div>
      {can.leader(st) && <div className="row" style={{ marginTop: 10 }}>
        <button className="tp" onClick={() => act('api.tools.set_top_three', { issue: x.name, value: x.top_three ? 0 : 1 })}>{x.top_three ? 'Top 3' : 'Make top 3'}</button>
        <button onClick={() => { setSol(x.name); setTodo('Follow up: ' + x.title); setTo(x.owner_member) }}>Solve</button>
        <button onClick={() => act('api.tools.drop_issue', { issue: x.name })}>Drop</button></div>}
      {sol === x.name && <div className="card fm" style={{ margin: '12px 0 0', background: 'var(--pn2)' }}><h3>Solved: what happens next?</h3>
        <label>7-day action<input value={todo} onChange={e => setTodo(e.target.value)} /></label>
        <div className="two"><label>Owner<select value={to} onChange={e => setTo(e.target.value)}><Opts list={people} /></select></label><label>Due<input value="In 7 days" readOnly /></label></div>
        <div className="row"><button className="pri" onClick={async () => { if (await act('api.tools.solve_issue', { issue: x.name, todo_title: todo, todo_owner: to, meeting }, `Solved. 7-day action added for ${to}.`)) setSol(null) }}>Add 7-day action and mark solved</button>
          <button onClick={() => setSol(null)}>Cancel</button></div></div>}
    </li>) : <li className="m">No open issues.</li>}</ul>
    {closed.length > 0 && <p className="m" style={{ marginTop: 14 }}>{closed.filter((x: any) => x.status === 'Solved').length} solved, {closed.filter((x: any) => x.status === 'Dropped').length} dropped.</p>}
  </>
}

export function Issues() {
  return <><div className="row sp"><h2>Problems to solve</h2><ScopeTog /></div>
    <p className="sub">Anything in the way. The leadership team works the top 3 in the weekly meeting by spotting, discussing and solving them.</p><IssueList /></>
}

/* ---------------- To-dos ---------------- */
const rate = (t: any[]) => t.length ? Math.round(t.filter(d => d.status === 'Done').length / t.length * 100) : 0
export function TodoRow({ d }: { d: any }) {
  const { act } = useApp()
  const set = (s: string) => act('api.tools.set_todo_status', { todo: d.name, status: d.status === s ? 'Open' : s })
  return <li className={d.status === 'Done' ? 'done' : ''}><div className="hd"><div><div className="t">{d.title}</div>
    <div className="m">{d.owner_member} · due {fd(d.due_date)}{d.status === 'Not done' && <> · <span className="ov">not done</span></>}</div></div>
    <div className="seg"><button className={d.status === 'Done' ? 'on' : ''} onClick={() => set('Done')}>Done</button><button className={d.status === 'Not done' ? 'on' : ''} onClick={() => set('Not done')}>Not done</button></div></div></li>
}
export function Todos() {
  const { st, scope } = useApp()
  const L = (st.todos || []).filter((d: any) => scope === 'all' || d.owner_member === st.me.name)
  return <><div className="row sp"><h2>7-day actions</h2><ScopeTog /></div><p className="sub">Seven-day actions from the weekly meeting. Target: 90% done each week.</p>
    <div className="kpis"><div><b>{rate(st.todos || [])}%</b><span>done</span></div><div><b>{(st.todos || []).filter((d: any) => d.status === 'Open').length}</b><span>open</span></div></div>
    <ul className="lst">{L.length ? L.map((d: any) => <TodoRow key={d.name} d={d} />) : <li className="m">No 7-day actions yet. They come from solving issues in the weekly meeting.</li>}</ul></>
}

/* ---------------- L10 ---------------- */
export function L10() {
  const { st, act, notify, busy } = useApp()
  const l = st.l10, m = st.meeting
  const setup = !!(l.day && l.time && l.facilitator && l.ids)
  const [seg, setSeg] = useState<number>(m?.segment || 0)
  const [sec, setSec] = useState<number[]>(m?.seconds?.length === 7 ? m.seconds : [0, 0, 0, 0, 0, 0, 0])
  const [run, setRun] = useState(false)
  const [rt, setRt] = useState<Record<string, string>>({})
  const [why, setWhy] = useState<Record<string, string>>({})
  const [msgs, setMsgs] = useState<string[]>(['']), [noMsg, setNoMsg] = useState(false)
  const [hl, setHl] = useState(''), [hk, setHk] = useState('Customer')
  const [summary, setSummary] = useState('')
  const saved = useRef(0)
  useEffect(() => { if (m) { setSeg(m.segment || 0); if (m.seconds?.length === 7) setSec(m.seconds) } }, [m?.name])  // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (!run) return
    const t = window.setInterval(() => setSec(s => { const x = [...s]; x[seg] += 1; return x }), 1000)
    return () => clearInterval(t)
  }, [run, seg])
  useEffect(() => {
    if (!m) return
    const now = Date.now()
    if (now - saved.current > 15000) { saved.current = now; call('api.tools.save_meeting_clock', { meeting: m.name, segment: seg, seconds: sec }).catch(() => {}) }
  }, [seg, Math.floor(sec.reduce((a, b) => a + b, 0) / 15)])  // eslint-disable-line react-hooks/exhaustive-deps

  if (!st.me.leader) return <><h2>weekly meeting</h2><p className="sub">The weekly meeting is for the leadership team. Department weekly meetings follow at roll-out. Raise anything for the meeting as an issue.</p></>
  const tms = ['07:00', '08:00', '09:00', '10:00', '11:00', '12:00', '13:00', '14:00', '15:00', '16:00']
  const lw = lastWeek(), ms = st.measurables || []
  const tot = sec.reduce((a, b) => a + b, 0), [nm, mins] = SEG[seg]
  const setupCard = <div className="card fm"><h3>Meeting set-up</h3>
    <div className="two"><label>Day<select value={l.day || ''} onChange={e => act('api.tools.save_l10_settings', { day: e.target.value })}><Opts list={['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday']} blank="Choose" /></select></label>
      <label>Time (Lagos)<select value={l.time || ''} onChange={e => act('api.tools.save_l10_settings', { time: e.target.value })}><Opts list={tms} blank="Choose" /></select></label></div>
    {l.time && mine(l.time, '') && <p className="m" style={{ margin: '-4px 0 12px' }}>That is {mine(l.time, '')}.</p>}
    <label>Facilitator<select value={l.facilitator || ''} onChange={e => act('api.tools.save_l10_settings', { facilitator: e.target.value })}><Opts list={st.leaders} blank="Choose" /></select></label>
    <label className="ck" style={{ color: 'var(--ink)' }}><input type="checkbox" checked={!!l.ids} onChange={e => act('api.tools.save_l10_settings', { ids: e.target.checked ? 1 : 0 })} />
      <span>We walked through how we solve problems: spot the real issue, discuss it once, solve it with a 7-day action.</span></label></div>

  let body: JSX.Element | null = null
  if (summary) body = <><h3>Meeting closed</h3><p className="m">Summary sent to the leadership team by WhatsApp and email.</p><textarea readOnly value={summary} /></>
  else if (m) {
    if (seg === 0 || seg === 3) {
      const kind = seg === 0 ? 'Good news' : null
      const list = m.headlines.filter((h: any) => kind ? h.kind === kind : h.kind !== 'Good news')
      body = <><h3>{seg === 0 ? 'Segue: good news, personal and business' : 'Customer and employee headlines'}</h3>
        <ul className="lst">{list.length ? list.map((h: any, i: number) => <li key={i}>{!kind && <span className="tag">{h.kind}</span>} <span className="t">{h.text}</span> <span className="m">· {h.by}</span></li>)
          : <li className="m">{seg === 0 ? 'Each person shares one personal and one business good news.' : 'No headlines yet.'}</li>}</ul>
        <div className="add" style={{ marginTop: 12 }}><input placeholder={kind || 'Headline'} value={hl} onChange={e => setHl(e.target.value)} aria-label="Headline" />
          {!kind ? <select value={hk} onChange={e => setHk(e.target.value)} aria-label="Type"><option>Customer</option><option>Employee</option></select> : <span />}
          <button disabled={!hl.trim()} onClick={async () => { if (await act('api.tools.add_headline', { meeting: m.name, kind: kind || hk, text: hl })) setHl('') }}>Add</button></div></>
    }
    if (seg === 1) {
      if (st.step < 5) body = <><h3>Weekly numbers</h3><p className="m">The weekly numbers are set up at step 4 and tracked from sign-off. Until then, skip this section.</p></>
      else {
        const v = (x: any) => x.entries.find((e: any) => e.week_start === lw)?.value
        const red = ms.filter((x: any) => status(x, v(x)) === 'r'), miss = ms.filter((x: any) => x.ready && (v(x) === undefined || v(x) === null))
        body = <><h3>{red.length} off goal, {miss.length} missing</h3><p className="sub">On track or off track only. Drop anything off track to the list of problems.</p>
          <ul className="lst">{[...red, ...miss].map((x: any) => <li key={x.name}><div className="hd"><div><div className="t">{x.title}</div>
            <div className="m">{x.owner_member} · {v(x) === undefined || v(x) === null ? <span className="ov">missing</span> : `${fmt(x, v(x))} vs ${goalText(x)}`}</div></div>
            <button onClick={() => act('api.tools.measurable_to_issue', { measurable: x.name }, 'Added to the list of problems.')}>Drop to issues</button></div></li>)}</ul></>
      }
    }
    if (seg === 2) body = <><h3>Priorities review: on track or off track</h3><ul className="lst">{(st.rocks || []).map((r: any) => <li key={r.name}>
      <div className="t">{r.title}</div><div className="m">{r.owner_member}</div>
      <div className="row" style={{ marginTop: 8 }}><div className="seg">{['On track', 'Off track'].map(k => <button key={k} className={r.status === k ? 'on' : ''} onClick={() => act('api.tools.set_rock_status', { rock: r.name, status: k })}>{k}</button>)}</div>
        {r.status === 'Off track' && !r.raised_as_issue && <button onClick={() => act('api.tools.rock_to_issue', { rock: r.name }, 'Added to the list of problems.')}>Drop to issues</button>}</div></li>)}</ul></>
    if (seg === 4) {
      const wk = new Date(Date.now() - 8 * 86400000).toISOString().slice(0, 10)
      const L = (st.todos || []).filter((d: any) => d.from_meeting !== m.name && (d.status === 'Open' || d.due_date >= wk))
      body = <><h3>7-day action list: {rate(L)}% done</h3><ul className="lst">{L.length ? L.map((d: any) => <TodoRow key={d.name} d={d} />) : <li className="m">No 7-day actions from last week.</li>}</ul></>
    }
    if (seg === 5) body = <><h3>Spot it, discuss it, solve it</h3><p className="sub">Pick the top 3 and work them in order. Each solved issue leaves a 7-day action.</p><IssueList ids meeting={m.name} /></>
    if (seg === 6) {
      const low = st.leaders.filter((a: string) => rt[a] && +rt[a] < 8)
      const ok = st.leaders.some((a: string) => rt[a]) && low.every((a: string) => (why[a] || '').trim()) && (noMsg || msgs.some(x => x.trim()))
      body = <><h3>Conclude</h3>
      <p className="m" style={{ margin: '0 0 4px' }}>1. Repeat back the new 7-day actions, owner by owner</p>
      <ul className="lst">{(st.todos || []).filter((d: any) => d.from_meeting === m.name).map((d: any) =>
        <li key={d.name}><span className="t">{d.title}</span> <span className="m">· {d.owner_member} · due {fd(d.due_date)}</span></li>)}</ul>
      <p className="m" style={{ margin: '16px 0 4px' }}>2. What do we tell the rest of the team? Each leader passes these on within 24 hours.</p>
      {msgs.map((x, i) => <div className="row" key={i}><input value={x} maxLength={200} placeholder="e.g. Ipaja hub opens on Saturdays from next week" onChange={e => { const y = [...msgs]; y[i] = e.target.value; setMsgs(y) }} /></div>)}
      <div className="row"><button className="lk" onClick={() => setMsgs([...msgs, ''])}>Add another message</button>
        <label className="ck"><input type="checkbox" checked={noMsg} onChange={e => setNoMsg(e.target.checked)} /><span>Nothing to pass on this week</span></label></div>
      <p className="m" style={{ margin: '16px 0 4px' }}>3. Rate the meeting, 1 to 10. Below 8? Say why, so the next one is better.</p>
      <div className="rt">{st.leaders.map((a: string) => <label key={a}>{a}<input type="number" min={1} max={10} inputMode="numeric" value={rt[a] || ''} onChange={e => setRt({ ...rt, [a]: e.target.value })} /></label>)}</div>
      {low.map((a: string) => <label key={a}>Why {rt[a]}, {a}?<input value={why[a] || ''} maxLength={200} onChange={e => setWhy({ ...why, [a]: e.target.value })} /></label>)}
      <button className="pri" disabled={busy || !ok} onClick={async () => {
        const r = await act('api.tools.close_meeting', { meeting: m.name, ratings: rt, reasons: why, messages: msgs.filter(x => x.trim()), no_messages: noMsg ? 1 : 0 })
        if (r) { setRun(false); setSummary(String(r)); notify('Weekly meeting closed. Summary sent.') }
      }}>Close meeting and send summary</button></>
    }
  }

  return <>
    <h2>weekly meeting</h2>
    <p className="sub">{setup ? `Every ${l.day} at ${ampm(l.time)} Lagos time${mine(l.time, '') ? ` (${mine(l.time, '')})` : ''} · facilitator ${l.facilitator} · ${st.meetings_held.length} held` : 'Set the meeting up, then hold the first one.'}</p>
    <StepBox step={3} />{st.step === 7 && <StepBox step={7} />}
    {(st.step === 3 || !setup) && setupCard}
    {st.step === 7 && <div className="card"><h3>The 90-day world</h3><div className="row">
      <button className={l.quarterly_held ? '' : 'pri'} disabled={!!l.quarterly_held} onClick={() => act('api.tools.mark_quarterly_held', {}, 'Quarterly review recorded.')}>{l.quarterly_held ? 'Quarterly review held' : 'Mark the quarterly review held'}</button></div></div>}
    {setup && !m && !summary && <button className="pri big" disabled={busy} onClick={() => act('api.tools.start_meeting')}>Start {st.meetings_held.length ? "this week's" : 'the first'} Weekly meeting</button>}
    {setup && (m || summary) && <div className="l10">
      <div><div className="row sp"><div><div className={'clock' + (sec[seg] > mins * 60 ? ' ov' : '')}>{mmss(sec[seg])}</div>
        <p className="m" style={{ margin: '4px 0 0' }}>{nm} · {mins} min · total {mmss(tot)} of 90:00</p></div>
        <div className="row"><button className="pri" disabled={!!summary} onClick={() => setRun(!run)}>{run ? 'Pause' : 'Start'}</button>
          <button disabled={seg === 6 || !!summary} onClick={() => setSeg(seg + 1)}>Next</button></div></div>
        <ul className="ag" style={{ marginTop: 12 }}>{SEG.map(([n, mm], i) => <li key={n}><button className={i === seg ? 'on' : ''} onClick={() => setSeg(i)}>
          <span>{n}</span><span className={sec[i] > mm * 60 ? 'ov' : ''}>{mmss(sec[i])} / {mm}:00</span></button></li>)}</ul></div>
      <div>{body}</div>
    </div>}
    {setup && m ? <CallPanel target={`l10:${m.name}`} label="this week's meeting" /> : null}
    {setup && (m || st.meetings_held?.length) ? <MeetingRecorder target={`l10:${m ? m.name : st.meetings_held[0].name}`} label={m ? "this week's meeting" : 'the last meeting'} /> : null}
  </>
}
