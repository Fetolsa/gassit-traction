import { MeetingRecorder, VoiceAnswer } from './voice'
import { CallPanel } from './call'
import { both } from '../times'
import { useEffect, useRef, useState } from 'react'
import { can, useApp } from '../ctx'
import { fd, lines } from '../util'
import { Lock, StepBox } from './common'
import { PollCard, SN, SessionDocs } from './journey'

const Q: Record<string, [string, string, boolean][]> = {
  v5: [['clone', 'Name 3 people at Gassit you would clone, and what makes them great', true], ['cv', 'Core values you propose (3 to 7, one per line)', true],
    ['purpose', 'Purpose, cause, passion', true], ['niche', 'Our niche', true], ['t10', '10-year target', false], ['tm', 'Target market', true],
    ['u3', '3 uniques (one per line)', true], ['pp', 'Proven process', false], ['guar', 'Guarantee', false]],
  v6: [['y3', '3-year picture: date, revenue, profit, numbers', true], ['y3look', 'What does Gassit look like in 3 years? (one per line)', true],
    ['y1', '1-year plan: date, revenue, profit, numbers', true], ['goals', 'Goals for the year (3 to 7, one per line)', true], ['lti', 'Long-term issues (one per line)', true]],
}
const STAGES = ['Agree the date', 'Everyone\u2019s input', 'Bring it together', 'Session', 'Everyone in']
const FD_STAGES = ['Agree the date', 'Everyone\u2019s preparation', 'Bring it together', 'Set-up Day']
const FD_DRAFT: [string, string][] = [['ceiling', 'What is holding Gassit back'], ['issues', 'Problems to solve (added to the leadership list)'], ['roles', 'On the staff roles document'], ['numbers', 'Weekly numbers to consider'], ['q1', 'Q1 priorities to consider as 90-day priorities']]

export function SessionPanel({ k }: { k: 'fd' | 'v5' | 'v6' }) {
  const { st, act, notify, busy } = useApp()
  const s = st.sessions.find((x: any) => x.key === k)
  const [a, setA] = useState<Record<string, string>>(s?.my_input || {})
  const [working, setWorking] = useState(false)
  const aRef = useRef(a); aRef.current = a
  useEffect(() => { setA(s?.my_input || {}) }, [s?.key, s?.my_submitted])  // eslint-disable-line react-hooks/exhaustive-deps
  if (!s) return null
  const L: string[] = st.leaders, all = s.submitted.length === L.length, ap = can.approver(st), me = st.me.name
  const isFd = k === 'fd', stages = isFd ? FD_STAGES : STAGES, leader = can.leader(st)
  const QS: [string, string, boolean][] = (s.questions || []).map((q: any) => [q.key, q.label, true]) as [string, string, boolean][]
  const QQ = QS.length ? QS : Q[k]
  const stg = !s.date ? 1 : !all ? 2 : !s.synthesis ? 3 : !s.held ? 4 : 5
  const saveDraft = () => act('api.sessions.save_input', { session: k, answers: a, submit: 0 })
  const addSpoken = (key: string, t: string) => {
    const n = { ...aRef.current, [key]: (aRef.current[key] ? aRef.current[key].trim() + '\n\n' : '') + t }
    aRef.current = n; setA(n); act('api.sessions.save_input', { session: k, answers: n, submit: 0 })
  }
  return <>
    <div className="card" style={{ borderColor: 'var(--sky)' }}><h3>{SN[k]}</h3>
      <div className="pd">{stages.map((_, i) => <i key={i} className={i + 1 < stg ? 'd' : i + 1 === stg ? 'c' : ''} />)}</div>
      <p className="m" style={{ margin: 0 }}>Stage {Math.min(stg, stages.length)} of {stages.length}: {stages[Math.min(stg, stages.length) - 1]}{s.date ? ` · ${fd(s.date)}, ${both(s.window[0], s.window[1], s.date)}` : ''}</p>
      {s.date && ap && <button className="lk" style={{ marginTop: 6 }} onClick={() => act('api.sessions.resend_calendar_invites', { session: k }, 'Calendar invites sent again.')}>Send the calendar invites again</button>}</div>
    <PollCard k={k} />
    <SessionDocs k={k} />
    {s.date && leader && <CallPanel target={`session:${k}`} label={SN[k]} />}
    {s.date && leader && <MeetingRecorder target={`session:${k}`} label={`the ${SN[k]} in the room`} />}
    {isFd && <FacilitatorCard />}
    {s.date && leader && <div className="card fm">
      <div className="hd"><h3 style={{ margin: 0 }}>{isFd ? 'Your preparation' : 'Your input'}, {me}</h3><span className={'tag ' + (s.my_submitted ? 'ok' : '')}>{s.my_submitted ? 'Submitted' : `Due ${fd(s.input_due)}`}</span></div>
      <p className="m">Private until all {L.length} have submitted, so nobody anchors on anyone else. Drafts save when you leave a box.</p>
      {QQ.map(([key, label, ta]) => <div key={key}><label>{label}{ta
        ? <textarea style={{ minHeight: 70 }} readOnly={s.my_submitted} value={a[key] || ''} onChange={e => setA({ ...a, [key]: e.target.value })} onBlur={() => !s.my_submitted && saveDraft()} />
        : <input readOnly={s.my_submitted} value={a[key] || ''} onChange={e => setA({ ...a, [key]: e.target.value })} onBlur={() => !s.my_submitted && saveDraft()} />}</label>
        {!s.my_submitted && s.status === 'Input' && <VoiceAnswer session={k} question={key} onText={t => addSpoken(key, t)} />}</div>)}
      {!s.my_submitted && <button className="pri" disabled={busy} onClick={() => act('api.sessions.save_input', { session: k, answers: a, submit: 1 }, 'Input submitted. It stays private until everyone is in.')}>Submit my input</button>}
      <div className="row" style={{ marginTop: 12 }}>{L.map(x => <span key={x} className={'tag ' + (s.submitted.includes(x) ? 'ok' : '')}>{x} {s.submitted.includes(x) ? 'submitted' : 'not yet'}</span>)}</div>
      {!all && <div className="row" style={{ marginTop: 10 }}><button onClick={() => act('api.sessions.remind_inputs', { session: k }, 'Reminders sent on WhatsApp.')}>Remind those who haven't submitted</button></div>}
    </div>}
    {all && !s.synthesis && <div className="card"><h3>Bring it together</h3>
      <p className="m">All {L.length} are in. Claude reads every answer and returns where you agree, where you differ, and a first draft. The differences go on the session agenda as issues.</p>
      {ap ? <button className="pri" disabled={working} onClick={async () => {
        setWorking(true); const r = await act('api.sessions.bring_together', { session: k }); setWorking(false)
        if (r) notify(`Reading ready: ${r.differ?.length || 0} differences on the session agenda.`)
      }}>{working ? <><span className="spin" /> Claude is reading all {L.length} answers…</> : 'Bring it together'}</button> : <p className="m">The Visionary or Integrator runs this.</p>}
    </div>}
    {s.all_inputs && <details className="card"><summary className="t">Everyone's answers</summary>
      {L.map(x => <div key={x} style={{ marginTop: 12 }}><b>{x}</b>{QQ.map(([key, label]) => <p key={key} className="m" style={{ margin: '4px 0' }}>{label.split(' (')[0]}: {s.all_inputs[x]?.[key] || '—'}</p>)}</div>)}</details>}
    {s.synthesis && <div className="card"><div className="hd"><h3 style={{ margin: 0 }}>Reading: answers brought together</h3><span className="tag">By Claude</span></div>
      <h3 style={{ margin: '14px 0 6px', fontSize: 16, color: 'var(--gr)' }}>Where you agree</h3>
      <ul className="lst">{(s.synthesis.agree || []).map((x: any, i: number) => <li key={i}><span className="tag">{x.area}</span> {x.text}</li>)}</ul>
      <h3 style={{ margin: '14px 0 6px', fontSize: 16, color: 'var(--am)' }}>Where you differ: on the session agenda</h3>
      <ul className="lst">{(s.synthesis.differ || []).map((x: any, i: number) => <li key={i}><div className="t">{x.area}: {x.question}</div>
        {(x.views || []).map((v: any, j: number) => <div key={j} className="m">{v.who}: {v.view}</div>)}</li>)}</ul>
      {isFd ? FD_DRAFT.map(([key, label]) => (s.synthesis.draft?.[key] || []).length ? <div key={key}>
        <h3 style={{ margin: '14px 0 6px', fontSize: 16 }}>{label}</h3>
        <ul className="lst">{(s.synthesis.draft[key] as string[]).map((t, i) => <li key={i}>{t}</li>)}</ul></div> : null)
        : <p className="m" style={{ margin: '12px 0 0' }}>The first draft is in the vision and plan below. Claude drafts and groups; the team decides.</p>}
      {isFd && <p className="m" style={{ margin: '12px 0 0' }}>Claude groups; the team decides on the day.</p>}</div>}
    {!isFd && s.synthesis && !s.held && <div className="card"><h3>The session: {fd(s.date)}</h3>
      <p className="m">Skip what you agree on. Work each difference by spotting, discussing and solving it and type the decisions straight into the vision and plan below.</p>
      {ap && <button className="pri" onClick={() => act('api.sessions.mark_held', { session: k }, 'Session held. Each leader now confirms.')}>Mark the session held</button>}</div>}
    {!isFd && s.held && (() => {
      const c = L.filter(x => s.confirmations[x] === 'In').length
      return <div className="card"><h3>Everyone in? {c} of {L.length}</h3>
        <p className="m">Each leader confirms the vision and plan as it now stands. Any change to it asks everyone again.</p>
        <div className="row">{L.map(x => <span key={x} className={'tag ' + (s.confirmations[x] === 'In' ? 'ok' : s.confirmations[x] ? 'ov' : '')}>{x} {s.confirmations[x] === 'In' ? 'in' : s.confirmations[x] ? 'can\u2019t support' : '…'}</span>)}</div>
        {s.confirmations[me] !== 'In' && <div className="row" style={{ marginTop: 10 }}>
          <button className="pri" onClick={() => act('api.sessions.confirm', { session: k, answer: 'In' }, "You're in.")}>I'm in</button>
          {!s.confirmations[me] && <button onClick={() => act('api.sessions.confirm', { session: k, answer: 'Cannot support' }, 'Added to the list of problems.')}>I can't support this</button>}</div>}
      </div>
    })()}
  </>
}

/* ---------------- Facilitator vote (Focus Day) ---------------- */
export function FacilitatorCard() {
  const { st, act, busy } = useApp()
  const s = st.sessions.find((x: any) => x.key === 'fd'), f = s?.facilitator
  if (!f || !(st.me.leader || st.me.board)) return null
  const me = st.me.name, P: string[] = f.people
  if (f.facilitator) return <div className="card"><h3>Set-up Day facilitator: {f.facilitator}</h3>
    <p className="m">Chosen by the leadership team{f.tally ? ` (${f.tally[f.facilitator] || 0} of ${P.length} votes${f.tied?.length ? ', then agreed after a tie' : ''})` : ''}. The facilitator keeps the day on time and on the agenda; the Visionary takes part like everyone else.</p></div>
  return <div className="card"><h3>Who facilitates the Set-up Day?</h3>
    <p className="m">{P.join(', ')} choose{P.length === 1 ? 's' : ''}, one tick each. Votes stay hidden until everyone has voted. The most ticks wins; a tie goes to the tied names, who agree on one.</p>
    {f.can_vote && !f.done && <div className="row" style={{ flexWrap: 'wrap' }}>{P.map(c => <button key={c} className={f.my_vote === c ? 'pri' : ''} disabled={busy}
      onClick={() => act('api.sessions.facilitator_vote', { session: 'fd', candidate: c }, `You voted for ${c}.`)}>{f.my_vote === c ? '✓ ' : ''}{c}{c === me ? ' (me)' : ''}</button>)}</div>}
    {!f.can_vote && <p className="m">{st.me.board ? 'The leadership team chooses.' : 'You are the Visionary, so the rest of the team chooses.'}</p>}
    <div className="row" style={{ marginTop: 10, flexWrap: 'wrap' }}>{P.map(x => <span key={x} className={'tag ' + (f.voted.includes(x) ? 'ok' : '')}>{x} {f.voted.includes(x) ? 'voted' : 'not yet'}</span>)}</div>
    {f.done && f.tied.length > 0 && <div style={{ marginTop: 12 }}>
      <p><b>A tie:</b> {f.tied.map((t: string) => `${t} (${f.tally[t]})`).join(', ')}. Talk it through, then one of you records the name you agreed and the others confirm.</p>
      {f.can_vote && !f.agree?.proposed && <div className="row" style={{ flexWrap: 'wrap' }}>{f.tied.map((t: string) => <button key={t} disabled={busy}
        onClick={() => act('api.sessions.facilitator_agree', { session: 'fd', candidate: t }, `Recorded ${t}. The others now confirm.`)}>We agreed on {t}</button>)}</div>}
      {f.agree?.proposed && <><p className="m">{f.agree.by} recorded <b>{f.agree.proposed}</b>. Confirmed by {f.agree.confirmed.join(', ')}.</p>
        {f.can_vote && !f.agree.confirmed.includes(me) && <div className="row"><button className="pri" disabled={busy} onClick={() => act('api.sessions.facilitator_agree', { session: 'fd', confirm: 1 }, 'Confirmed.')}>Confirm {f.agree.proposed}</button>
          {f.tied.filter((t: string) => t !== f.agree.proposed).map((t: string) => <button key={t} disabled={busy} onClick={() => act('api.sessions.facilitator_agree', { session: 'fd', candidate: t }, `Changed to ${t}. The others confirm again.`)}>We agreed on {t} instead</button>)}</div>}</>}
    </div>}
  </div>
}

function VField({ f, label, area, editable }: { f: string; label: string; area?: boolean; editable: boolean }) {
  const { st, act } = useApp()
  const cur = st.vto?.[f] ?? ''
  const [v, setV] = useState(cur)
  useEffect(() => setV(cur), [cur])
  const save = () => { if (v !== cur) act('api.sessions.update_vto', { field: f, value: v }) }
  return <label>{label}{area ? <textarea style={{ minHeight: 70 }} readOnly={!editable} value={v} onChange={e => setV(e.target.value)} onBlur={save} />
    : <input readOnly={!editable} value={v} onChange={e => setV(e.target.value)} onBlur={save} />}</label>
}

export function Vto() {
  const { st, act } = useApp()
  const s5 = st.sessions.find((x: any) => x.key === 'v5'), s6 = st.sessions.find((x: any) => x.key === 'v6')
  const e1 = can.leader(st) && st.step === 5 && !!s5?.synthesis, e2 = can.leader(st) && st.step === 6 && !!s6?.synthesis
  return <>
    <h2>Our vision and plan</h2>
    <p className="sub">The eight questions on two pages.{st.step === 5 && !s5?.synthesis ? ' The vision side shows the 11 December 2026 draft for reference until the team\u2019s draft replaces it.' : ''}</p>
    <StepBox step={5} /><StepBox step={6} />
    {st.step === 5 && <SessionPanel k="v5" />}{st.step === 6 && <SessionPanel k="v6" />}
    <div className="vt">
      <div className="card fm"><h3>Vision</h3>
        <VField f="core_values" label="1. Core values (3 to 7, one per line)" area editable={e1} />
        <VField f="purpose" label="2. Core focus: purpose, cause, passion" area editable={e1} />
        <VField f="niche" label="Our niche" area editable={e1} />
        <VField f="ten_year_target" label="3. 10-year target" area editable={e1} />
        <VField f="target_market" label="4. Marketing strategy: target market" area editable={e1} />
        <VField f="unique_1" label="Unique 1" editable={e1} /><VField f="unique_2" label="Unique 2" editable={e1} /><VField f="unique_3" label="Unique 3" editable={e1} />
        <VField f="proven_process" label="Proven process" editable={e1} />
        <VField f="guarantee" label="Guarantee" editable={e1} />
      </div>
      {st.step >= 6 ? <div className="card fm"><h3>Traction</h3>
        <div className="two"><VField f="y3_date" label="5. 3-year picture: date" editable={e2} /><VField f="y3_measurables" label="Numbers" editable={e2} /></div>
        <div className="two"><VField f="y3_revenue" label="Revenue" editable={e2} /><VField f="y3_profit" label="Profit" editable={e2} /></div>
        <VField f="y3_looks_like" label="What does it look like? (one per line)" area editable={e2} />
        <div className="two"><VField f="y1_date" label="6. 1-year plan: date" editable={e2} /><VField f="y1_measurables" label="Numbers" editable={e2} /></div>
        <div className="two"><VField f="y1_revenue" label="Revenue" editable={e2} /><VField f="y1_profit" label="Profit" editable={e2} /></div>
        <VField f="y1_goals" label="Goals for the year (3 to 7, one per line)" area editable={e2} />
        <label className="ck" style={{ color: 'var(--ink)' }}><input type="checkbox" checked={!!st.vto?.rocks_aligned} disabled={!e2}
          onChange={e => act('api.sessions.update_vto', { field: 'rocks_aligned', value: e.target.checked ? 1 : 0 })} />
          <span>7. This quarter's {(st.rocks || []).filter((r: any) => r.rock_type === 'Company').length} company priorities checked against the 1-year plan</span></label>
        <VField f="long_term_issues" label="8. Long-term problems to solve (one per line)" area editable={e2} />
      </div> : <div className="card"><Lock /> <b>Traction side</b><p className="m">The 3-year picture, 1-year plan, 90-day priorities and list of problems open on Vision Day 2, step 6.</p></div>}
    </div>
  </>
}

export function People() {
  const { st, act } = useApp()
  const cv = lines(st.vto?.core_values), ed = can.leader(st)
  const seats = st.seats || []
  const cycle = (r?: string) => r === '+' ? '±' : r === '±' ? '−' : '+'
  return <>
    <h2>Values check</h2>
    <p className="sub">Right people share the core values; right roles need a yes on Get it, Want it, Capacity. Rate each value +, ± or −. The bar: no − and at most one ±.</p>
    {st.step === 7 && <StepBox step={7} />}
    <div className="scroll"><table className="gw"><thead><tr><th>Person</th>{cv.map(c => <th key={c} style={{ fontSize: 13 }}>{c}</th>)}<th>G</th><th>W</th><th>C</th><th>Bar</th></tr></thead>
      <tbody>{st.leaders.map((n: string) => {
        const pa = st.people?.find((x: any) => x.member === n), r = pa ? JSON.parse(pa.ratings || '{}') : {}
        const seat = seats.find((s: any) => s.person === n) || {}
        return <tr key={n}><th>{n}</th>{cv.map(c => <td key={c}><button className={'yn ' + (r[c] === '+' ? 'y' : r[c] === '−' ? 'n' : '')} disabled={!ed}
          onClick={() => act('api.tools.set_people_rating', { member: n, value: c, rating: cycle(r[c]) })}>{r[c] || '—'}</button></td>)}
          {['gwc_get', 'gwc_want', 'gwc_capacity'].map(f => <td key={f}>{seat[f] === 'Yes' ? 'Y' : seat[f] === 'No' ? <span className="ov">N</span> : '—'}</td>)}
          <td>{pa?.result === 'Above the bar' ? <span className="ok">Above</span> : pa?.result === 'Below the bar' ? <span className="ov">Below</span> : '—'}</td></tr>
      })}</tbody></table></div>
  </>
}

export function Process() {
  const { st, act } = useApp()
  const [t, setT] = useState(''), [o, setO] = useState('')
  const L = st.processes || [], ed = can.leader(st)
  return <>
    <h2>Process and numbers</h2>
    <p className="sub">Document each core process (identify it, document the 20% that gets 80% of results, package it), then make sure it is Followed By All. Then give every person one meaningful, manageable number.</p>
    <div className="card"><h3>How we do things</h3>
      {ed && !L.length && <div className="row" style={{ marginBottom: 10 }}><button onClick={() => act('api.tools.processes_from_vto', {}, 'Listed from the proven process in the vision and plan.')}>Start from our agreed proven process</button>
        <span className="m">or add them one by one below.</span></div>}
      <ul className="lst">{L.length ? L.map((p: any) => <li key={p.name}><div className="hd">
      <div><div className="t">{p.title}</div><div className="m">{p.owner_member ? `Owner ${p.owner_member}` : 'No owner yet'}</div></div>
      <div className="seg">{['Not documented', 'Documented', 'Followed by all'].map(s => <button key={s} className={p.status === s ? 'on' : ''} disabled={!ed}
        onClick={() => act('api.tools.set_process_status', { process: p.name, status: s })}>{s}</button>)}</div></div>
        {ed && <button className="lk" onClick={() => act('api.tools.delete_process', { process: p.name })}>Remove</button>}</li>) : <li className="m">Nothing listed yet.</li>}</ul>
      {ed && <div className="row" style={{ marginTop: 10 }}><input value={t} onChange={e => setT(e.target.value)} placeholder="Process, e.g. HR, Sales, Delivery" aria-label="Process name" style={{ flex: 2 }} />
        <select value={o} onChange={e => setO(e.target.value)} aria-label="Owner" style={{ flex: 1 }}><option value="">Owner</option>{st.leaders.map((x: string) => <option key={x}>{x}</option>)}</select>
        <button className="pri" disabled={!t.trim()} onClick={async () => { if (await act('api.tools.add_process', { title: t, owner_member: o })) { setT(''); setO('') } }}>Add</button></div>}
    </div>
  </>
}
