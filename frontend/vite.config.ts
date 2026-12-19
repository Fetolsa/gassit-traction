import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Built into the Frappe app and served at /traction
export default defineConfig({
  plugins: [react()],
  base: '/assets/gassit_traction/frontend/',
  build: { outDir: '../gassit_traction/public/frontend', emptyOutDir: true },
  server: {
    port: 8080,
    proxy: { '^/(api|assets|files|login)': { target: process.env.FRAPPE_URL || 'http://127.0.0.1:8000', changeOrigin: true } },
  },
})
