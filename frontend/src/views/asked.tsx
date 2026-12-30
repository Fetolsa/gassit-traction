import { useState } from 'react'
import { call } from '../api'
import { useApp } from '../ctx'

/* Questions a meeting asks someone to answer beforehand: they answer here; the others read the answers. */
export function Asked({ p, target }: { p: any; target: string }) {
  const { st, toast } = useApp()
  const me = st.me.name
  const [drafts, setDrafts] = useState<Record<string, string>>({})
  const [saved, setSaved] = useState<Record<string, string>>(p.asked?.[me]?.answers || {})
  if (!p.asked || !Object.keys(p.asked).length) return null
  const save = async (i: number) => {
    const text = drafts[i] ?? saved[i] ?? ''
    try { const r = await call('api.hub.meet_answer', { target, idx: i, text }); setSaved({ ...saved, [i]: text }); toast(r.left ? `Saved. ${r.left} to go.` : 'All answered. Thank you; the others can read them now.') }
    catch (e: any) { toast(e.message, 'Answers', true) }
  }
  return <>{Object.entries(p.asked).map(([who, v]: any) => who === me ? <div key={who}>
    <h4>Your questions to answer before the meeting</h4>
    <p className="m">Short answers are fine. Each one saves on its own; you can come back and change it.</p>
    {v.questions.map((q: string, i: number) => <label key={i} style={{ display: 'block', marginTop: 10 }}><b>{i + 1}.</b> {q}
      <textarea value={drafts[i] ?? saved[i] ?? ''} onChange={e => setDrafts({ ...drafts, [i]: e.target.value })} style={{ minHeight: 80 }} />
      <button disabled={(drafts[i] ?? saved[i] ?? '') === (saved[i] ?? '')} onClick={() => save(i)}>{saved[i] ? 'Save change' : 'Save'}</button>
      {saved[i] && (drafts[i] === undefined || drafts[i] === saved[i]) && <span className="m"> Saved</span>}</label>)}
  </div> : <div key={who}>
    <h4>{who}'s answers ({Object.values(v.answers).filter(Boolean).length} of {v.questions.length})</h4>
    <ol>{v.questions.map((q: string, i: number) => <li key={i} style={{ marginBottom: 8 }}><span className="m">{q}</span><div style={{ whiteSpace: 'pre-wrap' }}>{v.answers[i] || <i className="m">Not answered yet</i>}</div></li>)}</ol>
  </div>)}</>
}
