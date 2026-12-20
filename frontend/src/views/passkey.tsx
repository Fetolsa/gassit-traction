import { useEffect, useState } from 'react'
import { startAuthentication, startRegistration } from '@simplewebauthn/browser'
import { call } from '../api'
import { useApp } from '../ctx'
import { fd } from '../util'
import { myTz } from '../times'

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

const b64key = (s: string) => { const p = '='.repeat((4 - s.length % 4) % 4), b = atob((s + p).replace(/-/g, '+').replace(/_/g, '/')); return Uint8Array.from([...b].map(c => c.charCodeAt(0))) }
const canNotify = () => 'Notification' in window && 'serviceWorker' in navigator && 'PushManager' in window

/** Subscribe this device to push. ask=false only re-subscribes when permission was already given. */
export async function enableNotifications(vapid: string, ask = true): Promise<'on' | 'denied' | 'unsupported' | 'no-server'> {
  if (!canNotify()) return 'unsupported'
  if (!vapid) return 'no-server'
  const p = ask ? await Notification.requestPermission() : Notification.permission
  if (p !== 'granted') return 'denied'
  const reg = await navigator.serviceWorker.ready
  const sub = (await reg.pushManager.getSubscription()) || await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: b64key(vapid) })
  await call('api.team.push_subscribe', { subscription: JSON.stringify(sub.toJSON()), user_agent: navigator.userAgent })
  return 'on'
}

export const markPasswordSignIn = () => { try { sessionStorage.setItem('gw-pw', '1') } catch { /* ignore */ } }

/* After a password sign-in (and once on each device): turn on notifications and fingerprint or face sign-in */
export function PhoneSetup() {
  const { st, toast } = useApp()
  const pk = usePasskeys()
  const [notif, setNotif] = useState(() => canNotify() && Notification.permission === 'granted')
  const [pkOn, setPkOn] = useState(() => store.get('gw-pk') === '1')
  const [busy, setBusy] = useState('')
  const [calOn, setCalOn] = useState(() => store.get('gw-cal') === '1')
  const [open, setOpen] = useState(() => {
    let pw = false; try { pw = sessionStorage.getItem('gw-pw') === '1'; sessionStorage.removeItem('gw-pw') } catch { /* ignore */ }
    return pw || store.get('gw-setup-asked') !== '1'
  })
  // Tell the server this person's time zone, so emails and reminders show their own time
  useEffect(() => { const tz = myTz(); if (!st.me.is_administrator && tz && st.me.time_zone !== tz) call('api.team.set_time_zone', { tz }).catch(() => {}) }, [])
  // Keep this device subscribed if notifications were allowed before
  useEffect(() => { if (canNotify() && Notification.permission === 'granted') enableNotifications(st.vapid_public_key, false).catch(() => {}) }, [])
  if (!open || st.me.is_administrator || !st.me.tour_seen) return null
  const needN = canNotify() && !notif, needP = pk && !pkOn, needC = !!st.me.leader && !calOn
  if (!needN && !needP && !needC) return null
  const done = () => { store.set('gw-setup-asked', '1'); setOpen(false) }
  return <><div className="scrim" /><div className="sheet" role="dialog" aria-modal="true" aria-label="Set up this phone">
    <h3 style={{ marginTop: 0 }}>Set up this phone</h3>
    <p className="m">Two quick things so The Gassit Way works well for you here.</p>
    {canNotify() && <div className="setup"><div><b>Notifications</b><span>Reminders, and news when the team moves forward.</span></div>
      {notif ? <span className="tag ok">On</span> : <button className="pri" disabled={!!busy} onClick={async () => {
        setBusy('n')
        try {
          const r = await enableNotifications(st.vapid_public_key)
          if (r === 'on') setNotif(true)
          else toast(r === 'denied' ? 'Notifications were blocked. Allow them for this site in your phone settings, then try again.' : 'This phone cannot show notifications from here. On iPhone, add The Gassit Way to your Home Screen first.', 'Notifications', true)
        } catch (e: any) { toast(e.message || 'Could not turn on notifications.', 'Notifications', true) } finally { setBusy('') }
      }}>{busy === 'n' ? 'Turning on…' : 'Turn on'}</button>}</div>}
    {pk && <div className="setup"><div><b>Face or fingerprint sign-in</b><span>No password next time. Your phone uses whichever it has: face, fingerprint, or both. They never leave your phone.</span></div>
      {pkOn ? <span className="tag ok">On</span> : <button className="pri" disabled={!!busy} onClick={async () => {
        setBusy('p')
        try { await register(); setPkOn(true) }
        catch (e: any) { if (!cancelled(e)) toast(e.message || 'Could not set it up.', 'Not done', true) } finally { setBusy('') }
      }}>{busy === 'p' ? 'Waiting for your phone…' : 'Set up'}</button>}</div>}
    {st.me.leader && <div className="setup"><div><b>Your calendar</b><span>Sessions, the weekly meeting and your deadlines in your phone's calendar, kept up to date.</span></div>
      {calOn ? <span className="tag ok">Added</span> : <button className="pri" onClick={async () => { try { await addCalendar(); setCalOn(true) } catch (e: any) { toast(e.message, 'Calendar', true) } }}>Add</button>}</div>}
    <div className="row" style={{ marginTop: 14 }}><button className={(!needN || notif) && (!needP || pkOn) ? 'pri' : ''} onClick={done}>{(!canNotify() || notif) && (!pk || pkOn) ? 'Done' : 'Not now'}</button></div>
    <p className="m" style={{ marginTop: 8 }}>You can change both later from your profile.</p>
  </div></>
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

const isIOS = () => /iPhone|iPad|iPod/.test(navigator.userAgent) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1)

/** Open the right "add calendar" screen for this device. */
export async function addCalendar(): Promise<boolean> {
  const l = await call('api.cal.my_calendar')
  store.set('gw-cal', '1')
  if (isIOS()) { location.href = l.webcal; return true }
  window.open(l.google, '_blank', 'noopener')  // Android and computers: Google Calendar's add-calendar page
  return true
}

export function CalendarLink() {
  const { toast } = useApp()
  const [l, setL] = useState<any>(null)
  return <>
    <h3 style={{ marginTop: 16 }}>Your calendar</h3>
    <p className="m">Add The Gassit Way to your phone's calendar once. Sessions, the weekly meeting and your own deadlines then appear there and stay up to date.</p>
    <div className="row" style={{ flexWrap: 'wrap' }}>
      <button className="pri" onClick={() => addCalendar().catch((e: any) => toast(e.message, 'Calendar', true))}>Add to my calendar</button>
      <button className="lk" onClick={async () => setL(l ? null : await call('api.cal.my_calendar'))}>{l ? 'Hide the link' : 'Other calendar apps'}</button></div>
    {l && <><p className="m" style={{ marginTop: 8 }}>In Outlook or another calendar app, choose "Add calendar from internet" or "Subscribe", and paste this private link. Keep it to yourself.</p>
      <div className="row"><input readOnly value={l.https} onFocus={e => e.target.select()} />
        <button onClick={async () => { try { await navigator.clipboard.writeText(l.https); toast('Link copied.') } catch { toast('Select the link and copy it.') } }}>Copy</button></div>
      <button className="lk" onClick={async () => { if (!window.confirm('Make a new link? The old one stops working and you add the calendar again.')) return; setL(await call('api.cal.reset_calendar')); toast('New link made. The old one has stopped working; add the calendar again.') }}>Shared it by mistake? Make a new link</button></>}
  </>
}
