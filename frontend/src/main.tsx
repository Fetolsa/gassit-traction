import { createRoot } from 'react-dom/client'
import App from './App'
import './styles.css'
import { call } from './api'

// Opened from a nudge? Record which channel brought the person here, then tidy the address bar.
try {
  const q = new URLSearchParams(location.search), n = q.get('n')
  if (n) {
    call('eos.nudge.opened', { token: n }).catch(() => {})
    q.delete('n')
    history.replaceState(null, '', location.pathname + (q.toString() ? '?' + q.toString() : '') + location.hash)
  }
} catch { /* ignore */ }
if ('serviceWorker' in navigator) navigator.serviceWorker.addEventListener('message', (e: MessageEvent) => {
  try { const n = new URL(e.data?.url || '', location.origin).searchParams.get('n'); if (n) call('eos.nudge.opened', { token: n }).catch(() => {}) } catch { /* ignore */ }
})

createRoot(document.getElementById('root')!).render(<App />)

// Register the service worker (served from /traction-sw.js) for the installable PWA and push.
if ('serviceWorker' in navigator) {
  navigator.serviceWorker.register('/traction-sw.js', { scope: '/traction' }).catch(() => { /* app still works without it */ })
}
