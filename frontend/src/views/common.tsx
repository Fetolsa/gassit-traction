import { useApp, can } from '../ctx'

export const ASSET = '/assets/gassit_traction/frontend/'
/** The Gassit mark. `light` is the white-and-blue version for the dark background. */
export const Flame = ({ className, light }: { className?: string; light?: boolean }) => (
  <img className={className} src={ASSET + (light ? 'logo-mark-light.png' : 'logo-mark.png')} alt="" aria-hidden="true" />
)
export const Wordmark = ({ height = 24 }: { height?: number }) => <img src={ASSET + 'logo-wordmark-light.png'} alt="Gassit" style={{ height, width: 'auto', display: 'block' }} />
export const Lock = () => <svg className="lock" viewBox="0 0 24 24" aria-hidden="true"><rect x="5" y="11" width="14" height="10" rx="2" /><path d="M8 11V7a4 4 0 0 1 8 0v4" /></svg>

let AC: AudioContext | undefined
export const prime = () => { try { AC = AC || new (window.AudioContext || (window as any).webkitAudioContext)(); AC.resume?.() } catch { /* no audio */ } }
/** The Gassit chime: three rising notes. Plays in the app; lock-screen sound comes with the native wrapper. */
export function chime() {
  try {
    prime(); if (!AC) return
    const t = AC.currentTime
    ;[784, 1047, 1568].forEach((f, i) => {
      const o = AC!.createOscillator(), g = AC!.createGain(), a = t + i * 0.13
      o.type = 'sine'; o.frequency.value = f
      g.gain.setValueAtTime(0, a); g.gain.linearRampToValueAtTime(0.22, a + 0.02); g.gain.exponentialRampToValueAtTime(0.001, a + 0.6)
      o.connect(g).connect(AC!.destination); o.start(a); o.stop(a + 0.65)
    })
  } catch { /* no audio */ }
}

export function GateList({ gates }: { gates: { label: string; ok: boolean }[] }) {
  return <ul className="gl">{gates.map((g, i) => <li key={i} className={g.ok ? 'y' : ''}><i /><span>{g.label}</span></li>)}</ul>
}

/** Shown on the tool page for the current step: the gates and the sign-off button. */
export function StepBox({ step }: { step: number }) {
  const { st, act, nav, notify, busy } = useApp()
  if (st.step !== step || step >= 8) return null
  const ok = st.gates_ok, ap = can.approver(st)
  const signOff = async () => {
    const r = await act('api.state.sign_off')
    if (r) { notify(`Step ${step} signed off. Step ${step + 1}: ${st.steps[step + 1].title} is open.`); nav(st.steps[step + 1].tool) }
  }
  return (
    <div className="card" style={{ borderColor: 'var(--sky)' }}>
      <div className="row sp"><h3 style={{ margin: 0 }}>Step {step}: {st.steps[step].title}</h3><button className="lk" onClick={() => nav('journey')}>Journey</button></div>
      <GateList gates={st.gates} />
      <button className="pri" disabled={!ok || !ap || busy} onClick={signOff}>Sign off and unlock step {step + 1}</button>
      {!ap ? <p className="m" style={{ margin: '8px 0 0' }}>The Visionary or the Integrator signs off each step.</p>
        : !ok ? <p className="m" style={{ margin: '8px 0 0' }}>Every item above must be ticked before sign-off.</p> : null}
    </div>
  )
}

export function ScopeTog() {
  const { scope, setScope } = useApp()
  return <div className="tog" role="group" aria-label="Show">
    <button className={scope === 'me' ? 'on' : ''} onClick={() => setScope('me')}>Mine</button>
    <button className={scope === 'all' ? 'on' : ''} onClick={() => setScope('all')}>Everyone</button>
  </div>
}

export const Opts = ({ list, blank }: { list: string[]; blank?: string }) => <>{blank !== undefined && <option value="">{blank}</option>}{list.map(p => <option key={p} value={p}>{p}</option>)}</>

export function Yn({ value, onChange, disabled, labels = ['Yes', 'No'] }: { value?: string; onChange: (v: string) => void; disabled?: boolean; labels?: [string, string] | string[] }) {
  const next = value === 'Yes' ? 'No' : value === 'No' ? '' : 'Yes'
  return <button className={`yn ${value === 'Yes' ? 'y' : value === 'No' ? 'n' : ''}`} disabled={disabled} onClick={() => onChange(next)}>{value === 'Yes' ? labels[0] : value === 'No' ? labels[1] : '—'}</button>
}
