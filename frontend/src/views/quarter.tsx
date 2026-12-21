import { useEffect, useState } from 'react'
import { call } from '../api'
import { useApp } from '../ctx'
import { both } from '../times'
import { fd } from '../util'
import { CallPanel } from './call'
import { PollCard } from './journey'
import { IssueList } from './meeting'
import { Pack } from './meetings'
import { MeetingRecorder } from './voice'

/* The quarterly review (EOS Quarterly Pulse): one working day every 90 days. Score the quarter, decide the unfinished,
   check the vision still holds, set next quarter's priorities, solve the big problems, then tell the team. */

const PARTS = ['Check-in', 'Score the quarter', 'Unfinished priorities', 'Vision and plan', "Next quarter's priorities", 'Solve the big problems', 'Conclude']

export function Quarter() {
  const { st, toast, refresh } = useApp()
  const [o, setO] = useState<any>(null), [part, setPart] = useState(0)
  const load = () => call('api.quarter.overview').then(setO).catch((e: any) => toast(e.message, 'Quarterly review', true))
  useEffect(() => { load() }, [])  // eslint-disable-line react-hooks/exhaustive-deps
  if (!st.me.leader) return <><h2>Quarterly review</h2><p className="sub">The leadership team's day every 90 days. You get the summary and the new 90-day priorities.</p></>
  if (!o) return <p className="m">Loading…</p>
  const run = async (m: string, a: any, ok?: string) => { try { await call(m, a); if (ok) toast(ok); await load(); refresh() } catch (e: any) { toast(e.message, 'Quarterly review', true) } }

  const head = <><h2>Quarterly review</h2>
    <p className="sub">One day every 90 days: score {o.quarter}, check the vision still holds, set the next 90-day priorities and solve the big problems.</p></>
  if (!o.key) return <>{head}
    <div className="card"><h3>No quarterly review planned yet</h3>
      <p className="m">It is planned by itself 3 weeks before {o.quarter} ends{o.quarter_end ? ` (${fd(o.quarter_end)})` : ''}.</p>
      {o.can_plan && <button className="pri" onClick={() => run('api.quarter.plan', {}, 'Planned. Offer 2 dates next.')}>Plan it now</button>}</div>
    <Past o={o} /></>

  const s = st.sessions.find((x: any) => x.key === o.key)
  const target = `session:${o.key}`
  const today = new Date().toISOString().slice(0, 10)
  const onDay = o.date && o.date <= today
  return <>{head}
    {s && !s.date && <PollCard k={o.key} />}
    {o.date && <div className="card"><div className="hd"><h3 style={{ margin: 0 }}>Quarterly review: {fd(o.date)}</h3><span className="tag ok">Booked</span></div>
      <p className="m">{both(o.start, o.end, o.date)} · plans {o.next}</p>
      <Pack target={target} /></div>}

    {o.date && !onDay && <MyScores o={o} run={run} me={st.me.name} />}

    {onDay && <>
      <CallPanel target={target} label="the quarterly review" />
      <MeetingRecorder target={target} label="the quarterly review in the room" quiet />
      <div className="card">
        <div className="row" style={{ flexWrap: 'wrap', gap: 6 }}>{PARTS.map((p, i) => <button key={p} className={i === part ? 'pri' : ''} onClick={() => setPart(i)}>{i + 1}. {p}</button>)}</div>
        {o.ready.length > 0 && part > 0 && <p className="m" style={{ marginTop: 10 }}>Still to do: {o.ready.join(' · ')}</p>}
      </div>
      <div className="card">
        {part === 0 && <><h3>Check-in</h3><p className="m">Each person, in turn:</p>
          <ul><li>Best personal and business news from the last 90 days</li><li>What is working at Gassit, and what is not</li><li>What you expect from today</li></ul>
          <p className="m">Write down what isn't working; those become problems to solve this afternoon.</p></>}
        {part === 1 && <Score o={o} run={run} />}
        {part === 2 && <Unfinished o={o} run={run} />}
        {part === 3 && <Vision o={o} run={run} />}
        {part === 4 && <NextRocks o={o} run={run} st={st} />}
        {part === 5 && <><h3>Solve the big problems</h3><p className="sub">Start with anything raised today and anything that keeps coming back. Pick the top 3, work them in order: spot the real problem, discuss it once, solve it with an owner.</p><IssueList ids /></>}
        {part === 6 && <Conclude o={o} run={run} st={st} onClosed={() => { load(); refresh() }} />}
        <div className="row" style={{ marginTop: 14 }}>{part > 0 && <button className="lk" onClick={() => setPart(part - 1)}>Back</button>}
          {part < 6 && <button onClick={() => setPart(part + 1)}>Next: {PARTS[part + 1]}</button>}</div>
      </div></>}
    <Past o={o} />
  </>
}

function DoneBtns({ r, onSet }: { r: any; onSet: (s: string) => void }) {
  return <div className="seg">{['Done', 'Not done'].map(k => <button key={k} className={r.status === k ? 'on' : ''} onClick={() => onSet(k)}>{k}</button>)}</div>
}

function MyScores({ o, run, me }: { o: any; run: any; me: string }) {
  const mine = o.rocks.filter((r: any) => r.owner_member === me)
  if (!mine.length) return null
  return <div className="card"><h3>Before the day: your priorities</h3>
    <p className="m">Call each one done or not done. No “nearly”: done means finished as written.</p>
    <ul className="lst">{mine.map((r: any) => <li key={r.name}><div className="hd"><div className="t">{r.title}</div>
      <DoneBtns r={r} onSet={s => run('api.quarter.score', { key: o.key, rock: r.name, status: s })} /></div></li>)}</ul></div>
}

function Score({ o, run }: { o: any; run: any }) {
  const ok = o.rate !== null && o.rate >= o.target
  return <><h3>Score the quarter</h3>
    <div className="kpis"><div><b className={o.rate === null ? '' : ok ? 'ok' : 'ov'}>{o.rate === null ? '—' : o.rate + '%'}</b><span>done (target {o.target}%)</span></div>
      <div><b>{o.scored} of {o.total}</b><span>called</span></div></div>
    <p className="m">Look at the weekly numbers for the quarter first (<a href="#scorecard">Weekly numbers</a>), then call every priority done or not done.</p>
    {['Company', 'Individual'].map(t => <div key={t}><h4>{t === 'Company' ? 'Company priorities' : "Each leader's own"}</h4>
      <ul className="lst">{o.rocks.filter((r: any) => r.rock_type === t).map((r: any) => <li key={r.name}><div className="hd"><div><div className="t">{r.title}</div><div className="m">{r.owner_member}</div></div>
        <DoneBtns r={r} onSet={s => run('api.quarter.score', { key: o.key, rock: r.name, status: s })} /></div></li>)}</ul></div>)}</>
}

function Unfinished({ o, run }: { o: any; run: any }) {
  const nd = o.rocks.filter((r: any) => r.status === 'Not done')
  const C: [string, string][] = [['carry', 'Carry into ' + o.next], ['issue', 'Problems list'], ['drop', 'Drop it']]
  return <><h3>Unfinished priorities</h3>
    <p className="m">For each: is it still worth doing next quarter (carry it), is something in the way that needs solving (problems list), or does it no longer matter (drop it)?</p>
    {!nd.length ? <p className="m">Nothing unfinished.</p> : <ul className="lst">{nd.map((r: any) => <li key={r.name}><div className="t">{r.title}</div><div className="m">{r.owner_member}</div>
      <div className="seg" style={{ marginTop: 8 }}>{C.map(([k, l]) => <button key={k} className={o.state.carry[r.name] === k ? 'on' : ''} onClick={() => run('api.quarter.decide', { key: o.key, rock: r.name, choice: k })}>{l}</button>)}</div></li>)}</ul>}</>
}

function Vision({ o, run }: { o: any; run: any }) {
  const [note, setNote] = useState<Record<string, string>>({}), [open, setOpen] = useState('')
  return <><h3>Vision and plan: still true?</h3>
    <p className="m">Read each part aloud. Still true, or does it need a change? A change goes on the problems list to solve today.</p>
    <ul className="lst">{o.vto.map((p: any) => { const v = o.state.vto[p.key]; return <li key={p.key}>
      <div className="hd"><div className="t">{p.label}</div>{v && <span className={'tag ' + (v.verdict === 'ok' ? 'ok' : 'warn')}>{v.verdict === 'ok' ? 'Still true' : 'Change needed'}</span>}</div>
      <pre className="m" style={{ whiteSpace: 'pre-wrap', fontFamily: 'inherit', margin: '6px 0' }}>{p.text}</pre>
      {v?.note && <p className="m">Change: {v.note}</p>}
      <div className="row"><button onClick={() => run('api.quarter.review_vto', { key: o.key, part: p.key, verdict: 'ok' })}>Still true</button>
        <button className="lk" onClick={() => setOpen(open === p.key ? '' : p.key)}>Needs a change</button></div>
      {open === p.key && <div className="row"><input value={note[p.key] || ''} maxLength={300} placeholder="What needs to change?" onChange={e => setNote({ ...note, [p.key]: e.target.value })} />
        <button disabled={(note[p.key] || '').trim().length < 5} onClick={async () => { await run('api.quarter.review_vto', { key: o.key, part: p.key, verdict: 'change', note: note[p.key] }, 'Added to the problems list.'); setOpen('') }}>Add</button></div>}
    </li> })}</ul></>
}

function NextRocks({ o, run, st }: { o: any; run: any; st: any }) {
  const [t, setT] = useState(''), [ow, setOw] = useState(''), [ty, setTy] = useState('Company'), [d, setD] = useState('')
  const carried = o.rocks.filter((r: any) => r.status === 'Not done' && o.state.carry[r.name] === 'carry')
  const nc = o.next_rocks.filter((r: any) => r.rock_type === 'Company').length + carried.filter((r: any) => r.rock_type === 'Company').length
  const people: string[] = st.leaders
  return <><h3>90-day priorities for {o.next}</h3>
    <p className="m">Brainstorm everything that could be done next quarter, keep the few that matter most. Company: 3 to 7, each owned by one leader. Then each leader sets 1 to 3 of their own. Write each so anyone can tell at quarter end whether it is done.</p>
    <p className={'tag ' + (nc >= 3 && nc <= 7 ? 'ok' : 'warn')} style={{ display: 'inline-block' }}>{nc} company priorities (3 to 7)</p>
    {carried.length > 0 && <><h4>Carried over</h4><ul className="lst">{carried.map((r: any) => <li key={r.name}><span className="t">{r.title}</span> <span className="m">· {r.owner_member} · {r.rock_type === 'Company' ? 'company' : 'own'}</span></li>)}</ul></>}
    <ul className="lst">{o.next_rocks.map((r: any) => <li key={r.name}><div className="hd"><div><div className="t">{r.title}</div>
      <div className="m">{r.owner_member} · {r.rock_type === 'Company' ? 'company' : 'own'} · due {fd(r.due_date)}</div></div>
      <button className="lk" onClick={() => run('api.quarter.delete_rock', { key: o.key, rock: r.name })}>Remove</button></div></li>)}</ul>
    <div className="mt">
      <label>Priority<input value={t} maxLength={140} placeholder="e.g. Open the Ajah hub and deliver 20 t in its first month" onChange={e => setT(e.target.value)} /></label>
      <div className="two"><label>Type<select value={ty} onChange={e => setTy(e.target.value)}><option>Company</option><option value="Individual">A leader's own</option></select></label>
        <label>Owner<select value={ow} onChange={e => setOw(e.target.value)}><option value="">Choose</option>{people.map((x: string) => <option key={x}>{x}</option>)}</select></label></div>
      <label>Due <span className="m">(blank = end of {o.next})</span><input type="date" value={d} onChange={e => setD(e.target.value)} /></label>
      <button className="pri" disabled={t.trim().length < 5 || !ow} onClick={async () => { await run('api.quarter.add_rock', { key: o.key, title: t, owner: ow, rock_type: ty, due_date: d || null }); setT(''); setD('') }}>Add</button>
    </div></>
}

function Conclude({ o, run, st, onClosed }: { o: any; run: any; st: any; onClosed: () => void }) {
  const [rt, setRt] = useState<Record<string, string>>({}), [why, setWhy] = useState<Record<string, string>>({})
  const [msgs, setMsgs] = useState<string[]>(['']), [noMsg, setNoMsg] = useState(false), [done, setDone] = useState('')
  const { toast } = useApp()
  if (done) return <><h3>Quarterly review closed</h3><p className="m">{o.next} has started: the weekly meeting now tracks the new priorities. The summary went to every leader by email.</p><textarea readOnly value={done} style={{ minHeight: 300 }} /></>
  const low = st.leaders.filter((a: string) => rt[a] && +rt[a] < 8)
  const ok = !o.ready.length && st.leaders.some((a: string) => rt[a]) && low.every((a: string) => (why[a] || '').trim()) && (noMsg || msgs.some(x => x.trim()))
  return <><h3>Conclude</h3>
    {o.ready.length > 0 && <p className="tag warn" style={{ display: 'inline-block' }}>Before closing: {o.ready.join(' · ')}</p>}
    <p className="m" style={{ margin: '12px 0 4px' }}>1. What do we tell the rest of the team? Each leader passes these on within 24 hours.</p>
    {msgs.map((x, i) => <div className="row" key={i}><input value={x} maxLength={200} onChange={e => { const y = [...msgs]; y[i] = e.target.value; setMsgs(y) }} /></div>)}
    <div className="row"><button className="lk" onClick={() => setMsgs([...msgs, ''])}>Add another message</button>
      <label className="ck"><input type="checkbox" checked={noMsg} onChange={e => setNoMsg(e.target.checked)} /><span>Nothing to pass on</span></label></div>
    <p className="m" style={{ margin: '16px 0 4px' }}>2. Did the day meet your expectations? Rate it 1 to 10. Below 8? Say why.</p>
    <div className="rt">{st.leaders.map((a: string) => <label key={a}>{a}<input type="number" min={1} max={10} inputMode="numeric" value={rt[a] || ''} onChange={e => setRt({ ...rt, [a]: e.target.value })} /></label>)}</div>
    {low.map((a: string) => <label key={a}>Why {rt[a]}, {a}?<input value={why[a] || ''} maxLength={200} onChange={e => setWhy({ ...why, [a]: e.target.value })} /></label>)}
    <button className="pri" disabled={!ok} onClick={async () => {
      try { const s = await call('api.quarter.close', { key: o.key, ratings: rt, reasons: why, messages: msgs.filter(x => x.trim()), no_messages: noMsg ? 1 : 0 }); setDone(String(s)); toast('Closed. The new quarter has started.'); onClosed() }
      catch (e: any) { toast(e.message, 'Quarterly review', true) }
    }}>Close the day, start {o.next} and send the summary</button></>
}

function Past({ o }: { o: any }) {
  if (!o.past?.length) return null
  return <div className="card"><h3>Past quarterly reviews</h3>{o.past.map((p: any) => <details key={p.key}><summary>{fd(p.date)}</summary>
    <pre className="m" style={{ whiteSpace: 'pre-wrap', fontFamily: 'inherit' }}>{p.summary}</pre></details>)}</div>
}
