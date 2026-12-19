import { createContext, useContext } from 'react'

export type Sheet = null | { k: 'prof' } | { k: 'mem'; n: string | null } | { k: 'tr'; m: string } | { k: 'cell'; m: string; w: string }

export interface Ctx {
  st: any
  view: string
  nav: (v: string) => void
  refresh: () => Promise<void>
  /** Call an API method, refresh state, show the optional success toast. Returns the result or undefined on error. */
  act: (method: string, args?: Record<string, unknown>, ok?: string) => Promise<any>
  toast: (text: string, sub?: string, err?: boolean) => void
  notify: (text: string) => void
  sheet: Sheet
  setSheet: (s: Sheet) => void
  scope: 'me' | 'all'
  setScope: (s: 'me' | 'all') => void
  busy: boolean
}

export const C = createContext<Ctx>(null as unknown as Ctx)
export const useApp = () => useContext(C)

/** Small helpers derived from state */
export const can = {
  unlocked: (st: any, tool: string) => st.step >= (st.unlock?.[tool] ?? 0),
  leader: (st: any) => !!st.me?.leader,
  admin: (st: any) => !!st.me?.admin,
  approver: (st: any) => !!st.me?.approver,
}
