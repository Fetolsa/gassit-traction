import { Status } from './views/status'
import { CallBar, ScreenView } from './views/call'
import { Quarter } from './views/quarter'
import { useCallback, useEffect, useRef, useState } from 'react'
import { call, login, logout, user } from './api'
import { C, Ctx, Sheet, can } from './ctx'
import { Flame, Lock, Wordmark, chime, prime } from './views/common'
import { Home, Journey, LockedView, Team, Waiting } from './views/journey'
import { AC, Rocks } from './views/foundation'
import { Issues, L10, Todos } from './views/meeting'
import { Scorecard } from './views/scorecard'
import { People, Process, Vto } from './views/vision'
import { Calendar, Messages, More, SheetView } from './views/misc'
import { AuthShell, Forgot, PasswordInput, SetPassword, Settings } from './views/account'
import { PasskeySignIn, PhoneSetup, markPasswordSignIn } from './views/passkey'
import { Tour } from './views/tour'

const VIEWS: Record<string, () => JSX.Element> = { status: Status,
  home: Home, journey: Journey, team: Team, ac: AC, rocks: Rocks, l10: L10, issues: Issues, todos: Todos,
  scorecard: Scorecard, vto: Vto, quarter: Quarter, people: People, calendar: Calendar, messages: Messages, process: Process, more: More, settings: Settings,
}
const NAVT: [string, string][] = [['home', 'Home'], ['status', 'Where we are'], ['journey', 'Journey'], ['team', 'Team'], ['ac', 'Who does what'], ['rocks', '90-day priorities'], ['l10', 'Weekly meeting'], ['quarter', 'Quarterly review'],
  ['issues', 'Problems to solve'], ['todos', '7-day actions'], ['scorecard', 'Weekly numbers'], ['vto', 'Vision and plan'], ['people', 'Values check'], ['calendar', 'Calendar'], ['messages', 'Messages'], ['process', 'How we do things']]
const LEADER_ONLY = ['status', 'team', 'ac', 'vto', 'people', 'process', 'quarter']
const NAVB: [string, string, string][] = [
  ['home', 'Home', 'M3 11l9-7 9 7v9a1 1 0 0 1-1 1h-5v-6h-6v6H4a1 1 0 0 1-1-1z'],
  ['journey', 'Journey', 'M7 18h6a3 3 0 0 0 0-6h-2a3 3 0 0 1 0-6h6M5 18m-2 0a2 2 0 1 0 4 0a2 2 0 1 0-4 0M19 6m-2 0a2 2 0 1 0 4 0a2 2 0 1 0-4 0'],
  ['scorecard', 'Weekly numbers', 'M4 20V10M10 20V4M16 20v-7M22 20H2'],
  ['calendar', 'Calendar', 'M3 5h18v16H3zM3 10h18M8 3v4M16 3v4'],
  ['more', 'More', 'M5 12h.01M12 12h.01M19 12h.01'],
]

function Login() {
  const [email, setEmail] = useState(''), [pw, setPw] = useState(''), [err, setErr] = useState(''), [busy, setBusy] = useState(false)
  const [forgot, setForgot] = useState(() => /\/forgot\/?$/.test(location.pathname))
  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!email || !pw) { setErr('Enter your email and password.'); return }
    setBusy(true); setErr('')
    try { await login(email.trim(), pw); markPasswordSignIn(); location.reload() } catch (x: any) { setErr(x.message); setBusy(false) }
  }
  if (forgot) return <Forgot initial={email} back={() => setForgot(false)} />
  return (
    <AuthShell title="Sign in" sub="Use the email your invite was sent to.">
      <form onSubmit={submit} noValidate>
        <PasskeySignIn onError={setErr} />
        <label htmlFor="em">Email<input id="em" type="email" autoComplete="username" inputMode="email" value={email} onChange={e => setEmail(e.target.value)} /></label>
        <label htmlFor="pw">Password<PasswordInput id="pw" autoComplete="current-password" value={pw} onChange={setPw} /></label>
        <p className="err">{err}</p>
        <button className="pri big" type="submit" disabled={busy}>{busy ? 'Signing in…' : 'Sign in'}</button>
        <p className="auth-alt"><a href="#" onClick={e => { e.preventDefault(); setErr(''); setForgot(true) }}>Forgot your password?</a></p>
      </form>
    </AuthShell>
  )
}

export default function App() {
  const [st, setSt] = useState<any>(null)
  const [err, setErr] = useState('')
  const [view, setView] = useState(() => location.hash.slice(1) || 'home')
  const [sheet, setSheet] = useState<Sheet>(null)
  const [scope, setScope] = useState<'me' | 'all'>('all')
  const [busy, setBusy] = useState(false)
  const [t, setT] = useState<{ text: string; sub: string; err: boolean } | null>(null)
  const th = useRef<number>()

  const toast = useCallback((text: string, sub = 'Gassit', e = false) => {
    setT({ text, sub, err: e }); clearTimeout(th.current); th.current = window.setTimeout(() => setT(null), 4500)
  }, [])
  const notify = useCallback((text: string) => { toast(text, 'Gassit · now'); chime() }, [toast])

  const refresh = useCallback(async () => {
    try { const s = await call('api.state.get_state'); setSt(s); setErr('') } catch (e: any) { setErr(e.message) }
  }, [])

  const act = useCallback(async (method: string, args: Record<string, unknown> = {}, ok?: string) => {
    setBusy(true)
    try {
      const r = await call(method, args)
      if (method === 'api.state.sign_off') setSt(r); else await refresh()
      if (ok) toast(ok)
      return r ?? true
    } catch (e: any) { toast(e.message, 'Not done', true); return undefined } finally { setBusy(false) }
  }, [refresh, toast])

  const nav = useCallback((v: string) => {
    setView(v); setSheet(null); window.scrollTo(0, 0)
    try { if (location.hash.slice(1) !== v) location.hash = v } catch { /* ignore */ }
  }, [])

  useEffect(() => {
    if (!user() || user() === 'Guest') return
    refresh()
    const h = () => { const v = location.hash.slice(1); if (VIEWS[v]) { setView(v); setSheet(null) } }
    addEventListener('hashchange', h)
    // Refresh when the app comes back to the front or a push arrives
    const vis = () => { if (document.visibilityState === 'visible') refresh() }
    document.addEventListener('visibilitychange', vis)
    const msg = (e: MessageEvent) => { if (e.data?.type === 'gassit-push') { refresh(); if (e.data?.arrived) chime() } }
    navigator.serviceWorker?.addEventListener('message', msg)
    const poll = window.setInterval(refresh, 60000)
    return () => { removeEventListener('hashchange', h); document.removeEventListener('visibilitychange', vis); navigator.serviceWorker?.removeEventListener('message', msg); clearInterval(poll) }
  }, [refresh])

  // After 5 minutes without use (or 5 minutes away from the app), go back to Home
  const viewRef = useRef(view); viewRef.current = view
  useEffect(() => {
    const IDLE = 5 * 60 * 1000
    let last = Date.now(), hiddenAt = 0
    const touch = () => { last = Date.now() }
    const typing = () => { const a = document.activeElement as HTMLElement | null; return !!a && ['INPUT', 'TEXTAREA', 'SELECT'].includes(a.tagName) }
    const home = () => { if (viewRef.current !== 'home' && !typing()) { setView('home'); setSheet(null); window.scrollTo(0, 0); try { location.hash = 'home' } catch { /* ignore */ } } }
    const evs = ['pointerdown', 'keydown', 'scroll', 'touchstart', 'wheel']
    evs.forEach(e => addEventListener(e, touch, { passive: true }))
    const vis = () => {
      if (document.visibilityState === 'hidden') hiddenAt = Date.now()
      else { if (hiddenAt && Date.now() - hiddenAt >= IDLE) home(); hiddenAt = 0; touch() }
    }
    document.addEventListener('visibilitychange', vis)
    const t = window.setInterval(() => { if (document.visibilityState === 'visible' && Date.now() - last >= IDLE) { home(); touch() } }, 30000)
    return () => { evs.forEach(e => removeEventListener(e, touch)); document.removeEventListener('visibilitychange', vis); clearInterval(t) }
  }, [])

  useEffect(() => { if (st?.me) setScope(st.me.leader ? 'all' : 'me') }, [st?.me?.name])  // eslint-disable-line react-hooks/exhaustive-deps

  if (/\/set-password\/?$/.test(location.pathname)) return <SetPassword />
  if (!user() || user() === 'Guest') return <Login />
  if (!st) return <div className="boot">{err ? <div style={{ textAlign: 'center', padding: 24 }}><p>{err}</p><button onClick={async () => { await logout(); location.reload() }}>Sign out</button></div> : 'Loading the Gassit Way…'}</div>

  const ctx: Ctx = { st, view, nav, refresh, act, toast, notify, sheet, setSheet, scope, setScope, busy }
  const member = !st.me.leader && !st.me.board
  const waiting = !!st.waiting
  const v = VIEWS[view] ? view : 'home'
  const bv = ['home', 'journey', 'scorecard', 'calendar'].includes(v) ? v : 'more'
  const unl = (k: string) => can.unlocked(st, k)
  const V = VIEWS[v]
  const step = Math.min(st.step, 8)

  return (
    <C.Provider value={ctx}>
      <div className="shell" onClickCapture={prime}>
        <header className="tb">
          <div><a href="#home" className="br" aria-label="Home" onClick={e => { e.preventDefault(); nav('home') }} style={{ display: 'flex', alignItems: 'center', gap: 8, color: 'inherit', textDecoration: 'none' }}><Wordmark height={22} /><span>Way</span></a><div className="stp">Step {step} of 8 · {st.steps[step].title}</div></div>
          {!waiting && <nav className="tn">{NAVT.filter(([k]) => !member || !LEADER_ONLY.includes(k)).map(([k, l]) =>
            <a key={k} href={'#' + k} onClick={e => { e.preventDefault(); nav(k) }} className={`${k === v ? 'on' : ''} ${unl(k) ? '' : 'lkd'}`}>{!unl(k) && <Lock />}{l}</a>)}</nav>}
          <button className="av" aria-label="Profile" onClick={() => setSheet({ k: 'prof' })}>{st.me.name.slice(0, 2)}</button>
        </header>
        <main>{waiting ? <Waiting /> : unl(v) ? <V /> : <LockedView v={v} />}</main>
        <ScreenView />
        <CallBar />
        {!waiting && <nav className="bn">{NAVB.map(([k, l, p]) =>
          <a key={k} href={'#' + k} onClick={e => { e.preventDefault(); nav(k) }} className={`${k === bv ? 'on' : ''} ${k !== 'more' && !unl(k) ? 'lkd' : ''}`}>
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d={p} /></svg>{l}</a>)}</nav>}
      </div>
      <Tour />
      <PhoneSetup />
      {sheet && <><div className="scrim" onClick={() => setSheet(null)} /><div className="sheet" role="dialog" aria-modal="true"><SheetView /></div></>}
      {t && <div className={'toast' + (t.err ? ' err' : '')} role="status"><Flame /><div><b>{t.sub}</b><br />{t.text}</div></div>}
    </C.Provider>
  )
}
