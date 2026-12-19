# The Gassit Way

How Gassit runs: EOS (from the book Traction) inside OyaSync/ERPNext. The Python package stays `gassit_traction`; everything people see says "The Gassit Way". A Frappe app (`gassit_traction`) with a React + TypeScript PWA served at `/traction`.

The app follows the EOS order from Traction: each step is gated and signed off by the Visionary or Integrator before the next opens.

| Step | Opens |
|---|---|
| 0 Leadership team on the platform + Focus Day date poll | Team, Messages |
| 1 Accountability Chart (structure first, then names, GWC) | Accountability Chart |
| 2 Rocks (3–7 company Rocks) | Rocks |
| 3 Meeting Pulse (L10 set-up, first L10) | L10, Issues, To-dos, Calendar |
| 4 Scorecard (5–15 measurables) + data clean-up | Scorecard |
| 5 Vision Building Day 1 (date poll, private input, Claude pre-read, session, everyone in) | V/TO vision |
| 6 Vision Building Day 2 | V/TO traction, People Analyzer |
| 7 Running on EOS (12+ L10s, quarterly, People Analyzer) → roll-out to staff | |
| 8 Process and Everyone Has a Number | Process |

## Install

```bash
bench get-app https://github.com/Fetolsa/gassit-traction
bench --site <site> install-app gassit_traction
bench --site <site> set-config time_zone Africa/Lagos   # or System Settings
```

Install seeds the five leaders, staff (held until roll-out), the default Accountability Chart structure, data clean-up items, the Focus Day / Vision Building date polls and the 11 Dec 2026 V/TO draft. **Correct the sample emails and WhatsApp numbers on the Team page before sending invites.**

## First run

1. Install the app on a staging site first, then production.
2. Log in to Desk as Administrator, open **Traction Member** and correct each leader's email and WhatsApp number (the seeded ones are placeholders).
3. Open **/traction** as Administrator (acts as Tolu, the Admin member). On the Team page, send the five leaders their invites, Tolu included. Each invite creates their user with the right Traction role.
4. Fill **Traction Settings** (below), then run the Focus Day date poll on the Team page.

## Settings (Traction Settings)

- **WhatsApp (WABA):** phone number ID, access token, verify token. Webhook URL: `/api/method/gassit_traction.eos.messaging.whatsapp_webhook`. Create these approved templates in WhatsApp Manager, each with one body variable `{{1}}` (first name): `gassit_invite`, `gassit_session_booked`, `gassit_input_due`, `gassit_preread_ready`, `gassit_numbers_due`, `gassit_todo_due`, `gassit_l10_reminder`, `gassit_l10_summary`, `gassit_eos_step`, `gassit_verify_request`, `gassit_cleanup_due`.
- **Claude:** Anthropic API key and model (default `claude-sonnet-5-5`). Used server-side only for "Bring it together".
- **Web push:** install pywebpush without upgrading cryptography, then make the keys:
  `uv pip install pywebpush "cryptography==$(./env/bin/python -c 'import cryptography;print(cryptography.__version__)')" --python env/bin/python`
  `bench --site <site> execute gassit_traction.eos.push.make_vapid_keys`
- **Scorecard auto-fill:** adjust item group, customer groups and warehouse names at the top of `eos/scorecard.py`.

## Frontend

```bash
cd frontend && npm install && npm run build   # outputs to gassit_traction/public/frontend and www/traction.html
```
