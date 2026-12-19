import { createRoot } from 'react-dom/client'
import App from './App'
import './styles.css'

createRoot(document.getElementById('root')!).render(<App />)

// Register the service worker (served from /traction-sw.js) for the installable PWA and push.
if ('serviceWorker' in navigator) {
  navigator.serviceWorker.register('/traction-sw.js', { scope: '/traction' }).catch(() => { /* app still works without it */ })
}
