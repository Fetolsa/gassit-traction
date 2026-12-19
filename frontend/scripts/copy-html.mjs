// Copy the built index.html into the Frappe app's www folder so /traction serves it (rendered with Jinja for the CSRF token).
import { copyFileSync, mkdirSync } from 'node:fs'
mkdirSync('../gassit_traction/www', { recursive: true })
copyFileSync('../gassit_traction/public/frontend/index.html', '../gassit_traction/www/traction.html')
copyFileSync('public/traction-sw.js', '../gassit_traction/www/traction-sw.js')
console.log('Copied index.html to www/traction.html and the service worker to www/traction-sw.js')
