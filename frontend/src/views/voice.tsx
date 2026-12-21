import { useEffect, useRef, useState } from 'react'
import { call } from '../api'
import { useApp } from '../ctx'

/* Voice answers and meeting recordings. Audio goes to Gassit's own server and is transcribed there. */

const MIMES = ['audio/webm;codecs=opus', 'audio/webm', 'audio/mp4', 'audio/ogg;codecs=opus']
const pickMime = () => { try { return MIMES.find(m => (window as any).MediaRecorder?.isTypeSupported?.(m)) || '' } catch { return '' } }
export const canRecord = () => typeof window !== 'undefined' && !!(navigator.mediaDevices?.getUserMedia) && 'MediaRecorder' in window
const b64 = (b: Blob) => new Promise<string>((ok, no) => { const r = new FileReader(); r.onload = () => ok(String(r.result)); r.onerror = no; r.readAsDataURL(b) })
const mmss = (s: number) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`
const store = { get: (k: string) => { try { return localStorage.getItem(k) } catch { return null } }, set: (k: string, v: string) => { try { localStorage.setItem(k, v) } catch { /* ignore */ } } }
const micError = (e: any) => e?.name === 'NotAllowedError' ? 'Microphone blocked. Allow the microphone for this site in your browser settings.' : (e?.message || 'Could not start recording.')

/** Hold the screen awake while recording, where the phone allows it. */
async function keepAwake() { try { return await (navigator as any).wakeLock?.request('screen') } catch { return null } }

/* ---------------- One question, answered by voice ---------------- */
export function VoiceAnswer({ session, question, onText }: { session: string; question: string; onText: (t: string) => void }) {
  const { toast } = useApp()
  const [state, setState] = useState<'idle' | 'rec' | 'up' | 'work'>('idle')
  const [secs, setSecs] = useState(0)
  const rec = useRef<MediaRecorder | null>(null), parts = useRef<Blob[]>([]), timer = useRef<number>(), stream = useRef<MediaStream | null>(null), lock = useRef<any>(null)
  const [job, setJob] = useState<string | null>(null)

  // Pick up a recording still being transcribed (or finished while away)
  useEffect(() => {
    call('api.voice.my_answers', { session }).then((rows: any[]) => {
      const mine = rows.filter(r => r.question === question)
      const done = JSON.parse(store.get('gw-voice-used') || '[]') as string[]
      for (const r of mine) {
        if (r.status === 'Done' && r.text && !done.includes(r.name)) { use(r.name, r.text) }
        if (['Queued', 'Transcribing', 'Tidying'].includes(r.status)) { setJob(r.name); setState('work') }
      }
    }).catch(() => {})
  }, [session, question])  // eslint-disable-line react-hooks/exhaustive-deps

  const use = (name: string, text: string) => {
    const done = JSON.parse(store.get('gw-voice-used') || '[]') as string[]
    if (done.includes(name)) return
    store.set('gw-voice-used', JSON.stringify([...done, name].slice(-50)))
    onText(text)
  }

  useEffect(() => {
    if (!job) return
    const t = window.setInterval(async () => {
      try {
        const r = await call('api.voice.answer_status', { name: job })
        if (r.status === 'Done') { clearInterval(t); setJob(null); setState('idle'); if (r.text) { use(job, r.text); toast('Your spoken answer is in the box. Check it and edit if needed.') } else toast('Nothing could be heard in that recording.', 'Voice answer', true) }
        if (r.status === 'Failed') { clearInterval(t); setJob(null); setState('idle'); toast('That recording could not be transcribed. Try again or type the answer.', 'Voice answer', true) }
      } catch { /* keep trying */ }
    }, 4000)
    return () => clearInterval(t)
  }, [job])  // eslint-disable-line react-hooks/exhaustive-deps

  const start = async () => {
    try {
      const s = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } })
      stream.current = s; parts.current = []
      const mime = pickMime()
      const r = new MediaRecorder(s, { ...(mime ? { mimeType: mime } : {}), audioBitsPerSecond: 32000 })
      r.ondataavailable = e => { if (e.data.size) parts.current.push(e.data) }
      r.start(); rec.current = r; lock.current = await keepAwake()
      setSecs(0); setState('rec')
      timer.current = window.setInterval(() => setSecs(x => { if (x + 1 >= 600) stop(); return x + 1 }), 1000)
    } catch (e: any) { toast(micError(e), 'Voice answer', true) }
  }
  const finish = () => new Promise<Blob>(ok => {
    const r = rec.current!; r.onstop = () => ok(new Blob(parts.current, { type: r.mimeType || 'audio/webm' })); r.stop()
    clearInterval(timer.current); stream.current?.getTracks().forEach(t => t.stop()); lock.current?.release?.()
  })
  const stop = async () => {
    if (!rec.current || rec.current.state === 'inactive') return
    const blob = await finish(); setState('up')
    try {
      const r = await call('api.voice.answer_upload', { session, question, audio: await b64(blob), mime: blob.type })
      setJob(r.name); setState('work')
    } catch (e: any) { setState('idle'); toast(e.message || 'Upload failed. Try again.', 'Voice answer', true) }
  }
  const cancel = async () => { if (rec.current && rec.current.state !== 'inactive') await finish(); setState('idle') }

  if (!canRecord()) return null
  return <div className="va">
    {state === 'idle' && <button type="button" className="lk mic" onClick={start}><Mic />Answer by voice</button>}
    {state === 'rec' && <><span className="dot" /><b>{mmss(secs)}</b><span className="m">Speak your answer</span>
      <button type="button" className="pri" onClick={stop}>Done</button><button type="button" className="lk" onClick={cancel}>Cancel</button></>}
    {state === 'up' && <span className="m"><span className="spin" /> Sending…</span>}
    {state === 'work' && <span className="m"><span className="spin" /> Turning your voice note into text on Gassit's server. You can carry on with other questions.</span>}
  </div>
}

const Mic = () => <svg viewBox="0 0 24 24" aria-hidden="true" className="micic"><path d="M12 3a3 3 0 0 0-3 3v6a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3zM5 11a7 7 0 0 0 14 0M12 18v3" /></svg>

/* ---------------- A meeting, recorded on one device ---------------- */
export function MeetingRecorder({ target, label, quiet, reviewOnly }: { target: string; label: string; quiet?: boolean; reviewOnly?: boolean }) {
  const { st, toast, refresh } = useApp()
  const [list, setList] = useState<any[]>([])
  const [recName, setRecName] = useState<string | null>(null)
  const [secs, setSecs] = useState(0), [pending, setPending] = useState(0), [accurate, setAccurate] = useState(false)
  const rec = useRef<MediaRecorder | null>(null), stream = useRef<MediaStream | null>(null), timer = useRef<number>(), lock = useRef<any>(null)
  const queue = useRef<Blob[]>([]), seq = useRef(0), sending = useRef(false), nameRef = useRef<string | null>(null)
  const load = () => call('api.voice.meetings', { target }).then(setList).catch(() => {})
  useEffect(() => { load(); const t = window.setInterval(load, 20000); return () => clearInterval(t) }, [target])  // eslint-disable-line react-hooks/exhaustive-deps

  const pump = async () => {
    if (sending.current) return
    sending.current = true
    while (queue.current.length && nameRef.current) {
      const blob = queue.current[0]
      try {
        await call('api.voice.meeting_chunk', { name: nameRef.current, seq: seq.current, audio: await b64(blob), mime: blob.type })
        queue.current.shift(); seq.current++; setPending(queue.current.length)
      } catch { await new Promise(r => setTimeout(r, 5000)) }  // poor signal: keep the part and retry
    }
    sending.current = false
  }
  const start = async () => {
    try {
      const s = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } })
      const r0 = await call('api.voice.meeting_start', { target })
      stream.current = s; nameRef.current = r0.name; setRecName(r0.name); seq.current = 0; queue.current = []
      const mime = pickMime()
      const r = new MediaRecorder(s, { ...(mime ? { mimeType: mime } : {}), audioBitsPerSecond: 32000 })
      r.ondataavailable = e => { if (e.data.size) { queue.current.push(e.data); setPending(queue.current.length); pump() } }
      r.start(30000); rec.current = r; lock.current = await keepAwake()
      setSecs(0); timer.current = window.setInterval(() => setSecs(x => x + 1), 1000)
      load()
    } catch (e: any) { stream.current?.getTracks().forEach(t => t.stop()); toast(e?.name ? micError(e) : (e.message || 'Could not start.'), 'Recording', true) }
  }
  const stop = async () => {
    const r = rec.current; if (!r) return
    await new Promise<void>(ok => { r.onstop = () => ok(); r.stop() })
    clearInterval(timer.current); stream.current?.getTracks().forEach(t => t.stop()); lock.current?.release?.()
    await pump()
    while (queue.current.length) { await new Promise(r2 => setTimeout(r2, 2000)); await pump() }
    try { await call('api.voice.meeting_stop', { name: nameRef.current, model: accurate ? 'medium' : 'small' }); toast('Recording saved. The transcript and notes are being prepared on Gassit\u2019s server; you\u2019ll get a notification.') }
    catch (e: any) { toast(e.message, 'Recording', true) }
    rec.current = null; nameRef.current = null; setRecName(null); load()
  }
  useEffect(() => () => { if (rec.current && rec.current.state !== 'inactive') rec.current.stop() }, [])

  const [open, setOpen] = useState(false)
  if (!st.me.leader) return null
  const someoneElse = list.find(x => x.status === 'Recording' && x.name !== recName)
  const needs = (x: any) => x.status === 'Recording' || ['Queued', 'Transcribing', 'Tidying'].includes(x.status) ||
    (x.status === 'Done' && [...(x.notes?.todos || []), ...(x.notes?.issues || []), ...(x.notes?.headlines || [])].some((i: any) => !(x.accepted || []).includes(i.id)))
  if (quiet && !recName && !open) {
    const show = list.filter(needs)
    return <>{show.filter(x => x.status !== 'Recording').map(x => <div className="card" key={x.name}><h3 style={{ margin: 0 }}>Notes to check</h3><RecordingNotes r={x} onChange={() => { load(); refresh() }} /></div>)}
      {!reviewOnly && <button className="lk" style={{ margin: '0 0 12px' }} onClick={() => setOpen(true)}>Recording {label}?</button>}</>
  }
  return <div className="card">
    <div className="hd"><h3 style={{ margin: 0 }}>Record {label}</h3>{recName && <span className="tag warn"><span className="dot" />Recording</span>}</div>
    <p className="m">One phone or laptop records for everyone. The audio goes only to Gassit's own server, where it is turned into text; nothing is sent to an outside transcription service. Tell everyone before you start.</p>
    {!recName && !someoneElse && canRecord() && <button className="pri" onClick={start}>Start recording</button>}
    {!canRecord() && <p className="m">This browser can't record. Use Chrome on Android or a laptop, or Safari on a recent iPhone.</p>}
    {someoneElse && !recName && <p className="m">{someoneElse.member} is recording this meeting now.</p>}
    {recName && <><p style={{ margin: '8px 0' }}><b>{mmss(secs)}</b> <span className="m">{pending ? `· ${pending} part${pending > 1 ? 's' : ''} waiting to send` : '· saved as it goes'}</span></p>
      <p className="m">Keep this screen open and the phone plugged in. If the screen locks, recording may pause.</p>
      <label className="ck" style={{ color: 'var(--ink)' }}><input type="checkbox" checked={accurate} onChange={e => setAccurate(e.target.checked)} /> More accurate transcript (takes about twice as long)</label>
      <button className="pri" onClick={stop}>Stop and make the notes</button></>}
    {(quiet ? list.filter(needs) : list).filter(x => x.status !== 'Recording').map(x => <RecordingNotes key={x.name} r={x} onChange={() => { load(); refresh() }} />)}
  </div>
}

function RecordingNotes({ r, onChange }: { r: any; onChange: () => void }) {
  const { st, toast } = useApp()
  const [pick, setPick] = useState<Record<string, any>>({})
  const [tx, setTx] = useState<string | null>(null)
  const when = new Date(String(r.creation).replace(' ', 'T')).toLocaleString(undefined, { weekday: 'short', day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' })
  const head = <div className="t">{r.title} · {when}{r.duration ? ` · ${Math.round(r.duration / 60)} min` : ''}</div>
  if (r.status !== 'Done') return <div className="rn">{head}<p className="m">{r.status === 'Failed' ? `Could not be transcribed: ${r.error || 'unknown error'}` : r.status === 'Queued' ? 'Waiting its turn on the server…' : r.status === 'Transcribing' ? 'Turning speech into text on Gassit\u2019s server…' : 'Drafting the notes…'}</p></div>
  const n = r.notes || {}, acc: string[] = r.accepted || []
  const items = [...(n.todos || []), ...(n.issues || []), ...(n.headlines || [])].filter((i: any) => !acc.includes(i.id))
  const toggle = (i: any) => setPick(p => { const c = { ...p }; if (c[i.id]) delete c[i.id]; else c[i.id] = { ...i }; return c })
  const add = async () => {
    try { const res = await call('api.voice.meeting_accept', { name: r.name, items: Object.values(pick) }); toast(`Added ${res.added} to the app.`); setPick({}); onChange() }
    catch (e: any) { toast(e.message, 'Not added', true) }
  }
  const T: Record<string, string> = { todo: '7-day action', issue: 'Problem to solve', headline: 'Headline' }
  return <div className="rn">{head}
    {n.summary && <p style={{ margin: '6px 0' }}>{n.summary}</p>}
    {items.length ? <><p className="m">Tick what's right, fix the owner, then add. Nothing goes in until you do.</p>
      <ul className="lst">{items.map((i: any) => <li key={i.id}><label className="ck" style={{ color: 'var(--ink)', alignItems: 'flex-start' }}>
        <input type="checkbox" checked={!!pick[i.id]} onChange={() => toggle(i)} />
        <span><span className="tag">{T[i.type]}</span> {i.text}{i.when ? <span className="m"> · at {i.when}</span> : null}
          {pick[i.id] && i.type !== 'headline' && <select style={{ marginTop: 6 }} value={pick[i.id].owner || ''} onChange={e => setPick(p => ({ ...p, [i.id]: { ...p[i.id], owner: e.target.value } }))} aria-label="Owner">
            <option value="">Owner: me</option>{st.leaders.map((l: string) => <option key={l} value={l}>{l}</option>)}</select>}</span></label></li>)}</ul>
      <div className="row"><button className="pri" disabled={!Object.keys(pick).length} onClick={add}>Add {Object.keys(pick).length || ''} to the app</button>
        <button className="lk" onClick={async () => { await call('api.voice.meeting_dismiss', { name: r.name }); toast('Cleared.'); onChange() }}>{Object.keys(pick).length ? 'Clear the rest' : 'None needed'}</button></div></>
      : <p className="m">{acc.length ? 'All the drafted items have been added.' : 'No actions or problems were found in this recording.'}</p>}
    <div style={{ marginTop: 8 }}>{tx === null ? <button className="lk" onClick={async () => { try { setTx((await call('api.voice.transcript', { name: r.name })).text || '') } catch (e: any) { toast(e.message, 'Transcript', true) } }}>Read the transcript</button>
      : <details open><summary className="m">Transcript</summary><p className="m" style={{ whiteSpace: 'pre-wrap' }}>{tx || 'Empty.'}</p></details>}</div>
  </div>
}
