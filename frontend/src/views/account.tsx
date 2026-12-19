import { useEffect, useState } from 'react'
import { call } from '../api'
import { useApp } from '../ctx'

/* ---------------- Password box with a show/hide eye ---------------- */
export function PasswordInput({ id, value, onChange, autoComplete }: { id?: string; value: string; onChange: (v: string) => void; autoComplete: string }) {
  const [show, setShow] = useState(false)
  return <span className="pwbox">
    <input id={id} type={show ? 'text' : 'password'} autoComplete={autoComplete} autoCapitalize="off" autoCorrect="off" spellCheck={false}
      value={value} onChange={e => onChange(e.target.value)} />
    <button type="button" className="eye" aria-label={show ? 'Hide password' : 'Show password'} aria-pressed={show} onClick={() => setShow(!show)}>
      <svg viewBox="0 0 24 24" aria-hidden="true">{show
        ? <><path d="M3 3l18 18" /><path d="M10.6 5.1A10.9 10.9 0 0 1 12 5c6 0 10 7 10 7a17.6 17.6 0 0 1-3.2 4.1M6.6 6.6C3.9 8.4 2 12 2 12s4 7 10 7a9.7 9.7 0 0 0 5.4-1.6" /><path d="M9.9 9.9a3 3 0 0 0 4.2 4.2" /></>
        : <><path d="M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12z" /><circle cx="12" cy="12" r="3" /></>}</svg>
    </button>
  </span>
}

/* ---------------- Shared layout for sign-in, forgot and set-password ---------------- */
export function AuthShell({ title, sub, children }: { title: string; sub?: string; children: React.ReactNode }) {
  return (
    <section className="auth">
      <div className="auth-brand" aria-hidden="false">
        <img className="auth-mark" src="/assets/gassit_traction/frontend/logo-mark-light.png" alt="Gassit" />
        <h1 className="auth-name">The Gassit Way</h1>
        <p className="auth-tag">One plan everyone can see. A few numbers we all watch. Problems solved for good.</p>
        <ul className="auth-pillars">
          <li><b>Vision</b><span>Where we are going, on two pages</span></li>
          <li><b>Traction</b><span>90-day priorities and one weekly meeting</span></li>
          <li><b>Healthy team</b><span>Open, honest, accountable</span></li>
        </ul>
        <img className="auth-ghost" src="/assets/gassit_traction/frontend/logo-mark-light.png" alt="" />
      </div>
      <div className="auth-panel">
        <div className="auth-card">
          <h2>{title}</h2>
          {sub && <p className="auth-sub">{sub}</p>}
          {children}
        </div>
        <p className="auth-foot">Built on EOS · ourway.gassit.io</p>
      </div>
    </section>
  )
}

const base = () => location.pathname.replace(/\/(set-password|forgot)\/?$/, '').replace(/\/$/, '') || '/traction'

/* ---------------- Set a password (from the invite or reset link) ---------------- */
export function SetPassword() {
  const key = new URLSearchParams(location.search).get('key') || ''
  const [pw, setPw] = useState(''), [pw2, setPw2] = useState(''), [err, setErr] = useState(''), [busy, setBusy] = useState(false)
  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (pw.length < 8) { setErr('Use at least 8 characters.'); return }
    if (pw !== pw2) { setErr('The two passwords do not match.'); return }
    setBusy(true); setErr('')
    try { await call('api.account.set_password', { key, new_password: pw }); location.replace(base()) }
    catch (x: any) { setErr(x.message); setBusy(false) }
  }
  return (
    <AuthShell title="Set your password" sub="Choose a password. You will be signed in straight away.">
      <form onSubmit={submit} noValidate>
        {!key ? <p className="err">This link is incomplete. Use 'Forgot your password?' on the sign-in screen to get a new one.</p> : <>
          <label htmlFor="np">New password<PasswordInput id="np" autoComplete="new-password" value={pw} onChange={setPw} /></label>
          <label htmlFor="np2">Type it again<PasswordInput id="np2" autoComplete="new-password" value={pw2} onChange={setPw2} /></label>
          <p className="m">At least 8 characters. A short phrase is easier to remember and harder to guess.</p>
          <p className="err">{err}</p>
          <button className="pri big" type="submit" disabled={busy}>{busy ? 'Saving…' : 'Set password and sign in'}</button></>}
        <p className="auth-alt"><a href={base()}>Back to sign in</a></p>
      </form>
    </AuthShell>
  )
}

/* ---------------- Forgot password (part of the sign-in screen) ---------------- */
export function Forgot({ back, initial }: { back: () => void; initial: string }) {
  const [email, setEmail] = useState(initial), [msg, setMsg] = useState(''), [err, setErr] = useState(''), [busy, setBusy] = useState(false)
  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!/^\S+@\S+\.\S+$/.test(email.trim())) { setErr('Enter the email your invite was sent to.'); return }
    setBusy(true); setErr('')
    try { const r = await call('api.account.forgot_password', { email: email.trim() }); setMsg(r.message) }
    catch (x: any) { setErr(x.message || 'Could not send. Try again in a few minutes.') } finally { setBusy(false) }
  }
  return (
    <AuthShell title="Forgot your password?" sub={msg ? undefined : 'Enter your email and we will send you a link to set a new password.'}>
    <form onSubmit={submit} noValidate>
      {msg ? <><p className="auth-ok">{msg}</p><p className="m">Check your inbox, and your spam folder. The link works once.</p></> : <>
        <label htmlFor="fe">Email<input id="fe" type="email" autoComplete="username" inputMode="email" value={email} onChange={e => setEmail(e.target.value)} /></label>
        <p className="err">{err}</p>
        <button className="pri big" type="submit" disabled={busy}>{busy ? 'Sending…' : 'Send me a link'}</button></>}
      <p className="auth-alt"><a href="#" onClick={e => { e.preventDefault(); back() }}>Back to sign in</a></p>
    </form>
    </AuthShell>
  )
}

/* ---------------- Change password (profile) ---------------- */
export function ChangePassword() {
  const { st, toast } = useApp()
  const [open, setOpen] = useState(false), [o, setO] = useState(''), [n, setN] = useState(''), [n2, setN2] = useState(''), [busy, setBusy] = useState(false)
  if (st.me.is_administrator) return null
  if (!open) return <button onClick={() => setOpen(true)}>Change password</button>
  const save = async () => {
    if (n.length < 8) { toast('Use at least 8 characters.', 'Not changed', true); return }
    if (n !== n2) { toast('The two new passwords do not match.', 'Not changed', true); return }
    setBusy(true)
    try { await call('api.account.change_password', { old_password: o, new_password: n }); toast('Password changed.'); setOpen(false); setO(''); setN(''); setN2('') }
    catch (e: any) { toast(e.message, 'Not changed', true) } finally { setBusy(false) }
  }
  return <div className="card" style={{ marginTop: 8 }}><h3>Change password</h3>
    <label>Current password<PasswordInput autoComplete="current-password" value={o} onChange={setO} /></label>
    <label>New password<PasswordInput autoComplete="new-password" value={n} onChange={setN} /></label>
    <label>Type the new one again<PasswordInput autoComplete="new-password" value={n2} onChange={setN2} /></label>
    <div className="row"><button className="pri" disabled={busy || !o || !n} onClick={save}>{busy ? 'Saving…' : 'Change password'}</button><button className="lk" onClick={() => setOpen(false)}>Cancel</button></div>
  </div>
}

/* ---------------- Settings (Admin) ---------------- */
type S = Record<string, any>
const Secret = ({ label, set, value, onChange, hint }: { label: string; set: boolean; value: string; onChange: (v: string) => void; hint?: string }) =>
  <label>{label} <span className={'tag ' + (set ? 'ok' : 'warn')}>{set ? 'Set' : 'Not set'}</span>
    <input type="password" autoComplete="off" placeholder={set ? 'Saved. Type a new one to replace it.' : 'Paste it here'} value={value} onChange={e => onChange(e.target.value)} />
    {hint && <span className="m" style={{ display: 'block', fontWeight: 400 }}>{hint}</span>}</label>

export function Settings() {
  const { st, toast } = useApp()
  const [s, setS] = useState<S | null>(null), [f, setF] = useState<S>({}), [busy, setBusy] = useState(false), [err, setErr] = useState('')
  useEffect(() => { call('api.settings.get_settings').then(r => { setS(r); setF(r) }).catch(e => setErr(e.message)) }, [])
  if (!st.me.admin) return <><h2>Settings</h2><p className="m">Only the Admin can change settings.</p></>
  if (err) return <><h2>Settings</h2><p className="err">{err}</p></>
  if (!s) return <><h2>Settings</h2><p className="m">Loading…</p></>
  const set = (k: string) => (e: any) => setF({ ...f, [k]: e.target.type === 'checkbox' ? (e.target.checked ? 1 : 0) : e.target.value })
  const sec = (k: string) => (v: string) => setF({ ...f, [k]: v })
  const save = async () => {
    setBusy(true)
    try { const r = await call('api.settings.save_settings', { values: f }); setS(r); setF(r); toast('Settings saved.') }
    catch (e: any) { toast(e.message, 'Not saved', true) } finally { setBusy(false) }
  }
  const test = async (m: string, ok: (r: any) => string) => {
    setBusy(true)
    try { const r = await call(m, {}); toast(ok(r)) } catch (e: any) { toast(e.message, 'Test failed', true) } finally { setBusy(false) }
  }
  return <>
    <h2>Settings</h2>
    <p className="sub">How The Gassit Way connects to WhatsApp, email and Claude. Keys and tokens are never shown again once saved.{s.is_production ? ' This is the live site.' : ' This is a test site.'}</p>
    <div className="vt">
      <div className="card"><h3>App</h3>
        <label>App address<input value={f.public_url || ''} onChange={set('public_url')} placeholder="https://ourway.gassit.io" /></label>
        <p className="m">Used in every invite, reminder and password link.</p>
        <h3 style={{ marginTop: 16 }}>Quarter for 90-day priorities</h3>
        <label>Name<input value={f.quarter || ''} onChange={set('quarter')} placeholder="2027-Q1" /></label>
        <div className="two"><label>Starts<input type="date" value={f.quarter_start || ''} onChange={set('quarter_start')} /></label>
          <label>Ends<input type="date" value={f.quarter_end || ''} onChange={set('quarter_end')} /></label></div>
        <h3 style={{ marginTop: 16 }}>Phone notifications</h3>
        <p className="m"><span className={'tag ' + (s.push_ready ? 'ok' : 'warn')}>{s.push_ready ? 'Ready' : 'Not set up'}</span> Each person turns them on from their initials.</p>
        <h3 style={{ marginTop: 16 }}>Nudges</h3>
        <label style={{ display: 'flex', gap: 8, alignItems: 'center' }}><input type="checkbox" style={{ width: 'auto' }} checked={!!f.nudges_enabled} onChange={set('nudges_enabled')} />Nudge people every 3 hours until they act</label>
        <p className="m">6 am to 10 pm in each person's own time, at most 4 a day. You hear about anything still waiting after 24 hours.</p>
      </div>
      <div className="card"><h3>WhatsApp</h3>
        <label style={{ display: 'flex', gap: 8, alignItems: 'center' }}><input type="checkbox" style={{ width: 'auto' }} checked={!!f.whatsapp_enabled} onChange={set('whatsapp_enabled')} />Send WhatsApp messages</label>
        <label>Phone number ID<input inputMode="numeric" value={f.whatsapp_phone_number_id || ''} onChange={set('whatsapp_phone_number_id')} placeholder="From WhatsApp Manager > Phone numbers" /></label>
        <Secret label="Access token" set={s.whatsapp_token_set} value={f.whatsapp_token || ''} onChange={sec('whatsapp_token')} hint="Permanent system-user token with whatsapp_business_messaging." />
        <label style={{ display: 'flex', gap: 8, alignItems: 'center' }}><input type="checkbox" style={{ width: 'auto' }} checked={!!f.nudge_template_ready} onChange={set('nudge_template_ready')} />Template “gassit_action_needed” is approved by Meta</label>
        <label>Template language<input value={f.whatsapp_template_language || ''} onChange={set('whatsapp_template_language')} placeholder="en" /></label>
        <button disabled={busy} onClick={() => test('api.settings.send_test_whatsapp', () => 'Test WhatsApp sent to your number.')}>Send me a test WhatsApp</button>
      </div>
      <div className="card"><h3>Email</h3>
        <label>Sender<input value={f.email_from || ''} onChange={set('email_from')} placeholder="The Gassit Way <way@mail.gassit.io>" /></label>
        <label>Replies go to (optional)<input value={f.email_reply_to || ''} onChange={set('email_reply_to')} placeholder="tolu.akeredolu@gassit.io" /></label>
        <Secret label="Resend API key" set={s.resend_api_key_set || s.resend_from_server} value={f.resend_api_key || ''} onChange={sec('resend_api_key')}
          hint={!s.resend_api_key_set && s.resend_from_server ? 'Using the key saved on the server. Paste one here only to use a different Resend account.' : 'The sender domain must be verified in this Resend account.'} />
        <button disabled={busy} onClick={() => test('api.settings.send_test_email', (to: string) => `Test email sent to ${to}.`)}>Send me a test email</button>
      </div>
      <div className="card"><h3>Claude</h3>
        <p className="m">Brings everyone's private input together before the Vision Days.</p>
        <Secret label="Anthropic API key" set={s.anthropic_api_key_set} value={f.anthropic_api_key || ''} onChange={sec('anthropic_api_key')} />
        <label>Model<input value={f.claude_model || ''} onChange={set('claude_model')} placeholder="claude-sonnet-5-5" /></label>
      </div>
    </div>
    <div className="row" style={{ marginTop: 12 }}><button className="pri big" disabled={busy} onClick={save}>{busy ? 'Saving…' : 'Save settings'}</button></div>
  </>
}
