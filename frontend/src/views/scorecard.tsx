import { useState } from 'react'
import { can, useApp } from '../ctx'
import { addDays, fd, fmt, goalText, iso, monday, status } from '../util'
import { Opts, ScopeTog, StepBox } from './common'
import { lastWeek } from './journey'

export const weeks = () => { const lw = addDays(monday(new Date()), -7); return Array.from({ length: 13 }, (_, i) => iso(addDays(lw, -7 * (12 - i)))) }
export const val = (m: any, w: string) => { const e = m.entries.find((x: any) => x.week_start === w); return e ? e.value : null }

function AddCleanup() {
  const { st, act } = useApp()
  const blank = { title: '', owner_member: '', verifier: '', due_date: '', done_by: '', is_proof_check: 0 }
  const [f, setF] = useState<any>(blank)
  const set = (k: string) => (e: any) => setF({ ...f, [k]: e.target.value })
  if (!can.leader(st)) return null
  return <div className="card"><h3>Add a clean-up item</h3>
    <label>What needs to be put right<input value={f.title} onChange={set('title')} placeholder="e.g. Physical stock count at the plant; system adjusted" /></label>
    <div className="two"><label>Owner<select value={f.owner_member} onChange={set('owner_member')}><Opts list={st.leaders} blank="Choose" /></select></label>
      <label>Verified by<select value={f.verifier} onChange={set('verifier')}><Opts list={st.leaders.filter((x: string) => x !== f.owner_member)} blank="Choose" /></select></label></div>
    <div className="two"><label>Done by (who does the work)<input value={f.done_by} onChange={set('done_by')} placeholder="Defaults to the owner" /></label>
      <label>Due<input type="date" value={f.due_date} onChange={set('due_date')} /></label></div>
    <label style={{ display: 'flex', gap: 8, alignItems: 'center' }}><input type="checkbox" style={{ width: 'auto' }} checked={!!f.is_proof_check} onChange={e => setF({ ...f, is_proof_check: e.target.checked ? 1 : 0 })} />
      Proof check (auto numbers match the manual figures before we trust them)</label>
    <button className="pri" disabled={!f.title.trim() || !f.owner_member || !f.verifier || !f.due_date}
      onClick={async () => { if (await act('api.tools.add_cleanup', f, 'Clean-up item added.')) setF(blank) }}>Add item</button></div>
}

function CleanupRow({ x }: { x: any }) {
  const { st, act } = useApp()
  const me = st.me.name, adm = can.admin(st)
  const un = (st.measurables || []).filter((m: any) => m.depends_on.includes(x.name) || (x.is_proof_check && m.source === 'Auto'))
  const cO = x.owner_member === me || adm, cV = x.verifier === me || adm
  const set = (s: string) => act('api.tools.set_cleanup_status', { item: x.name, status: s })
  const cls: Record<string, string> = { 'Not started': 'fs-ns', 'In progress': 'fs-ip', Done: 'fs-d', Verified: 'fs-v' }
  return <li><div className="hd"><div><div className="t">{x.title}</div><div className="m">Owner {x.owner_member} · done by {x.done_by} · verified by {x.verifier} · due {fd(x.due_date)}</div></div>
    <span className={'tag ' + cls[x.status]}>{x.status}</span></div>
    {un.length > 0 && <p className="m" style={{ margin: '6px 0' }}>Unlocks: {un.map((m: any) => m.title).join(', ')}</p>}
    <div className="seg">{['Not started', 'In progress', 'Done'].map(k => <button key={k} className={x.status === k ? 'on' : ''} disabled={!cO || x.status === 'Verified'} onClick={() => set(k)}>{k}</button>)}
      <button className={x.status === 'Verified' ? 'on' : ''} disabled={!cV || !['Done', 'Verified'].includes(x.status)} onClick={() => set(x.status === 'Verified' ? 'Done' : 'Verified')}>{x.status === 'Verified' ? 'Verified' : 'Verify'}</button></div>
    {can.leader(st) && x.status !== 'Verified' && <p style={{ margin: '8px 0 0' }}><button className="lk" onClick={() => act('api.tools.nudge_cleanup', { item: x.name }, 'Nudge sent on WhatsApp.')}>
      Nudge {x.status === 'Done' ? x.verifier : x.owner_member} on WhatsApp</button></p>}
  </li>
}

function Builder() {
  const { st, act } = useApp()
  const blank = { title: '', owner_member: st.me.name, unit: 'Count', goal: '', goal_type: 'At least', source: 'Manual', aggregate: 'Sum', depends_on: [] as string[] }
  const [f, setF] = useState(blank)
  const ms = st.measurables || []
  return <>
    <h2>Build the Scorecard</h2>
    <p className="sub">Desert-island test: if all you had each week was one sheet of numbers, which 5 to 15 would give you an absolute pulse on Gassit? Activity numbers that predict results, each with one owner and a weekly goal.</p>
    <StepBox step={4} />
    {can.leader(st) && <div className="card fm"><h3>Add a measurable</h3>
      <label>Measurable<input value={f.title} placeholder="e.g. Businesses visited by sales" onChange={e => setF({ ...f, title: e.target.value })} /></label>
      <div className="two"><label>Owner<select value={f.owner_member} onChange={e => setF({ ...f, owner_member: e.target.value })}><Opts list={st.leaders} /></select></label>
        <label>Unit<select value={f.unit} onChange={e => setF({ ...f, unit: e.target.value })}><Opts list={['Count', 'Tonnes', 'Percent', 'Naira million', 'Naira thousand']} /></select></label></div>
      <div className="two"><label>Weekly goal<input type="number" step="any" inputMode="decimal" value={f.goal} onChange={e => setF({ ...f, goal: e.target.value })} /></label>
        <label>Goal type<select value={f.goal_type} onChange={e => setF({ ...f, goal_type: e.target.value })}><option>At least</option><option>At most</option></select></label></div>
      <div className="two"><label>Data source<select value={f.source} onChange={e => setF({ ...f, source: e.target.value })}><option value="Manual">Entered by the owner</option><option value="Auto">Auto from ERPNext</option></select></label>
        <label>Quarter to date<select value={f.aggregate} onChange={e => setF({ ...f, aggregate: e.target.value })}><option>Sum</option><option>Average</option><option>Last</option></select></label></div>
      <label>Depends on clean-up (tracks only once these are verified)
        <select multiple value={f.depends_on} style={{ minHeight: 120 }} onChange={e => setF({ ...f, depends_on: [...e.target.selectedOptions].map(o => o.value) })}>
          {(st.cleanup || []).filter((x: any) => !x.is_proof_check).map((x: any) => <option key={x.name} value={x.name}>{x.title}</option>)}</select></label>
      <button className="pri" disabled={!f.title.trim() || f.goal === ''} onClick={async () => { if (await act('api.tools.add_measurable', f, 'Measurable added.')) setF(blank) }}>Add measurable</button>
      <p className="m" style={{ margin: '8px 0 0' }}>Auto numbers need their ERPNext query set by the Admin (auto method) before they fill.</p>
    </div>}
    <ul className="lst">{ms.length ? ms.map((m: any) => <li key={m.name}><div className="hd"><div><div className="t">{m.title}</div>
      <div className="m">{m.owner_member} · {goalText(m)} · {m.source === 'Auto' ? 'auto from ERPNext' : 'entered by owner'}</div></div>
      {can.leader(st) && <button className="lk" onClick={() => act('api.tools.delete_measurable', { measurable: m.name })}>Remove</button>}</div></li>) : <li className="m">No measurables yet.</li>}</ul>
    <h3 style={{ marginTop: 22 }}>Data clean-up</h3>
    <p className="m">Agree what needs putting right in the data before the numbers can be trusted. Auto numbers start tracking only when the clean-up they depend on is verified. This runs alongside, and carries on after sign-off.</p>
    <AddCleanup />
    <ul className="lst">{(st.cleanup || []).length ? (st.cleanup || []).map((x: any) => <CleanupRow key={x.name} x={x} />) : <li className="m">No clean-up items yet.</li>}</ul>
  </>
}

export function Scorecard() {
  const { st, act, scope, setSheet } = useApp()
  if (st.step === 4) return <Builder />
  const W = weeks(), lw = lastWeek()
  const all = st.measurables || []
  const rows = all.filter((m: any) => scope === 'all' || m.owner_member === st.me.name)
  const red = rows.filter((m: any) => status(m, val(m, lw)) === 'r').length
  const miss = rows.filter((m: any) => m.ready && val(m, lw) === null).length
  const trk = all.filter((m: any) => m.ready).length
  const qtd = (m: any) => {
    const q = m.entries.filter((e: any) => e.week_start >= (st.quarter.start || '') && e.value !== null).map((e: any) => e.value)
    if (!q.length) return null
    const s = q.reduce((a: number, b: number) => a + b, 0)
    return m.aggregate === 'Last' ? q[q.length - 1] : m.aggregate === 'Average' ? s / q.length : s
  }
  return <>
    <div className="row sp"><h2>Scorecard</h2><ScopeTog /></div>
    <p className="sub">{trk} of {all.length} measurables tracking. Tap a measurable for its trend or to enter a number.</p>
    <div className="kpis"><div><b>{red}</b><span>off goal last week</span></div><div><b>{miss}</b><span>missing</span></div><div><b>{trk}/{all.length}</b><span>tracking</span></div></div>
    {can.leader(st) && miss > 0 && <button style={{ margin: '-6px 0 16px' }} onClick={() => act('api.tools.remind_missing', {}, 'Reminders sent on WhatsApp.')}>Remind owners of {miss} missing numbers on WhatsApp</button>}
    <div className="narrow mcs">{rows.map((m: any) => {
      const v = val(m, lw), s = status(m, v), mx = Math.max(...m.entries.map((e: any) => e.value || 0), m.goal || 0) || 1
      return <button key={m.name} className={'mc ' + s} onClick={() => setSheet({ k: 'tr', m: m.name })}>
        <div className="hd"><div><div className="t">{m.title}</div><div className="m">{m.owner_member} · {goalText(m)}</div></div>
          <div className="v">{!m.ready ? <span className="tag wt">Not tracking yet</span> : v === null ? 'Missing' : fmt(m, v)}</div></div>
        <div className="spk">{W.map(w => { const x = val(m, w); return <i key={w} className={status(m, x)} style={{ height: `${(x || 0) / mx * 100}%` }} /> })}</div></button>
    })}</div>
    <div className="wide scroll"><table className="sc"><thead><tr><th>Measurable</th><th>Who</th><th>Goal</th>{W.map(w => <th key={w} className={w === lw ? 'cur' : ''}>{fd(w).slice(4)}</th>)}<th>Q to date</th></tr></thead>
      <tbody>{rows.map((m: any) => <tr key={m.name}><th><button className="lk" onClick={() => setSheet({ k: 'tr', m: m.name })}>{m.title}</button>
        <small>{m.source}{!m.ready && <> · <span className="wt">not tracking yet</span></>}</small></th><td>{m.owner_member}</td><td>{goalText(m)}</td>
        {W.map(w => { const v = val(m, w), e = m.entries.find((x: any) => x.week_start === w); return <td key={w} className={w === lw ? 'cur' : ''}>
          <button className={'c ' + status(m, v)} onClick={() => setSheet({ k: 'cell', m: m.name, w })}>{v === null ? '—' : fmt(m, v)}{e?.entry_source === 'Override' && <i>O</i>}</button></td> })}
        <td className="q">{fmt(m, qtd(m)) || '—'}</td></tr>)}</tbody></table></div>
    {can.leader(st) && <><h3 style={{ marginTop: 22 }}>Data clean-up</h3><ul className="lst">{(st.cleanup || []).map((x: any) => <CleanupRow key={x.name} x={x} />)}</ul></>}
  </>
}
