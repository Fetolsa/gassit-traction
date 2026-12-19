// Sessions are stored in Lagos time (UTC+1 all year). Everyone also sees their own phone's time zone,
// named by its city (e.g. "Chicago", "New York", "London"), with daylight saving handled for that date.
export type Zone = 'Lagos' | 'Mine'

const LAGOS = 60 // minutes ahead of UTC
export const myTz = () => { try { return Intl.DateTimeFormat().resolvedOptions().timeZone || 'Africa/Lagos' } catch { return 'Africa/Lagos' } }

/** Minutes ahead of UTC for a time zone on a date. */
export const offsetOf = (tz: string, date: string) => {
  try {
    const d = new Date(`${date || new Date().toISOString().slice(0, 10)}T12:00:00Z`)
    const s = new Intl.DateTimeFormat('en-US', { timeZone: tz, timeZoneName: 'shortOffset' }).formatToParts(d).find(p => p.type === 'timeZoneName')?.value || 'GMT+1'
    const m = s.match(/GMT([+-])(\d{1,2})(?::(\d{2}))?/)
    return m ? (m[1] === '-' ? -1 : 1) * (+m[2] * 60 + +(m[3] || 0)) : 0
  } catch { return LAGOS }
}
/** The city part of a time zone name: America/New_York -> New York */
export const cityOf = (tz: string) => (tz.split('/').pop() || tz).replace(/_/g, ' ')
/** True when this person's clock matches Lagos on that date, so one time is enough. */
export const sameAsLagos = (date: string, tz = myTz()) => offsetOf(tz, date) === LAGOS

const toMin = (t: string) => +t.slice(0, 2) * 60 + +t.slice(3, 5)
const toHHMM = (m: number) => { m = ((m % 1440) + 1440) % 1440; return `${String(Math.floor(m / 60)).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}` }
export const lagosToMine = (t: string, date: string, tz = myTz()) => toHHMM(toMin(t) - LAGOS + offsetOf(tz, date))
export const mineToLagos = (t: string, date: string, tz = myTz()) => toHHMM(toMin(t) + LAGOS - offsetOf(tz, date))
export const inZone = (lagos: string, z: Zone, date: string) => z === 'Lagos' ? lagos : lagosToMine(lagos, date)
export const fromZone = (t: string, z: Zone, date: string) => z === 'Lagos' ? t : mineToLagos(t, date)

/** 09:00 -> "9:00 am", 13:30 -> "1:30 pm", 12:00 -> "12 noon" */
export const ampm = (t: string) => {
  const h = +t.slice(0, 2), m = t.slice(3, 5)
  if (h === 12 && m === '00') return '12 noon'
  if (h === 0 && m === '00') return 'midnight'
  return `${h % 12 || 12}:${m} ${h < 12 ? 'am' : 'pm'}`
}
/** "2:00 pm to 6:00 pm in Lagos · 9:00 am to 1:00 pm your time (New York)"; Lagos only for people on Lagos time. */
export const both = (a: string, b: string, date: string) => {
  const lagos = `${ampm(a)} to ${ampm(b)} in Lagos`
  return sameAsLagos(date) ? lagos : `${lagos} · ${ampm(lagosToMine(a, date))} to ${ampm(lagosToMine(b, date))} your time (${cityOf(myTz())})`
}
/** Just "your time" for a single Lagos time, or '' on Lagos time. */
export const mine = (t: string, date: string) => sameAsLagos(date) ? '' : `${ampm(lagosToMine(t, date))} your time (${cityOf(myTz())})`

/** A warning when the window is very early or late in Lagos or for this person. */
export const oddHours = (a: string, b: string, date: string) => {
  const out: string[] = []
  if (!sameAsLagos(date)) {
    const ma = toMin(lagosToMine(a, date)), mb = toMin(lagosToMine(b, date))
    if (ma < 7 * 60 || mb > 22 * 60 || mb < ma) out.push(`very early or late for you in ${cityOf(myTz())}`)
  }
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
export const myZone = (): Zone => sameAsLagos('') ? 'Lagos' : 'Mine'
