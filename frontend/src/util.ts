export const MO = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
export const MF = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December']
export const DN = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat']

/** Parse a Frappe date (YYYY-MM-DD) as a local date. */
export const pd = (s?: string | null) => {
  if (!s) return null
  const [y, m, d] = String(s).slice(0, 10).split('-').map(Number)
  return new Date(y, m - 1, d)
}
export const iso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
export const fd = (s?: string | Date | null) => {
  const d = s instanceof Date ? s : pd(s as string)
  return d ? `${DN[d.getDay()]} ${d.getDate()} ${MO[d.getMonth()]}` : ''
}
export const addDays = (d: Date, n: number) => { const x = new Date(d); x.setDate(x.getDate() + n); return x }
export const monday = (d: Date) => addDays(d, -((d.getDay() + 6) % 7))
export const lines = (t?: string | null) => (t || '').split('\n').map(x => x.trim()).filter(Boolean)
export const mmss = (s: number) => `${String(Math.floor(s / 60)).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`
export const toHouston = (t?: string) => {
  if (!t) return ''
  const [h, m] = t.split(':').map(Number)
  return `${String((h - 7 + 24) % 24).padStart(2, '0')}:${String(m).padStart(2, '0')}`
}

export const UNIT: Record<string, string> = { Count: '', Tonnes: 't', Percent: '%', 'Naira million': '₦m', 'Naira thousand': '₦k' }
export function fmt(m: any, v: number | null | undefined) {
  if (v === null || v === undefined || (v as any) === '') return ''
  const u = UNIT[m.unit] ?? ''
  const n = Number(v)
  const s = Number.isInteger(n) ? String(n) : n.toFixed(1)
  return u === '%' ? s + '%' : u === '₦m' ? '₦' + s + 'm' : u === '₦k' ? '₦' + s + 'k' : u === 't' ? s + ' t' : s
}
export const goalText = (m: any) => (m.goal === null || m.goal === undefined ? 'goal to set' : (m.goal_type === 'At most' ? '≤ ' : '≥ ') + fmt(m, m.goal))
export function status(m: any, v: number | null | undefined) {
  if (v === null || v === undefined) return 'e'
  if (!m.ready || m.goal === null || m.goal === undefined) return 'n'
  return (m.goal_type === 'At most' ? v <= m.goal : v >= m.goal) ? 'g' : 'r'
}
