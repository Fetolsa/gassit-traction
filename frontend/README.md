# Gassit Traction PWA

React + TypeScript, built with Vite into `gassit_traction/public/frontend` and served by Frappe at `/traction`
(`www/traction.html` is the built `index.html`, rendered with Jinja for the CSRF token).

```bash
npm install
FRAPPE_URL=http://127.0.0.1:8000 npm run dev   # dev server on :8080 proxying the bench
npm run build                                  # writes the built app into the Frappe app; commit the output
```

Screens map one-to-one to the EOS journey: Journey, Team, Accountability Chart, Rocks, L10, Issues, To-dos,
Scorecard (builder at step 4, tracking after), V/TO with the Vision Building session flow, People Analyzer,
Calendar, Messages, Process. Each tool is locked until its EOS step.
