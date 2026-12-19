// Lagos (UTC+1 all year) and Houston (America/Chicago, with daylight saving). Sessions are stored in Lagos time.
export type Zone = 'Lagos' | 'Houston'

const chicagoOffset = (date: string) => {
  try {
    const d = new Date(`${date || new Date().toISOString().slice(0, 10)}T12:00:00Z`)
    const s = new Intl.DateTimeFormat('en-US', { timeZone: 'America/Chicago', timeZoneName: 'shortOffset' }).formatToParts(d).find(p => p.type === 'timeZoneName')?.value || 'GMT-6'
    return parseInt(s.replace('GMT', ''), 10) || -6
  } catch { return -6 }
}
/** Hours Lagos is ahead of Houston on that date (7 in winter, 6 in summer). */
export const gap = (date: string) => 1 - chicagoOffset(date)

const toMin = (t: string) => +t.slice(0, 2) * 60 + +t.slice(3, 5)
const toHHMM = (m: number) => { m = ((m % 1440) + 1440) % 1440; return `${String(Math.floor(m / 60)).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}` }
export const lagosToHouston = (t: string, date: string) => toHHMM(toMin(t) - gap(date) * 60)
export const houstonToLagos = (t: string, date: string) => toHHMM(toMin(t) + gap(date) * 60)
export const inZone = (lagos: string, z: Zone, date: string) => z === 'Lagos' ? lagos : lagosToHouston(lagos, date)
export const fromZone = (t: string, z: Zone, date: string) => z === 'Lagos' ? t : houstonToLagos(t, date)

/** 09:00 -> "9:00 am", 13:30 -> "1:30 pm", 12:00 -> "12 noon" */
export const ampm = (t: string) => {
  const h = +t.slice(0, 2), m = t.slice(3, 5)
  if (h === 12 && m === '00') return '12 noon'
  if (h === 0 && m === '00') return 'midnight'
  return `${h % 12 || 12}:${m} ${h < 12 ? 'am' : 'pm'}`
}
export const both = (a: string, b: string, date: string) =>
  `${ampm(a)} to ${ampm(b)} in Lagos · ${ampm(lagosToHouston(a, date))} to ${ampm(lagosToHouston(b, date))} in Houston`

/** A warning when the window is very early or late for either city. */
export const oddHours = (a: string, b: string, date: string) => {
  const ha = toMin(lagosToHouston(a, date)), hb = toMin(lagosToHouston(b, date))
  const out: string[] = []
  if (ha < 7 * 60 || hb > 22 * 60 || hb < ha) out.push('very early or late in Houston')
  if (toMin(a) < 7 * 60 || toMin(b) > 21 * 60) out.push('very early or late in Lagos')
  return out.join(' and ')
}

// Quick windows, in Lagos time
export const PRESETS: { label: string; start: string; end: string }[] = [
  { label: 'Morning', start: '09:00', end: '13:00' },
  { label: 'Afternoon', start: '14:00', end: '18:00' },
  { label: 'Full day', start: '09:00', end: '17:00' },
]
export const SLOTS = Array.from({ length: 48 }, (_, i) => toHHMM(i * 30))
export const myZone = (): Zone => { try { return Intl.DateTimeFormat().resolvedOptions().timeZone === 'America/Chicago' ? 'Houston' : 'Lagos' } catch { return 'Lagos' } }
