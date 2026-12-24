import { useEffect, useState } from 'react'
import { call } from '../api'
import { useApp } from '../ctx'

/* A review every leader answers once: confirm no changes, or suggest a change (it goes on the meeting's list). */
export function ReviewCard() {
  const { st, toast, refresh } = useApp()
  const [r, setR] = useState<any>(null), [open, setOpen] = useState(false), [note, setNote] = useState(''), [show, setShow] = useState(false)
  const load = () => call('api.hub.review').then(setR).catch(() => {})
  useEffect(() => { load() }, [])
  if (!st.me.leader || !r) return null
  const done = Object.keys(r.answers || {}), left = r.who.filter((m: string) => !done.includes(m))
  const send = async (answer: string) => {
    try { await call('api.hub.review_answer', { answer, note }); toast(answer === 'ok' ? 'Thanks, recorded: no changes.' : 'Thanks. Your change is on the list for the meeting.'); setOpen(false); setNote(''); load(); refresh() }
    catch (e: any) { toast(e.message, 'Review', true) }
  }
  return <div className="card" id="review" style={{ gridColumn: '1/-1' }}>
    <div className="hd"><h3 style={{ margin: 0 }}>{r.title[0].toUpperCase() + r.title.slice(1)}</h3><span className="tag">{done.length} of {r.who.length} reviewed</span></div>
    <p className="m">{r.intro}</p>
    {!r.open && <p className="m">Review closed at {r.due_text}. Anything new goes on the problems list.</p>}
    {!r.open && done.filter((k: string) => r.answers[k].note).map((k: string) => <p key={k} style={{ margin: '2px 0' }}><b>{k}</b>: “{r.answers[k].note}”</p>)}
    {r.author && r.open && <p className="m">You are not asked to review this. {done.length ? 'Answers so far:' : 'No answers yet.'}</p>}
    {r.author && r.open && done.map((k: string) => <p key={k} style={{ margin: '2px 0' }}><b>{k}</b>: {r.answers[k].answer === 'ok' ? 'no changes' : `“${r.answers[k].note}”`}</p>)}
    {r.author && left.length > 0 && <p className="m">Waiting for {left.join(', ')} (answers close {r.due_text}).</p>}
    {(show || !r.mine || !r.open) && r.sections.map(([h, t]: string[]) => <div key={h} style={{ marginTop: 10 }}><b>{h}</b><div style={{ whiteSpace: 'pre-wrap' }}>{t}</div></div>)}
    {r.mine ? <p style={{ marginTop: 12 }}>You {r.mine.answer === 'ok' ? 'confirmed no changes' : `suggested: “${r.mine.note}”`}. {left.length ? `Waiting for ${left.join(', ')}.` : 'Everyone has reviewed.'}
      {' '}<button className="lk" onClick={() => setShow(!show)}>{show ? 'Hide the draft' : 'See the draft'}</button>
      {r.open && <> · <button className="lk" onClick={() => setOpen(true)}>Add another change</button></>}</p>
      : !r.open ? <p className="m">The review closed at {r.due_text}. Raise anything in the meeting.</p> : null}
    {r.open && !r.author && (!r.mine || open) && <div className="mt">
      {!open ? <div className="row"><button className="pri" onClick={() => send('ok')}>No changes</button><button onClick={() => setOpen(true)}>Suggest a change</button></div>
        : <><label>What would you change, and why?<textarea value={note} maxLength={1000} onChange={e => setNote(e.target.value)} placeholder="e.g. 95 t/month by March is too low; we did 60 t in November" /></label>
          <div className="row"><button className="pri" disabled={note.trim().length < 5} onClick={() => send('change')}>Send</button><button className="lk" onClick={() => setOpen(false)}>Cancel</button></div></>}
      <p className="m" style={{ marginTop: 6 }}>Please answer by {r.due_text}. Changes go on the list for the meeting.</p></div>}
  </div>
}
