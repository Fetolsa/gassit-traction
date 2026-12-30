import { useEffect, useRef, useState, useSyncExternalStore } from 'react'
import { Participant, RemoteParticipant, Room, RoomEvent, Track } from 'livekit-client'
import { call } from '../api'
import { useApp } from '../ctx'

/* The meeting room: an audio call on Gassit's own server, joined from the weekly meeting or a session.
   While the facilitator records, each phone records its own voice, so the transcript knows who said what. */

const b64 = (b: Blob) => new Promise<string>((ok, no) => { const r = new FileReader(); r.onload = () => ok(String(r.result)); r.onerror = no; r.readAsDataURL(b) })
const MIMES = ['audio/webm;codecs=opus', 'audio/webm', 'audio/mp4', 'audio/ogg;codecs=opus']
const pickMime = () => { try { return MIMES.find(m => (window as any).MediaRecorder?.isTypeSupported?.(m)) || '' } catch { return '' } }
const mmss = (s: number) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`
const enc = new TextEncoder(), dec = new TextDecoder()

/** Records this phone's own microphone and sends it to the server in parts, retrying on poor signal. */
class VoiceTrack {
  name = ''; private rec?: MediaRecorder; private q: Blob[] = []; private seq = 0; private busy = false; private stopped = false
  constructor(private stream: MediaStream) {}
  async start(parent: string) {
    this.name = (await call('api.rtc.track_start', { parent })).name
    const mime = pickMime()
    this.rec = new MediaRecorder(this.stream, { ...(mime ? { mimeType: mime } : {}), audioBitsPerSecond: 32000 })
    this.rec.ondataavailable = e => { if (e.data.size) { this.q.push(e.data); this.pump() } }
    this.rec.start(20000)
  }
  private async pump() {
    if (this.busy) return
    this.busy = true
    while (this.q.length) {
      try { await call('api.voice.meeting_chunk', { name: this.name, seq: this.seq, audio: await b64(this.q[0]), mime: this.q[0].type }); this.q.shift(); this.seq++ }
      catch { if (this.stopped && this.q.length > 50) break; await new Promise(r => setTimeout(r, 4000)) }
    }
    this.busy = false
  }
  async stop() {
    if (!this.rec || this.stopped) return
    this.stopped = true
    if (this.rec.state !== 'inactive') await new Promise<void>(ok => { this.rec!.onstop = () => ok(); this.rec!.stop() })
    for (let i = 0; i < 30 && (this.q.length || this.busy); i++) { await this.pump(); await new Promise(r => setTimeout(r, 1000)) }
    try { await call('api.rtc.track_stop', { name: this.name }) } catch { /* the server finishes it anyway */ }
  }
}

type P = { id: string; name: string; muted: boolean; speaking: boolean; hand: boolean; local: boolean; micSid?: string }

/* One call for the whole app. It lives outside the pages, so moving between pages never drops it;
   a small bar stays on screen on every page while you are in a call. */
type S = { screen: { who: string; track: any } | null; sharing: boolean; big: boolean; room: Room | null; target: string; label: string; where: string; info: any; ps: P[]; hands: Record<string, boolean>; rec: string | null; secs: number; joining: boolean }
let S0: S = { screen: null, sharing: false, big: true, room: null, target: '', label: '', where: '', info: null, ps: [], hands: {}, rec: null, secs: 0, joining: false }
const subs = new Set<() => void>()
const set = (p: Partial<S>) => { S0 = { ...S0, ...p }; subs.forEach(f => f()) }
const useCall = () => useSyncExternalStore(f => { subs.add(f); return () => subs.delete(f) }, () => S0)
let track: VoiceTrack | null = null, lock: any = null, clock: number | undefined, toastFn: (m: string, t?: string, bad?: boolean) => void = () => {}
const audioBox = () => { let d = document.getElementById('gw-audio'); if (!d) { d = document.createElement('div'); d.id = 'gw-audio'; d.style.display = 'none'; document.body.appendChild(d) } return d }

const refresh = (r: Room) => {
  const all: Participant[] = [r.localParticipant, ...Array.from(r.remoteParticipants.values())]
  set({ ps: all.map(p => ({ id: p.identity, name: p.name || p.identity, muted: !p.isMicrophoneEnabled, speaking: p.isSpeaking, hand: false, local: p === r.localParticipant,
    micSid: p.getTrackPublication(Track.Source.Microphone)?.trackSid })) })
}
const startTrack = async (r: Room, parent: string) => {
  if (track) return
  const mic = r.localParticipant.getTrackPublication(Track.Source.Microphone)?.track?.mediaStreamTrack
  if (!mic) return
  const t = new VoiceTrack(new MediaStream([mic])); track = t
  try { await t.start(parent) } catch { track = null }
}
const stopTrack = async () => { const t = track; track = null; await t?.stop() }
const cleanup = () => { lock?.release?.(); lock = null; clearInterval(clock); audioBox().replaceChildren(); set({ room: null, rec: null, target: '', hands: {}, ps: [], screen: null, sharing: false }) }

async function joinCall(target: string, label: string) {
  if (S0.room) { if (S0.target === target) return; await leaveCall() }
  set({ joining: true })
  try {
    const j = await call('api.rtc.join', { target })
    const r = new Room({ adaptiveStream: true, dynacast: true, audioCaptureDefaults: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } })
    r.on(RoomEvent.TrackSubscribed, (t, _pub, p) => {
        if (t.kind === Track.Kind.Audio) { const el = t.attach(); el.setAttribute('data-gw', '1'); audioBox().appendChild(el) }
        else if (t.source === Track.Source.ScreenShare) { set({ screen: { who: p.name || p.identity, track: t }, big: true }) }
      })
      .on(RoomEvent.TrackUnsubscribed, (t) => { t.detach().forEach(el => el.remove()); if (S0.screen?.track === t) set({ screen: null }) })
      .on(RoomEvent.LocalTrackUnpublished, (pub) => { if (pub.source === Track.Source.ScreenShare) set({ sharing: false }) })
      .on(RoomEvent.ParticipantConnected, () => refresh(r)).on(RoomEvent.ParticipantDisconnected, () => refresh(r))
      .on(RoomEvent.ActiveSpeakersChanged, () => refresh(r)).on(RoomEvent.TrackMuted, () => refresh(r)).on(RoomEvent.TrackUnmuted, () => refresh(r))
      .on(RoomEvent.LocalTrackPublished, () => refresh(r))
      .on(RoomEvent.Reconnecting, () => toastFn('Connection weak: reconnecting…', 'Meeting'))
      .on(RoomEvent.Disconnected, () => { stopTrack(); cleanup() })
      .on(RoomEvent.DataReceived, (payload, p?: RemoteParticipant) => {
        try {
          const m = JSON.parse(dec.decode(payload))
          if (m.t === 'hand' && p) set({ hands: { ...S0.hands, [p.identity]: !!m.on } })
          if (m.t === 'rec') { if (m.on) { set({ rec: m.name }); startTrack(r, m.name) } else { set({ rec: null }); stopTrack() } }
        } catch { /* ignore */ }
      })
    await r.connect(j.url, j.token)
    await r.localParticipant.setMicrophoneEnabled(true)
    await r.startAudio()
    lock = await (navigator as any).wakeLock?.request('screen').catch(() => null)
    set({ room: r, target, label, where: location.hash || '#home', info: j, secs: 0 }); refresh(r)
    clearInterval(clock); clock = window.setInterval(() => set({ secs: S0.secs + 1 }), 1000)
    if (j.recording) { set({ rec: j.recording.name }); startTrack(r, j.recording.name) }
  } catch (e: any) {
    toastFn(e?.name === 'NotAllowedError' ? 'Microphone blocked. Allow the microphone for this site in your browser settings.' : (e.message || 'Could not join the meeting.'), 'Meeting', true)
  } finally { set({ joining: false }) }
}
async function leaveCall() {
  // The facilitator leaving (or switching calls) ends the recording, so it is always transcribed
  if (S0.rec && S0.info?.facilitator) { try { await call('api.rtc.record_stop', { name: S0.rec }); send({ t: 'rec', on: false }) } catch { /* the server finishes it later */ } }
  await stopTrack()
  const r = S0.room
  if (r) await r.disconnect()
  cleanup()
}
window.addEventListener('pagehide', () => { S0.room?.disconnect() })
const canShare = () => !!(navigator.mediaDevices as any)?.getDisplayMedia
const toggleShare = async () => {
  const r = S0.room; if (!r) return
  if (S0.screen && !S0.sharing) { toastFn(`${S0.screen.who} is sharing. Ask them to stop first.`, 'Screen'); return }
  try { await r.localParticipant.setScreenShareEnabled(!S0.sharing, { audio: false, resolution: { width: 1920, height: 1080, frameRate: 5 } } as any); set({ sharing: !S0.sharing }) }
  catch (e: any) { if (e?.name !== 'NotAllowedError') toastFn(e.message || 'Could not share the screen.', 'Screen', true) }
}
const send = (m: any) => S0.room?.localParticipant.publishData(enc.encode(JSON.stringify(m)), { reliable: true })
const toggleMute = async () => { const r = S0.room; if (!r) return; await r.localParticipant.setMicrophoneEnabled(!r.localParticipant.isMicrophoneEnabled); refresh(r) }
const toggleHand = () => { const me = S0.info?.me; const v = !S0.hands[me]; set({ hands: { ...S0.hands, [me]: v } }); send({ t: 'hand', on: v }) }
const muteOther = async (p: P) => { if (!p.micSid) return; try { await call('api.rtc.mute', { target: S0.target, identity: p.id, track_sid: p.micSid }) } catch (e: any) { toastFn(e.message, 'Meeting', true) } }
const recordStart = async () => {
  try { const r0 = await call('api.rtc.record_start', { target: S0.target }); set({ rec: r0.name }); send({ t: 'rec', on: true, name: r0.name }); if (S0.room) startTrack(S0.room, r0.name) }
  catch (e: any) { toastFn(e.message, 'Recording', true) }
}
const recordStop = async () => {
  const name = S0.rec; if (!name) return
  send({ t: 'rec', on: false }); set({ rec: null }); await stopTrack()
  try { await call('api.rtc.record_stop', { name }); toastFn('Recording stopped. Each person\u2019s voice is being turned into text on Gassit\u2019s server; the notes follow.') }
  catch (e: any) { toastFn(e.message, 'Recording', true) }
}

/** What someone is sharing: large on any page, can be shrunk to a corner or made full screen. */
export function ScreenView() {
  const c = useCall()
  const box = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const t = c.screen?.track, d = box.current
    if (!t || !d) return
    const el = t.attach() as HTMLVideoElement; el.playsInline = true; el.muted = true; el.style.width = '100%'; el.style.height = '100%'; el.style.objectFit = 'contain'
    d.replaceChildren(el)
    return () => { t.detach(el); el.remove() }
  }, [c.screen?.track, c.big])
  if (!c.room || !c.screen) return null
  return <div className={'screenview' + (c.big ? ' big' : '')}>
    <div className="sv-h"><span><b>{c.screen.who}</b> is sharing</span>
      <span className="row" style={{ margin: 0 }}>
        <button className="lk" onClick={() => box.current?.requestFullscreen?.().catch(() => {})}>Full screen</button>
        <button className="lk" onClick={() => set({ big: !c.big })}>{c.big ? 'Shrink' : 'Enlarge'}</button></span></div>
    <div ref={box} className="sv-v" onClick={() => !c.big && set({ big: true })} />
  </div>
}

/** The small bar that follows you around the app while you are in a call. */
export function CallBar() {
  const c = useCall(), { toast } = useApp()
  useEffect(() => { toastFn = toast }, [toast])
  const [hash, setHash] = useState(location.hash)
  useEffect(() => { const f = () => setHash(location.hash); window.addEventListener('hashchange', f); return () => window.removeEventListener('hashchange', f) }, [])
  if (!c.room) return null
  const me = c.ps.find(p => p.local), speaking = c.ps.filter(p => p.speaking && !p.local).map(p => p.name)
  return <div className="callbar">
    <div className="cb-t"><b>{c.label}</b> <span className="m">{mmss(c.secs)} · {c.ps.length} in the call{c.rec ? ' · recording' : ''}{speaking.length ? ` · ${speaking.join(', ')} speaking` : ''}</span></div>
    <div className="row">
      {hash !== c.where && <button className="lk" onClick={() => { location.hash = c.where }}>Back to the meeting</button>}
      {canShare() && <button className={c.sharing ? 'pri' : ''} onClick={toggleShare}>{c.sharing ? 'Stop sharing' : 'Share screen'}</button>}
      <button className={me?.muted ? 'pri' : ''} onClick={toggleMute}>{me?.muted ? 'Unmute' : 'Mute'}</button>
      <button className="lk" onClick={leaveCall}>Leave</button></div>
  </div>
}

export function CallPanel({ target, label }: { target: string; label: string }) {
  const { st, toast } = useApp()
  const c = useCall()
  useEffect(() => { toastFn = toast }, [toast])
  const [on, setOn] = useState<boolean | null>(null)
  const [live, setLive] = useState<{ in: string[]; recording: boolean }>({ in: [], recording: false })
  const mine = !!c.room && c.target === target
  useEffect(() => { call('api.rtc.enabled').then(setOn).catch(() => setOn(false)) }, [])
  useEffect(() => {
    if (!on || mine) return
    const look = () => call('api.rtc.status', { target }).then(setLive).catch(() => {})
    look(); const t = window.setInterval(look, 15000); return () => clearInterval(t)
  }, [on, mine, target])

  if ((!st.me.leader && !target.startsWith('meet:')) || !on) return null
  const others = live.in.filter(n => n !== st.me.name)
  if (c.room && !mine) return <div className="slim"><div><b>{label}</b><span className="m">You are in another call ({c.label})</span></div>
    <button onClick={() => joinCall(target, label)}>Switch to this call</button></div>
  if (!mine && !others.length) return <div className="slim"><div><b>{label}</b><span className="m">No call right now</span></div>
    <button disabled={c.joining} onClick={() => joinCall(target, label)}>{c.joining ? 'Starting…' : 'Start a call'}</button></div>
  const me = c.ps.find(p => p.local)
  return <div className="card call">
    <div className="hd"><h3 style={{ margin: 0 }}>{label}</h3>{mine && <span className="tag ok">{mmss(c.secs)}</span>}</div>
    {!mine ? <>
      <p style={{ margin: '6px 0 10px' }}><b>{others.join(', ')}</b> {others.length > 1 ? 'are' : 'is'} in the call now{live.recording ? ' (recording)' : ''}.</p>
      <button className="pri big" disabled={c.joining} onClick={() => joinCall(target, label)}>{c.joining ? 'Joining…' : 'Join the call'}</button>
      <p className="m" style={{ marginTop: 8 }}>Audio only, on Gassit's own server.</p></> : <>
      {c.rec && <p className="tag warn" style={{ display: 'inline-block' }}><span className="dot" />Recording: each person's voice is recorded on their phone and turned into text on Gassit's server</p>}
      <ul className="ppl">{c.ps.map(p => <li key={p.id} className={p.speaking ? 'spk' : ''}>
        <span className="av2">{p.name.slice(0, 2)}</span><span className="nm">{p.name}{p.local ? ' (you)' : ''}</span>
        {(c.hands[p.id]) && <span className="tag warn">✋</span>}
        <span className={'mi' + (p.muted ? ' off' : '')}>{p.muted ? 'Muted' : p.speaking ? 'Speaking' : 'On'}</span>
        {c.info?.facilitator && !p.local && !p.muted && <button className="lk" onClick={() => muteOther(p)}>Mute</button>}
      </li>)}</ul>
      <div className="row" style={{ flexWrap: 'wrap' }}>
        <button className={me?.muted ? 'pri' : ''} onClick={toggleMute}>{me?.muted ? 'Unmute' : 'Mute'}</button>
        <button onClick={toggleHand}>{c.hands[c.info?.me] ? 'Lower hand' : 'Raise hand'}</button>
        {canShare() && <button className={c.sharing ? 'pri' : ''} onClick={toggleShare}>{c.sharing ? 'Stop sharing' : 'Share screen'}</button>}
        {c.info?.facilitator && (c.rec ? <button onClick={recordStop}>Stop recording</button> : <button onClick={recordStart}>Record the meeting</button>)}
        <button className="lk" onClick={leaveCall}>Leave</button></div>
      <p className="m" style={{ marginTop: 8 }}>You can move around the app: the call stays on, with a bar at the bottom of every page.
        {canShare() ? ' To show a document, press Share screen and pick the window or tab with it open.' : ' Screen sharing works from a computer; on a phone you can watch what others share.'}</p></>}
  </div>
}
