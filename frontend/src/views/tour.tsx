import { useEffect, useState } from 'react'
import { call } from '../api'
import { useApp } from '../ctx'
import { fd } from '../util'
import { Wordmark } from './common'

/* The welcome tour: what The Gassit Way is, the road ahead, what it asks of you, your role, and "I'm in". */
export const openTour = () => dispatchEvent(new Event('gw-tour'))

const SIX: [string, string][] = [
  ['Vision', 'Everyone sees where Gassit is going and how we will get there, written on two pages.'],
  ['People', 'The right people in the right seats: people who share our values, in roles they get, want and can do.'],
  ['Data', 'A handful of weekly numbers that tell us, early, whether we are on track.'],
  ['Issues', 'We name problems openly and solve them for good, instead of living with them.'],
  ['Process', 'The few core ways we work, written down simply and followed by everyone.'],
  ['Traction', 'Discipline and accountability: 90-day priorities and one focused meeting every week.'],
]

export function Tour() {
  const { st, refresh, toast } = useApp()
  const auto = !st.me.tour_seen && !st.me.is_administrator
  const [open, setOpen] = useState(auto), [p, setP] = useState(0), [busy, setBusy] = useState(false)
  useEffect(() => { const h = () => { setP(0); setOpen(true) }; addEventListener('gw-tour', h); return () => removeEventListener('gw-tour', h) }, [])
  if (!open) return null
  const role = st.me.role as string, board = role === 'Board', member = role === 'Member'
  const ses = (k: string) => st.sessions?.find((x: any) => x.key === k)
  const when = (k: string, approx: string) => { const s = ses(k); return s?.date ? fd(s.date) : approx }
  const close = async (commit: boolean) => {
    setBusy(true)
    try { await call('api.team.tour_done', { commit: commit ? 1 : 0 }); await refresh(); if (commit) toast("You're in. Welcome to The Gassit Way.") }
    catch (e: any) { toast(e.message, 'Not saved', true) } finally { setBusy(false); setOpen(false) }
  }
  const pages: { t: string; body: JSX.Element }[] = [
    { t: 'Welcome to The Gassit Way', body: <>
      <p>This is how Gassit will run: one plan everyone can see, a few numbers we all watch, and problems solved quickly and honestly.</p>
      <p className="m">It is built on EOS, the Entrepreneurial Operating System from the book <i>Traction</i> by Gino Wickman. EOS strengthens six parts of a business:</p>
      <div className="six">{SIX.map(([h, d]) => <div key={h}><b>{h}</b><span>{d}</span></div>)}</div></> },
    { t: 'The road ahead', body: <>
      <p>We build it step by step. Each step must be finished and signed off before the next one opens, so nothing is skipped.</p>
      <ol className="road">
        <li><b>Now</b><span>Everyone joins the app, says “I'm in”, and agrees the Focus Day date and facilitator.</span></li>
        <li><b>Focus Day · {when('fd', 'date to be agreed')}</b><span>We agree the structure and seats (the Accountability Chart), our first 90-day priorities (Rocks), the weekly meeting, and our Scorecard.</span></li>
        <li><b>From the first Monday after</b><span>The weekly L10 meeting starts: 90 minutes, same day, same time, every week.</span></li>
        <li><b>Vision Building Day 1 · {when('v5', 'about a month after the Focus Day')}</b><span>Core values, core focus, 10-year target and marketing strategy.</span></li>
        <li><b>Vision Building Day 2 · {when('v6', 'about a month later')}</b><span>The 3-year picture, the 1-year plan and the quarter's Rocks.</span></li>
        <li><b>Every 90 days</b><span>A quarterly session: review the quarter, set new Rocks. Then, once the leadership team runs it well, everyone at Gassit joins.</span></li>
      </ol></> },
    { t: board ? 'Your part as Board' : 'What it asks of you', body: board ? <>
      <p>You will see everything the leadership team builds: the vision, the Accountability Chart, Rocks, the Scorecard and the issues list.</p>
      <ul className="ask"><li>You receive the weekly meeting summary and the quarterly review.</li>
        <li>You are not on the leadership team, so there are no votes, Rocks or sign-offs for you.</li>
        <li>If you see something, raise it as an issue: that is how it gets solved.</li></ul></> : <>
      <ul className="ask">
        {member ? <>
          <li><b>Every week:</b> enter your number by the deadline, finish your to-dos within 7 days, and join your team's weekly meeting.</li>
          <li><b>Every 90 days:</b> own any Rocks you are given and report them on track or off track each week.</li></> : <>
          <li><b>Time:</b> one full day for each of the next three sessions, about a month apart; 90 minutes every week for the L10; one day every quarter.</li>
          <li><b>Preparation:</b> before each session you give your views privately in the app. Nobody sees anyone's answers until everyone has submitted.</li>
          <li><b>Every week:</b> your Scorecard numbers on time, your Rocks reported on or off track, your to-dos done within 7 days.</li></>}
        <li><b>How we behave:</b> open and honest, even when it is uncomfortable. Bad news early is good news.</li>
        <li><b>Decisions:</b> we argue in the room, then we leave as one. Once agreed, we all support it.</li>
        <li><b>On time:</b> meetings start and end on time, with phones away.</li>
      </ul></> },
    { t: 'Your role', body: <>
      <p className="big1">{st.me.name}{st.me.seat ? <> · <span style={{ color: 'var(--sky)' }}>{st.me.seat}</span></> : ''}</p>
      {board ? <p>You join as a member of the Board.</p> : member ? <>
        <p>Your role today stays as it is. Your seat, your number and your Rocks are shown here as the leadership team agrees them.</p></> : <>
        <p>You are on the leadership team. Your role today stays as it is until the Focus Day.</p>
        <p>On the Focus Day we agree the Accountability Chart together: <b>structure first, then names</b>. We decide the seats Gassit needs, then put the right person in each, checking each one <i>gets it, wants it and has the capacity</i> for it. Your seat may stay the same or change; that is decided together, not before.</p>
        <p className="m">Lami's staff roles document is on the Focus Day card as pre-reading.</p></>}
      </> },
    { t: board ? 'Ready' : "Are you in?", body: board ? <><p>That is it. Everything is on the Home page when you need it.</p></> : <>
      <p>The Gassit Way only works if each of us commits to it. Saying “I'm in” means:</p>
      <ul className="ask"><li>I will give honest input and prepare before every session.</li>
        <li>I will keep the weekly pulse: my numbers, Rocks and to-dos, on time.</li>
        <li>I will raise issues openly and support what we decide as a team.</li></ul>
      {!member && <p className="m">Every leader's “I'm in” is needed before the first step can be signed off.</p>}</> },
  ]
  const last = p === pages.length - 1, pg = pages[p]
  return <div className="tour" role="dialog" aria-modal="true" aria-label="Welcome to The Gassit Way">
    <div className="tour-in">
      <div className="row sp"><Wordmark height={26} /><span className="m">{p + 1} of {pages.length}</span></div>
      <div className="pd" style={{ margin: '14px 0 18px' }}>{pages.map((_, i) => <i key={i} className={i < p ? 'd' : i === p ? 'c' : ''} />)}</div>
      <h1>{pg.t}</h1>
      <div className="tour-b">{pg.body}</div>
      <div className="row" style={{ marginTop: 20 }}>
        {p > 0 && <button onClick={() => setP(p - 1)}>Back</button>}
        {!last && <button className="pri" onClick={() => setP(p + 1)}>Next</button>}
        {last && (board ? <button className="pri" disabled={busy} onClick={() => close(false)}>Got it</button> : <>
          {st.me.committed ? <button className="pri" disabled={busy} onClick={() => close(false)}>Close</button>
            : <><button className="pri big" disabled={busy} onClick={() => close(true)}>I'm in</button>
              <button className="lk" disabled={busy} onClick={() => close(false)}>Not yet: I'll come back to this</button></>}</>)}
      </div>
    </div>
  </div>
}
