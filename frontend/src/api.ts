// Thin client for the Frappe whitelisted methods in gassit_traction.api.*

declare global {
  interface Window { csrf_token?: string; frappe_user?: string }
}

const csrf = () => {
  const t = window.csrf_token || ''
  return t.includes('{{') ? '' : t
}

export const user = () => {
  const u = window.frappe_user || ''
  return u.includes('{{') ? '' : u
}

function serverMessage(j: any): string {
  try {
    if (j?._server_messages) {
      return JSON.parse(j._server_messages).map((x: string) => {
        const m = JSON.parse(x).message as string
        return m.replace(/<[^>]+>/g, '')
      }).join(' ')
    }
  } catch { /* fall through */ }
  if (typeof j?.exception === 'string') return j.exception.split(':').slice(1).join(':').trim()
  return typeof j?.message === 'string' ? j.message : ''
}

export async function call<T = any>(method: string, args: Record<string, unknown> = {}): Promise<T> {
  const body = new URLSearchParams()
  for (const [k, v] of Object.entries(args)) {
    if (v === undefined) continue
    body.append(k, v !== null && typeof v === 'object' ? JSON.stringify(v) : String(v ?? ''))
  }
  const r = await fetch('/api/method/gassit_traction.' + method, {
    method: 'POST',
    headers: { 'X-Frappe-CSRF-Token': csrf(), Accept: 'application/json' },
    body,
    credentials: 'include',
  })
  const j = await r.json().catch(() => ({}))
  if (!r.ok) throw new Error(serverMessage(j) || r.statusText || 'Something went wrong')
  return j.message as T
}

export async function login(usr: string, pwd: string) {
  const r = await fetch('/api/method/login', {
    method: 'POST', headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
    body: JSON.stringify({ usr, pwd }), credentials: 'include',
  })
  const j = await r.json().catch(() => ({}))
  if (!r.ok) throw new Error(serverMessage(j) || 'Check your email and password.')
  return j
}

export async function logout() {
  await fetch('/api/method/logout', { method: 'POST', headers: { 'X-Frappe-CSRF-Token': csrf() }, credentials: 'include' })
}
