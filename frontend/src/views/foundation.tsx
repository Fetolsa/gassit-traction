import { useEffect, useState } from 'react'
import { can, useApp } from '../ctx'
import { fd } from '../util'
import { Opts, ScopeTog, StepBox, Yn } from './common'
import { SessionDocs } from './journey'

/* ---------------- Accountability Chart ---------------- */
function SeatBox({ s, edit }: { s: any; edit: boolean }) {
  const { st, act } = useApp()
  const agreed = !!st.ac.agreed
  const [t, setT] = useState(s.seat_name)
  const [roles, setRoles] = useState<string[]>([1, 2, 3, 4, 5].map(i => s['role_' + i] || ''))
  useEffect(() => { setT(s.seat_name); setRoles([1, 2, 3, 4, 5].map(i => s['role_' + i] || '')) }, [s.name, s.seat_name, s.role_1, s.role_2, s.role_3, s.role_4, s.role_5])
  const dirty = t !== s.seat_name || roles.some((r, i) => r !== (s['role_' + (i + 1)] || ''))
  return <div className="box">
    <h4>{edit && !agreed ? <input value={t} onChange={e => setT(e.target.value)} aria-label="Function name" /> : s.seat_name}</h4>
    {agreed ? (edit ? <select aria-label={`Person in ${s.seat_name}`} value={s.person || ''} onChange={e => act('api.tools.assign_person', { seat: s.name, person: e.target.value })}>
      <Opts list={st.leaders} blank="Choose a person" /></select> : <div className="who">{s.person || 'Role empty'}</div>)
      : <div className="m">No names yet: structure first</div>}
    {edit && !agreed ? <>
      {roles.map((r, j) => <input key={j} value={r} placeholder={`Role ${j + 1}`} aria-label={`Role ${j + 1}`} onChange={e => { const x = [...roles]; x[j] = e.target.value; setRoles(x) }} />)}
      <div className="row" style={{ marginTop: 6 }}>
        <button disabled={!dirty} onClick={() => act('api.tools.save_seat', { name: s.name, seat_name: t, roles }, 'Saved.')}>Save</button>
        {s.seat_kind === 'Function' && <button className="lk" onClick={() => act('api.tools.delete_seat', { name: s.name })}>Remove function</button>}
      </div>
    </> : <ol>{[1, 2, 3, 4, 5].map(i => <li key={i}>{s['role_' + i] || <span className="ov">role missing</span>}</li>)}</ol>}
  </div>
}

export function AC() {
  const { st, act } = useApp()
  const edit = can.leader(st) && st.step === 1
  const seats = st.seats.filter((s: any) => s.level === 1)
  const V = seats.find((s: any) => s.seat_kind === 'Visionary'), I = seats.find((s: any) => s.seat_kind === 'Integrator')
  const front = seats.filter((s: any) => s.seat_kind === 'Function')
  const ready = seats.every((s: any) => [1, 2, 3, 4, 5].every(i => (s['role_' + i] || '').trim())) && front.length >= 3 && front.length <= 7
  const people: string[] = [...new Set<string>(seats.map((s: any) => s.person).filter(Boolean))]
  const g = (p: string) => seats.find((s: any) => s.person === p) || {}
  const issues = st.issues || []
  return <>
    <h2>Who does what</h2>
    <p className="sub">{st.ac.agreed ? 'The structure is agreed. Now put the right people in the right roles.' : 'Build the right structure for the next level. No names yet.'}</p>
    <StepBox step={1} />
    {st.step <= 4 && <SessionDocs k="fd" />}
    {edit && !st.ac.agreed && <div className="row" style={{ margin: '0 0 14px' }}>
      <button onClick={() => act('api.tools.save_seat', { seat_name: 'New function', roles: ['', '', '', '', ''] })}>Add a function</button>
      <button className="pri" disabled={!ready} onClick={() => act('api.tools.agree_structure', {}, 'Structure agreed. Now put names in the roles.')}>Agree the structure</button>
      <span className="m">3 to 7 front-line functions, 5 roles each. Save each box first.</span></div>}
    {edit && !seats.length && <div className="card"><h3>Start the chart</h3>
      <p className="m">Structure first, names second. Start from the EOS default (Visionary, Integrator, and three functions: Sales and Marketing, Operations, Finance, each with 5 typical roles) and change it to fit Gassit, or start with just the Visionary and Integrator roles.</p>
      <div className="row"><button className="pri" onClick={() => act('api.tools.start_chart', { template: 'eos' })}>Start from the EOS default</button>
        <button onClick={() => act('api.tools.start_chart', { template: 'blank' })}>Start with Visionary and Integrator only</button></div></div>}
    {!edit && !seats.length && <p className="m">The leadership team builds the chart on Set-up Day.</p>}
    <div className="acw">
      {V && <SeatBox s={V} edit={edit} />}<div className="vl" />{I && <SeatBox s={I} edit={edit} />}<div className="vl" />
      <div className="fl">{front.map((s: any) => <SeatBox key={s.name} s={s} edit={edit} />)}</div>
    </div>
    {st.ac.agreed && people.length > 0 && <>
      <div className="card" style={{ marginTop: 18 }}><h3>Get it, Want it, Capacity to do it</h3>
        <p className="m">A straight yes or no for each. All three must be yes, or the person is in the wrong role.</p>
        <div className="scroll"><table className="gw"><thead><tr><th>Person</th><th>Roles</th><th>Get it</th><th>Want it</th><th>Capacity</th></tr></thead>
          <tbody>{people.map(p => <tr key={p}><th>{p}</th><td className="m">{seats.filter((s: any) => s.person === p).map((s: any) => s.seat_name).join(', ')}</td>
            {(['g', 'w', 'c'] as const).map(k => <td key={k}><Yn disabled={!edit} value={g(p)[{ g: 'gwc_get', w: 'gwc_want', c: 'gwc_capacity' }[k]]}
              onChange={v => act('api.tools.set_gwc', { person: p, key: k, value: v })} /></td>)}</tr>)}</tbody></table></div>
        {people.filter(p => ['gwc_get', 'gwc_want', 'gwc_capacity'].some(f => g(p)[f] === 'No') && !issues.some((x: any) => x.source === 'gets it, wants it, has capacity' && x.about_member === p)).map(p =>
          <p key={p} className="wt" style={{ margin: '10px 0 0' }}>{p} has a "no". <button className="lk" onClick={() => act('api.tools.log_gwc_issue', { person: p }, 'Logged as an issue.')}>Log it as an issue</button></p>)}
      </div>
      <div className="card"><h3>The three questions</h3>
        {([['structure', 'Is this the right structure to get Gassit to the next level?'], ['seats', 'Are all the right people in the right roles?'], ['time', 'Does everyone have the time to do their job well?']] as const).map(([k, q], j) =>
          <label key={k} className="ck" style={{ margin: '8px 0' }}><input type="checkbox" checked={!!st.ac.q[j]} disabled={!edit} onChange={e => act('api.tools.set_ac_question', { key: k, value: e.target.checked ? 1 : 0 })} /><span>{q}</span></label>)}
      </div>
    </>}
  </>
}

/* ---------------- Rocks ---------------- */
function RockCard({ r }: { r: any }) {
  const { st, act } = useApp()
  const [ms, setMs] = useState(''), [md, setMd] = useState('')
  const d = r.milestones.filter((x: any) => x.done).length
  const ed = r.owner_member === st.me.name || can.leader(st)
  const live = st.step > 2
  const cls = r.status === 'Off track' ? 'off' : r.status === 'Done' ? 'done' : ''
  return <article className={'rk ' + cls}>
    <header><b>{r.title}</b><span>{r.owner_member} · due {fd(r.due_date)} · {d}/{r.milestones.length} milestones</span></header>
    {r.milestones.length > 0 && <><div className="bar"><i style={{ width: `${d / r.milestones.length * 100}%` }} /></div>
      <ul>{r.milestones.map((x: any) => <li key={x.name}><label className="ck"><input type="checkbox" checked={!!x.done} disabled={!ed || !live}
        onChange={() => act('api.tools.toggle_milestone', { rock: r.name, milestone: x.name })} /><span>{x.description}</span><small>{fd(x.due_date)}</small></label></li>)}</ul></>}
    {ed && st.step <= 3 && <div className="row"><input placeholder="Add a milestone" value={ms} onChange={e => setMs(e.target.value)} style={{ flex: 2 }} aria-label="Milestone" />
      <input type="date" value={md} onChange={e => setMd(e.target.value)} style={{ flex: 1 }} aria-label="Milestone date" />
      <button disabled={!ms} onClick={async () => { if (await act('api.tools.add_milestone', { rock: r.name, description: ms, due_date: md || r.due_date })) { setMs(''); setMd('') } }}>Add</button></div>}
    {live && ed ? <div className="seg">{['On track', 'Off track', ...(can.leader(st) ? ['Done', 'Not done'] : [])].map(k =>
      <button key={k} className={r.status === k ? 'on' : ''} onClick={() => act('api.tools.set_rock_status', { rock: r.name, status: k })}>{k}</button>)}</div>
      : <span className="tag">{live ? r.status : 'Starts at the first weekly meeting'}</span>}
    {st.step === 2 && can.leader(st) && <button className="lk" onClick={() => act('api.tools.delete_rock', { rock: r.name })}>Remove</button>}
    {r.status === 'Off track' && ed && live && (r.raised_as_issue ? <span className="m">Raised as an issue</span>
      : <button className="lk" onClick={() => act('api.tools.rock_to_issue', { rock: r.name }, 'Added to the list of problems.')}>Raise as an issue</button>)}
  </article>
}

export function Rocks() {
  const { st, act, scope } = useApp()
  const [f, setF] = useState({ title: '', owner_member: st.me.name, rock_type: 'Company', due_date: st.quarter.end || '' })
  const rocks = st.rocks || []
  const c = rocks.filter((r: any) => r.rock_type === 'Company')
  const ind = rocks.filter((r: any) => r.rock_type === 'Individual' && (scope === 'all' || r.owner_member === st.me.name))
  return <>
    <div className="row sp"><h2>90-day priorities · {st.quarter.name}</h2>{can.leader(st) && <ScopeTog />}</div>
    <p className="sub">The 3 to 7 most important things for the next 90 days ({fd(st.quarter.start)} to {fd(st.quarter.end)}). Each is done or not done by quarter end.</p>
    <StepBox step={2} />
    {st.step === 2 && can.leader(st) && <div className="card fm"><h3>Add a 90-day priority</h3>
      <label>90-day priority<input value={f.title} placeholder="Specific and measurable, e.g. 3 Quokit hubs taken over" onChange={e => setF({ ...f, title: e.target.value })} /></label>
      <div className="two"><label>Owner<select value={f.owner_member} onChange={e => setF({ ...f, owner_member: e.target.value })}><Opts list={st.leaders} /></select></label>
        <label>Due<input type="date" value={f.due_date} onChange={e => setF({ ...f, due_date: e.target.value })} /></label></div>
      <label>Type<select value={f.rock_type} onChange={e => setF({ ...f, rock_type: e.target.value })}><option>Company</option><option>Individual</option></select></label>
      <button className="pri" disabled={!f.title.trim() || !f.due_date} onClick={async () => { if (await act('api.tools.add_rock', f, '90-day priority added.')) setF({ ...f, title: '' }) }}>Add 90-day priority</button>
    </div>}
    <h3>Company priorities ({c.length})</h3>{c.length ? <div className="grid">{c.map((r: any) => <RockCard key={r.name} r={r} />)}</div> : <p className="m">None yet.</p>}
    <h3 style={{ marginTop: 24 }}>Personal priorities</h3>{ind.length ? <div className="grid">{ind.map((r: any) => <RockCard key={r.name} r={r} />)}</div> : <p className="m">None yet.</p>}
  </>
}
