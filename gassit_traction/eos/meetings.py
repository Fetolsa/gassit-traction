"""Reminders as meetings start: 30 minutes before (WhatsApp and app notification) and at the start (app notification),
each with a button that opens the meeting in the app, where the call is joined. Runs every 5 minutes."""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import frappe
from frappe.utils import get_system_timezone, getdate, now_datetime

from gassit_traction.eos.common import current_step, leaders, session_label

LAGOS = ZoneInfo("Africa/Lagos")
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def _now():
    return now_datetime().replace(tzinfo=ZoneInfo(get_system_timezone() or "Africa/Lagos")).astimezone(LAGOS)


def upcoming(now=None):
    """[(key, name, start (Lagos, aware), where)] for meetings starting within the next hour or just started."""
    now = now or _now()
    out = []
    for s in frappe.get_all("EOS Session", filters={"session_date": ["is", "set"], "held": 0},
                            fields=["name", "session_type", "session_date", "start_time"]):
        st = datetime.combine(getdate(s.session_date), datetime.strptime((s.start_time or "09:00")[:5], "%H:%M").time()).replace(tzinfo=LAGOS)
        out.append((f"session:{s.name}", session_label(s.session_type), st, "#team" if s.name == "fd" else "#vto"))
    cfg = frappe.get_single("Traction Settings")
    if current_step() >= 3 and cfg.l10_day in DAYS and cfg.l10_time:
        st = datetime.combine(now.date(), datetime.strptime(cfg.l10_time[:5], "%H:%M").time()).replace(tzinfo=LAGOS)
        if now.strftime("%A") == cfg.l10_day:
            out.append(("l10:weekly", "weekly meeting", st, "#l10"))
    return [x for x in out if -timedelta(minutes=10) <= x[2] - now <= timedelta(minutes=60)]


def remind():
    if not frappe.db.get_single_value("Traction Settings", "nudges_enabled"):
        return
    from gassit_traction.api.sessions import ampm, their_time
    from gassit_traction.eos import nudge
    now = _now()
    for key, name, start, where in upcoming(now):
        mins = (start - now).total_seconds() / 60
        stage = "30" if 20 < mins <= 35 else "0" if -5 <= mins <= 3 else None
        if not stage:
            continue
        flag = f"gw-meet:{key}:{start.date()}:{stage}"
        if frappe.cache().get_value(flag, expires=True):
            continue
        frappe.cache().set_value(flag, 1, expires_in_sec=2 * 86400)
        t = start.strftime("%H:%M")
        for m in leaders():
            if frappe.db.get_value("Traction Member", m, "status") in ("Invited", "Deactivated"):
                continue
            if stage == "30":
                yours = their_time(t, None, start.date(), m).replace(" (", "").replace(")", "")
                nudge.send_now(m, f"join:{key}", f"join the {name}, which starts in 30 minutes, at {ampm(t)} Lagos time" + (f" ({yours})" if yours else ""),
                               "join the call from your phone with the button below, or come in person", respect_quiet=False, where=where)
            else:
                nudge.send_now(m, f"join:{key}", f"the {name} is starting now: join the call", None,
                               respect_quiet=False, where=where, channels=("App",))
