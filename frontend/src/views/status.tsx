import { useEffect, useState } from 'react'
import { call } from '../api'
import { useApp } from '../ctx'
import { fd } from '../util'

/* Where we are: the six EOS components and the app's steps, measured from the app, plus what the team keeps by hand. */
const PILL: Record<string, string> = { 'Done': 'ok', 'In progress': 'warn', 'Drafted': 'warn', 'Listed': 'warn', 'Current': 'warn', 'Not started': '', 'Ahead': '' }

export function Status() {
  const { toast } = useApp()
  const [o, setO] = useState<any>(null), [edit, setEdit] = useState(false)
  const load = () => call('api.status.overview').then(setO).catch((e: any) => toast(e.message, 'Where we are', true))
  useEffect(() => { load() }, [])  // eslint-disable-line react-hooks/exhaustive-deps
  if (!o) return <p className="m">Loading…</p>
  const n = o.notes || {}
  return <>
    <h2>Where we are</h2>
    <p className="sub">Step {o.step} of {o.of}: {o.step_name}. Measured from the app as of {o.as_of.slice(11)} today{n.updated ? `; notes updated ${fd(n.updated.at.slice(0, 10))}` : ''}.</p>

    <div className="card"><h3>The gaps</h3>
      {n.blocker && <p><b>The blocker:</b> {n.blocker}</p>}
      <ol>{o.gaps.map((g: string) => <li key={g}>{g}</li>)}</ol></div>

    <div className="card"><h3>The six EOS components</h3>
      <div className="scroll"><table className="gw"><thead><tr><th>Component</th><th>Status</th><th>Where we are</th><th>What is missing</th></tr></thead>
        <tbody>{o.components.map((c: any) => <tr key={c.key}><th>{c.name}<div className="m" style={{ fontWeight: 400 }}>{c.tools}</div></th>
          <td><span className={'tag ' + (PILL[c.state] || '')}>{c.state}</span></td><td>{c.now}</td><td>{c.gap || '—'}</td></tr>)}</tbody></table></div></div>

    <div className="card"><h3>The steps</h3>
      <div className="scroll"><table className="gw"><thead><tr><th>Step</th><th>Status</th></tr></thead>
        <tbody>{o.journey.map((j: any) => <tr key={j.n}><th>{j.n}. {j.name}</th>
          <td><span className={'tag ' + (PILL[j.state] || '')}>{j.state}</span>{j.signed ? <span className="m"> signed off {fd(j.signed)}</span> : ''}</td></tr>)}</tbody></table></div>
      <p className="m"><a href="#journey">Open the journey</a> to see each step's checklist.</p></div>

    {(n.next?.length > 0) && <div className="card"><h3>Next steps, in order</h3><ol>{n.next.map((x: string) => <li key={x}>{x}</li>)}</ol></div>}

    {(n.decided?.length > 0 || n.open?.length > 0) && <div className="card">
      {n.decided?.length > 0 && <><h3>Decided</h3><ul>{n.decided.map((x: string) => <li key={x}>{x}</li>)}</ul></>}
      {n.open?.length > 0 && <><h3>Still open</h3><ul>{n.open.map((x: string) => <li key={x}>{x}</li>)}</ul><p className="m">Each is on <a href="#issues">Problems to solve</a>.</p></>}</div>}

    {n.conflicts?.rows?.length > 0 && <div className="card"><h3>Where the meetings disagree</h3>
      <p className="m">To settle into one version before the plan is signed.</p>
      <div className="scroll"><table className="gw"><thead><tr>{n.conflicts.cols.map((c: string) => <th key={c}>{c}</th>)}</tr></thead>
        <tbody>{n.conflicts.rows.map((r: string[]) => <tr key={r[0]}>{r.map((x, i) => i ? <td key={i}>{x}</td> : <th key={i}>{x}</th>)}</tr>)}</tbody></table></div></div>}

    <div className="card"><h3>Meetings so far</h3>
      <ul className="lst">{o.meetings.map((m: any, i: number) => <li key={i}><div className="t">{fd(m.date)} · {m.title}{m.minutes ? ` (${m.minutes} min recorded)` : m.recorded === false ? ' (not recorded)' : ''}</div>
        {m.who && <div className="m">{m.who}</div>}{m.summary && <div className="m">{m.summary}</div>}</li>)}</ul></div>

    {o.can_edit && <div className="card">{!edit ? <button onClick={() => setEdit(true)}>Edit the notes (blocker, next steps, decided, open, conflicts, meetings)</button>
      : <NotesEditor n={n} done={() => { setEdit(false); load() }} />}</div>}
  </>
}

const lines = (s: string) => s.split('\n').map(x => x.trim()).filter(Boolean)
function NotesEditor({ n, done }: { n: any; done: () => void }) {
  const { toast } = useApp()
  const [f, setF] = useState({
    blocker: n.blocker || '', next: (n.next || []).join('\n'), decided: (n.decided || []).join('\n'), open: (n.open || []).join('\n'),
    conflicts: [(n.conflicts?.cols || []).join(' | '), ...(n.conflicts?.rows || []).map((r: string[]) => r.join(' | '))].join('\n'),
    meetings: (n.meetings || []).map((m: any) => [m.date, m.title, m.who || '', m.summary || ''].join(' | ')).join('\n') })
  const save = async () => {
    const c = lines(f.conflicts).map(l => l.split('|').map(x => x.trim()))
    const notes = { blocker: f.blocker.trim(), next: lines(f.next), decided: lines(f.decided), open: lines(f.open),
      conflicts: c.length ? { cols: c[0], rows: c.slice(1) } : null,
      meetings: lines(f.meetings).map(l => { const [date, title, who, summary] = l.split('|').map(x => x.trim()); return { date, title, who, summary } }) }
    try { await call('api.status.save_notes', { notes }); toast('Saved. Everyone sees it now.'); done() } catch (e: any) { toast(e.message, 'Where we are', true) }
  }
  const T = (k: keyof typeof f, label: string, hint: string, h = 120) => <label>{label} <span className="m">({hint})</span>
    <textarea value={f[k]} style={{ minHeight: h }} onChange={e => setF({ ...f, [k]: e.target.value })} /></label>
  return <>
    {T('blocker', 'The blocker', 'one sentence', 60)}
    {T('next', 'Next steps', 'one per line, in order')}
    {T('decided', 'Decided', 'one per line')}
    {T('open', 'Still open', 'one per line')}
    {T('conflicts', 'Where the meetings disagree', 'first line = column headings; then one row per line; columns split with |', 160)}
    {T('meetings', 'Meetings held outside the app', 'date (YYYY-MM-DD) | title | who | what it settled')}
    <div className="row"><button className="pri" onClick={save}>Save</button><button className="lk" onClick={done}>Cancel</button></div></>
}

/* Home: a one-line pointer to the page. */
export function StatusCard() {
  const [o, setO] = useState<any>(null)
  useEffect(() => { call('api.status.overview').then(setO).catch(() => {}) }, [])
  if (!o) return null
  return <div className="card" style={{ gridColumn: '1/-1' }}>
    <div className="hd"><h3 style={{ margin: 0 }}>Where we are</h3><a className="lk" href="#status">See it all</a></div>
    <p style={{ margin: '6px 0' }}>Step {o.step} of {o.of}: <b>{o.step_name}</b>. {o.gaps.length} gap{o.gaps.length === 1 ? '' : 's'} to close{o.gaps[0] ? `, first: ${o.gaps[0].toLowerCase()}` : ''}.</p>
    <div className="row" style={{ flexWrap: 'wrap', gap: 6 }}>{o.components.map((c: any) => <span key={c.key} className={'tag ' + (PILL[c.state] || '')}>{c.name}: {c.state}</span>)}</div>
  </div>
}
