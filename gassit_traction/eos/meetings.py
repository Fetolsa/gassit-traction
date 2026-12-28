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


def upcoming(now=None, ahead=60):
    """[(key, name, start (Lagos, aware), where)] for meetings starting within `ahead` minutes or just started."""
    now = now or _now()
    out = []
    for s in frappe.get_all("EOS Session", filters={"session_date": ["is", "set"], "held": 0},
                            fields=["name", "session_type", "session_date", "start_time"]):
        st = datetime.combine(getdate(s.session_date), datetime.strptime((s.start_time or "09:00")[:5], "%H:%M").time()).replace(tzinfo=LAGOS)
        out.append((f"session:{s.name}", session_label(s.session_type), st, "#team" if s.name == "fd" else "#quarter" if s.session_type == "Quarterly" else "#vto"))
    for g in frappe.get_all("Gassit Meeting", filters={"status": "Scheduled", "scheduled_start": ["is", "set"]}, fields=["name", "title", "scheduled_start"]):
        out.append((f"meet:{g.name}", g.title, g.scheduled_start.replace(tzinfo=LAGOS), "#home"))
    cfg = frappe.get_single("Traction Settings")
    if current_step() >= 3 and cfg.l10_day in DAYS and cfg.l10_time:
        st = datetime.combine(now.date(), datetime.strptime(cfg.l10_time[:5], "%H:%M").time()).replace(tzinfo=LAGOS)
        if now.strftime("%A") == cfg.l10_day:
            out.append(("l10:weekly", "weekly meeting", st, "#l10"))
    return [x for x in out if -timedelta(minutes=10) <= x[2] - now <= timedelta(minutes=ahead)]


def remind():
    if not frappe.db.get_single_value("Traction Settings", "nudges_enabled"):
        return
    from gassit_traction.api.sessions import ampm, their_time
    from gassit_traction.eos import nudge
    now = _now()
    _finish_stale_recordings()
    _packs(now)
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
        for m in _who(key) or leaders():
            if frappe.db.get_value("Traction Member", m, "status") in ("Invited", "Deactivated"):
                continue
            if stage == "30":
                yours = their_time(t, None, start.date(), m).replace(" (", "").replace(")", "")
                nudge.send_now(m, f"join:{key}", f"join the {name}, which starts in 30 minutes, at {ampm(t)} Lagos time" + (f" ({yours})" if yours else ""),
                               "join the call from your phone with the button below, or come in person", respect_quiet=False, where=where)
            else:
                nudge.send_now(m, f"join:{key}", f"the {name} is starting now: join the call", None,
                               respect_quiet=False, where=where, channels=("App",))


# ---------------- The pack, 24 hours before; and what's missing, 2 hours before ----------------
def _packs(now):
    from gassit_traction.api.hub import build_pack, my_part
    from gassit_traction.api.sessions import ampm, their_time
    from gassit_traction.eos import nudge
    for key, name, start, where in upcoming(now, ahead=24 * 60):
        mins = (start - now).total_seconds() / 60
        target = key
        if 120 < mins <= 24 * 60:  # 24 hours before, or as soon as a meeting is locked closer than that
            flag = f"gw-meet:{key}:{start.date()}:pack"
            if frappe.cache().get_value(flag, expires=True):
                continue
            frappe.cache().set_value(flag, 1, expires_in_sec=3 * 86400)
            t = start.strftime("%H:%M")
            day = start.strftime("%a %-d %b")
            for m in _who(key) or _people():
                try:
                    p = build_pack(m, target)
                except Exception:  # noqa: BLE001
                    continue
                yours = their_time(t, None, start.date(), m).replace(" (", ", ").replace(")", "")
                todo = "; ".join(x[0].lower() + x[1:] for x in p["my_part"][:2])
                nudge.send_now(m, f"pack:{key}", f"get ready for the {name} on {day} at {ampm(t)} Lagos time{yours}",
                               f"{todo}; the agenda, your full list and a box for questions are in the app",
                               respect_quiet=False, where=where)
                _email_pack(m, p, name, start, where)
        elif key.startswith("l10") and 110 < mins <= 120:  # weekly meeting: what is still missing
            flag = f"gw-meet:{key}:{start.date()}:missing"
            if frappe.cache().get_value(flag, expires=True):
                continue
            frappe.cache().set_value(flag, 1, expires_in_sec=86400)
            for m in _who(key) or _people():
                left = [x for x in my_part(m, target) if x.startswith(("Enter your weekly numbers", "Mark your 90-day"))]
                if left:
                    nudge.send_now(m, f"missing:{key}", "before the weekly meeting in 2 hours: " + "; ".join(x[0].lower() + x[1:] for x in left),
                                   "the numbers and priorities are reviewed at the start of the meeting", respect_quiet=False, where=where)


def _people():
    return [m for m in leaders() if frappe.db.get_value("Traction Member", m, "status") not in ("Invited", "Deactivated")]


def _email_pack(member, p, name, start, where):
    from gassit_traction.api.sessions import ampm, their_time
    from gassit_traction.eos import messaging
    email = frappe.db.get_value("Traction Member", member, "email")
    if not email:
        return
    first = (frappe.db.get_value("Traction Member", member, "member_name") or member).split(" ")[0]
    t = start.strftime("%H:%M")
    lines = [f"Hi {first},", "", f"The {name} is on {start.strftime('%A %-d %B')}, {ampm(p['start'])} to {ampm(p['end'])} Lagos time"
             f"{their_time(p['start'], p['end'], start.date(), member)}." + (f" {p['lead']} leads; {p['facilitator']} keeps time." if p.get("lead") else f" {p['facilitator']} facilitates." if p.get("facilitator") else ""), ""]
    if p.get("outcomes"):
        lines += ["The meeting is done when we have:"] + [f"  {i + 1}. {x}" for i, x in enumerate(p["outcomes"])] + [""]
    lines += ["Agenda (Lagos time):"]
    lines += [f"  {ampm(a)}  {label}" for a, _, label in p["agenda"]]
    lines += ["", "To come prepared:"] + [f"  - {x}" for x in p["my_part"]]
    if p.get("insights"):
        lines += ["", "What the numbers suggest (likely problems to solve):"] + [f"  - {x}" for x in p["insights"]]
    if p.get("problems"):
        lines += ["", "On the problems list so far (the team picks the top 3 in the meeting):"] + [f"  - {x}" for x in p["problems"][:10]]
    if p.get("questions"):
        lines += ["", "Questions sent in so far:"] + [f"  - {q['title']} ({q['raised_by']})" for q in p["questions"]]
    lines += ["", "Send a question or a problem you want covered, so it is on the list for the meeting:", messaging.app_path(f"/{where}"),
              "", "Start on time, end on time, phones away.", "", "The Gassit Way"]
    try:
        messaging.send_email(frappe.get_single("Traction Settings"), email, f"Your pack for the {name}, {start.strftime('%a %-d %b')}", "\n".join(lines))
    except Exception:  # noqa: BLE001
        frappe.log_error(title="Gassit Way: pack email failed")


def _who(key):
    """Named people only, for meetings scheduled for a few (None means all leaders)."""
    if key.startswith("meet:"):
        from gassit_traction.api.hub import invitees
        return invitees(key[5:]) or None
    return None


def _finish_stale_recordings():
    """A call recording nobody stopped (the facilitator dropped or moved to another call) is finished and sent for
    transcription once no voice has been added for 20 minutes."""
    from datetime import timedelta as _td
    from gassit_traction.api.voice import _enqueue
    cut = now_datetime() - _td(minutes=20)
    for r in frappe.get_all("Gassit Recording", filters={"kind": "Meeting", "mode": "Call", "status": "Recording", "creation": ["<", cut]}, pluck="name"):
        last = frappe.db.sql("select max(modified) from `tabGassit Recording` where parent_recording=%s", r)[0][0]
        if last and last > cut:
            continue
        frappe.db.sql("update `tabGassit Recording` set status='Queued' where parent_recording=%s and status='Recording'", r)
        frappe.db.set_value("Gassit Recording", r, "status", "Queued")
        _enqueue(r)
