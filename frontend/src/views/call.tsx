import { useEffect, useRef, useState } from 'react'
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

export function CallPanel({ target, label }: { target: string; label: string }) {
  const { st, toast } = useApp()
  const [on, setOn] = useState<boolean | null>(null)
  const [room, setRoom] = useState<Room | null>(null)
  const [info, setInfo] = useState<any>(null)
  const [ps, setPs] = useState<P[]>([])
  const [hands, setHands] = useState<Record<string, boolean>>({})
  const [rec, setRec] = useState<string | null>(null)
  const [secs, setSecs] = useState(0), [joining, setJoining] = useState(false)
  const roomRef = useRef<Room | null>(null), audio = useRef<HTMLDivElement>(null), track = useRef<VoiceTrack | null>(null), lock = useRef<any>(null), clock = useRef<number>()

  const [live, setLive] = useState<{ in: string[]; recording: boolean }>({ in: [], recording: false })
  useEffect(() => { call('api.rtc.enabled').then(setOn).catch(() => setOn(false)) }, [])
  useEffect(() => {
    if (!on || room) return
    const look = () => call('api.rtc.status', { target }).then(setLive).catch(() => {})
    look(); const t = window.setInterval(look, 15000); return () => clearInterval(t)
  }, [on, room, target])
  useEffect(() => () => { leave() }, [])  // eslint-disable-line react-hooks/exhaustive-deps

  const refresh = (r: Room) => {
    const all: Participant[] = [r.localParticipant, ...Array.from(r.remoteParticipants.values())]
    setPs(all.map(p => ({ id: p.identity, name: p.name || p.identity, muted: !p.isMicrophoneEnabled, speaking: p.isSpeaking, hand: false, local: p === r.localParticipant,
      micSid: p.getTrackPublication(Track.Source.Microphone)?.trackSid })))
  }
  const startTrack = async (r: Room, parent: string) => {
    if (track.current) return
    const mic = r.localParticipant.getTrackPublication(Track.Source.Microphone)?.track?.mediaStreamTrack
    if (!mic) return
    const t = new VoiceTrack(new MediaStream([mic])); track.current = t
    try { await t.start(parent) } catch { track.current = null }
  }
  const stopTrack = async () => { const t = track.current; track.current = null; await t?.stop() }

  const joinCall = async () => {
    setJoining(true)
    try {
      const j = await call('api.rtc.join', { target })
      const r = new Room({ adaptiveStream: true, dynacast: true, audioCaptureDefaults: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } })
      r.on(RoomEvent.TrackSubscribed, (t) => { if (t.kind === Track.Kind.Audio) { const el = t.attach(); el.setAttribute('data-gw', '1'); audio.current?.appendChild(el) } })
        .on(RoomEvent.TrackUnsubscribed, (t) => { t.detach().forEach(el => el.remove()) })
        .on(RoomEvent.ParticipantConnected, () => refresh(r)).on(RoomEvent.ParticipantDisconnected, () => refresh(r))
        .on(RoomEvent.ActiveSpeakersChanged, () => refresh(r)).on(RoomEvent.TrackMuted, () => refresh(r)).on(RoomEvent.TrackUnmuted, () => refresh(r))
        .on(RoomEvent.LocalTrackPublished, () => refresh(r))
        .on(RoomEvent.Reconnecting, () => toast('Connection weak: reconnecting…', 'Meeting'))
        .on(RoomEvent.Disconnected, () => { stopTrack(); roomRef.current = null; setRoom(null); setRec(null); clearInterval(clock.current) })
        .on(RoomEvent.DataReceived, (payload, p?: RemoteParticipant) => {
          try {
            const m = JSON.parse(dec.decode(payload))
            if (m.t === 'hand' && p) setHands(h => ({ ...h, [p.identity]: !!m.on }))
            if (m.t === 'rec') { if (m.on) { setRec(m.name); startTrack(r, m.name) } else { setRec(null); stopTrack() } }
          } catch { /* ignore */ }
        })
      await r.connect(j.url, j.token)
      await r.localParticipant.setMicrophoneEnabled(true)
      await r.startAudio()
      lock.current = await (navigator as any).wakeLock?.request('screen').catch(() => null)
      setInfo(j); setRoom(r); roomRef.current = r; refresh(r)
      setSecs(0); clock.current = window.setInterval(() => setSecs(x => x + 1), 1000)
      if (j.recording) { setRec(j.recording.name); startTrack(r, j.recording.name) }
    } catch (e: any) {
      toast(e?.name === 'NotAllowedError' ? 'Microphone blocked. Allow the microphone for this site in your browser settings.' : (e.message || 'Could not join the meeting.'), 'Meeting', true)
    } finally { setJoining(false) }
  }
  async function leave() {
    await stopTrack()
    lock.current?.release?.(); clearInterval(clock.current)
    const r = roomRef.current; roomRef.current = null
    if (r) { await r.disconnect(); setRoom(null) }
    audio.current?.replaceChildren()
  }
  const send = (m: any) => room?.localParticipant.publishData(enc.encode(JSON.stringify(m)), { reliable: true })
  const me = ps.find(p => p.local)
  const toggleMute = async () => { if (!room) return; await room.localParticipant.setMicrophoneEnabled(!room.localParticipant.isMicrophoneEnabled); refresh(room) }
  const toggleHand = () => { const v = !hands[info.me]; setHands(h => ({ ...h, [info.me]: v })); send({ t: 'hand', on: v }) }
  const muteOther = async (p: P) => { if (!p.micSid) return; try { await call('api.rtc.mute', { target, identity: p.id, track_sid: p.micSid }) } catch (e: any) { toast(e.message, 'Meeting', true) } }
  const recordStart = async () => {
    try { const r0 = await call('api.rtc.record_start', { target }); setRec(r0.name); send({ t: 'rec', on: true, name: r0.name }); if (room) startTrack(room, r0.name) }
    catch (e: any) { toast(e.message, 'Recording', true) }
  }
  const recordStop = async () => {
    const name = rec; if (!name) return
    send({ t: 'rec', on: false }); setRec(null); await stopTrack()
    try { await call('api.rtc.record_stop', { name }); toast('Recording stopped. Each person\u2019s voice is being turned into text on Gassit\u2019s server; the notes follow.') }
    catch (e: any) { toast(e.message, 'Recording', true) }
  }

  if (!st.me.leader || on === null) return null
  if (!on) return null
  const others = live.in.filter(n => n !== st.me.name)
  if (!room && !others.length) return <div className="slim"><div><b>{label}</b><span className="m">No call right now</span></div>
    <button disabled={joining} onClick={joinCall}>{joining ? 'Starting…' : 'Start a call'}</button></div>
  return <div className="card call">
    <div ref={audio} style={{ display: 'none' }} />
    <div className="hd"><h3 style={{ margin: 0 }}>{label}</h3>{room && <span className="tag ok">{mmss(secs)}</span>}</div>
    {!room ? <>
      <p style={{ margin: '6px 0 10px' }}><b>{others.join(', ')}</b> {others.length > 1 ? 'are' : 'is'} in the call now{live.recording ? ' (recording)' : ''}.</p>
      <button className="pri big" disabled={joining} onClick={joinCall}>{joining ? 'Joining…' : 'Join the call'}</button>
      <p className="m" style={{ marginTop: 8 }}>Audio only, on Gassit's own server.</p></> : <>
      {rec && <p className="tag warn" style={{ display: 'inline-block' }}><span className="dot" />Recording: each person's voice is recorded on their phone and turned into text on Gassit's server</p>}
      <ul className="ppl">{ps.map(p => <li key={p.id} className={p.speaking ? 'spk' : ''}>
        <span className="av2">{p.name.slice(0, 2)}</span><span className="nm">{p.name}{p.local ? ' (you)' : ''}</span>
        {(hands[p.id]) && <span className="tag warn">✋</span>}
        <span className={'mi' + (p.muted ? ' off' : '')}>{p.muted ? 'Muted' : p.speaking ? 'Speaking' : 'On'}</span>
        {info?.facilitator && !p.local && !p.muted && <button className="lk" onClick={() => muteOther(p)}>Mute</button>}
      </li>)}</ul>
      <div className="row" style={{ flexWrap: 'wrap' }}>
        <button className={me?.muted ? 'pri' : ''} onClick={toggleMute}>{me?.muted ? 'Unmute' : 'Mute'}</button>
        <button onClick={toggleHand}>{hands[info?.me] ? 'Lower hand' : 'Raise hand'}</button>
        {info?.facilitator && (rec ? <button onClick={recordStop}>Stop recording</button> : <button onClick={recordStart}>Record the meeting</button>)}
        <button className="lk" onClick={leave}>Leave</button></div>
      <p className="m" style={{ marginTop: 8 }}>Keep the app open during the meeting. You can scroll the agenda, problems and actions below while you talk.</p></>}
  </div>
}
