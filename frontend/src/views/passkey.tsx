import { useEffect, useState } from 'react'
import { startAuthentication, startRegistration } from '@simplewebauthn/browser'
import { call } from '../api'
import { useApp } from '../ctx'
import { fd } from '../util'

/* Sign in with fingerprint or face (passkeys). The biometrics never leave the phone. */

let cfg: Promise<{ rp_id: string; enabled: boolean }> | null = null
const getCfg = () => (cfg ??= call('api.passkey.config').catch(() => ({ rp_id: '', enabled: false })))

export function usePasskeys() {
  const [ok, setOk] = useState(false)
  useEffect(() => {
    if (!('PublicKeyCredential' in window)) return
    getCfg().then(c => setOk(!!c.enabled && c.rp_id === location.hostname))
  }, [])
  return ok
}

const deviceName = () => {
  const u = navigator.userAgent
  return /iPhone/.test(u) ? 'iPhone' : /iPad/.test(u) ? 'iPad' : /Android/.test(u) ? 'Android phone' : /Mac/.test(u) ? 'Mac' : /Windows/.test(u) ? 'Windows computer' : 'This device'
}
const cancelled = (e: any) => e?.name === 'NotAllowedError' || e?.name === 'AbortError'
const store = { get: (k: string) => { try { return localStorage.getItem(k) } catch { return null } }, set: (k: string, v: string) => { try { localStorage.setItem(k, v) } catch { /* private mode */ } } }

const Print = () => <svg viewBox="0 0 24 24" aria-hidden="true" className="fp"><path d="M12 11v3M8.5 7.5A5 5 0 0 1 17 11v1a12 12 0 0 1-1 4.8M7 11a5 5 0 0 1 .3-1.7M7 14.5a15 15 0 0 0 1.2 4.5M10 11a2 2 0 0 1 4 0v2a9 9 0 0 1-1.2 4.5M10 15a13 13 0 0 1-.8 4M5 8.5A8 8 0 0 1 19.5 9M4 12v1.5" /></svg>

/* On the sign-in screen */
export function PasskeySignIn({ onError }: { onError: (m: string) => void }) {
  const ok = usePasskeys()
  const [busy, setBusy] = useState(false)
  if (!ok) return null
  const go = async () => {
    setBusy(true); onError('')
    try {
      const r = await call('api.passkey.login_options')
      const cred = await startAuthentication({ optionsJSON: r.options })
      await call('api.passkey.login_verify', { token: r.token, credential: JSON.stringify(cred) })
      store.set('gw-pk', '1')
      location.reload()
    } catch (e: any) {
      if (!cancelled(e)) onError(e.message || 'That did not work. Use your password.')
      setBusy(false)
    }
  }
  return <>
    <button type="button" className="pk big" disabled={busy} onClick={go}><Print />{busy ? 'Waiting for your phone…' : 'Sign in with fingerprint or face'}</button>
    <div className="or"><span>or use your password</span></div>
  </>
}

async function register(): Promise<boolean> {
  const o = await call('api.passkey.register_options')
  const att = await startRegistration({ optionsJSON: o })
  await call('api.passkey.register_verify', { credential: JSON.stringify(att), device_name: deviceName() })
  store.set('gw-pk', '1')
  return true
}

/* On Home, once, after a password sign-in */
export function PasskeyPrompt() {
  const { st, toast, refresh } = useApp()
  const ok = usePasskeys()
  const [hide, setHide] = useState(() => store.get('gw-pk') === '1' || store.get('gw-pk-later') === '1')
  const [busy, setBusy] = useState(false)
  if (!ok || hide || st.me.is_administrator) return null
  return <div className="card" style={{ borderColor: 'var(--sky)' }}>
    <h3>Sign in faster next time</h3>
    <p className="m">Use your fingerprint or face instead of typing your password on this {deviceName().toLowerCase()}. Your fingerprint or face never leaves your phone.</p>
    <div className="row"><button className="pri" disabled={busy} onClick={async () => {
      setBusy(true)
      try { await register(); toast('Done. Next time, tap “Sign in with fingerprint or face”.'); setHide(true); refresh() }
      catch (e: any) { if (!cancelled(e)) toast(e.message || 'Could not set it up.', 'Not done', true) } finally { setBusy(false) }
    }}>{busy ? 'Waiting for your phone…' : 'Set it up'}</button>
      <button className="lk" onClick={() => { store.set('gw-pk-later', '1'); setHide(true) }}>Not now</button></div>
  </div>
}

/* In the profile: devices that can sign in, add this one, remove one */
export function PasskeyManage() {
  const { toast } = useApp()
  const ok = usePasskeys()
  const [list, setList] = useState<any[] | null>(null), [busy, setBusy] = useState(false)
  const load = () => call('api.passkey.my_passkeys').then(setList).catch(() => setList([]))
  useEffect(() => { if (ok) load() }, [ok])
  if (!ok) return null
  return <>
    <h3 style={{ marginTop: 16 }}>Fingerprint or face sign-in</h3>
    {list && list.length ? <ul className="lst">{list.map(p => <li key={p.name}><div className="hd">
      <div><div className="t">{p.device_name}</div><div className="m">Added {fd(String(p.creation).slice(0, 10))}{p.last_used ? ` · last used ${fd(String(p.last_used).slice(0, 10))}` : ''}</div></div>
      <button className="lk" onClick={async () => { await call('api.passkey.remove_passkey', { name: p.name }); toast('Removed.'); load() }}>Remove</button></div></li>)}</ul>
      : <p className="m">Not set up yet.</p>}
    <button disabled={busy} onClick={async () => {
      setBusy(true)
      try { await register(); toast('This device can now sign in with your fingerprint or face.'); load() }
      catch (e: any) { if (!cancelled(e)) toast(e.message || 'Could not set it up.', 'Not done', true) } finally { setBusy(false) }
    }}>{busy ? 'Waiting for your phone…' : 'Add this device'}</button>
  </>
}
