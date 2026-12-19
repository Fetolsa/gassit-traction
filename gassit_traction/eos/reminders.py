"""Scheduled reminders. Each person's notification preferences decide the channel."""
import frappe
from frappe.utils import add_days, getdate, today

from gassit_traction.eos import messaging
from gassit_traction.eos.common import session_label, current_step, leaders
from gassit_traction.eos.scorecard import is_ready, last_week

PREF_KEYS = {"numbers_due": "Numbers due", "todo_due": "To-dos due", "input_due": "EOS steps",
             "l10_reminder": "L10 starting", "verify": "Verify requests", "cleanup": "Verify requests"}


def channel_for(member, template):
    prefs = frappe.parse_json(frappe.db.get_value("Traction Member", member, "notification_prefs") or "{}") or {}
    p = prefs.get(PREF_KEYS.get(template, "Team messages"), {"w": True, "e": False})
    wa, em = bool(p.get("w", True)), bool(p.get("e", False))
    return "WhatsApp and email" if wa and em else "Email" if em else "WhatsApp"


def _send_each(members, template):
    for m in members:
        messaging.send([m], channel_for(m, template), template)


def numbers_due():
    if current_step() < 5:
        return
    start, _ = last_week()
    start = add_days(start, 7)  # this week's numbers, due Friday
    owners = set()
    for m in frappe.get_all("Scorecard Measurable", filters={"active": 1, "source": "Manual"}, fields=["name", "owner_member"]):
        if is_ready(m.name) and not frappe.db.exists("Scorecard Entry", f"{m.name}-{start}"):
            owners.add(m.owner_member)
    _send_each(sorted(owners), "numbers_due")


def daily():
    d = getdate(today())
    # EOS session input due in 3 days or tomorrow
    for s in frappe.get_all("EOS Session", filters={"input_due": ["in", [add_days(d, 3), add_days(d, 1)]], "status": ["in", ["Booked", "Input"]]}, pluck="name"):
        missing = [m for m in leaders() if not frappe.db.get_value("EOS Session Input", {"session": s, "member": m}, "submitted")]
        _send_each(missing, "input_due")
    # EOS session tomorrow: push and email to every leader (once)
    for s in frappe.get_all("EOS Session", filters={"session_date": add_days(d, 1), "reminder_sent": 0, "held": 0},
                            fields=["name", "session_type", "start_time", "end_time"]):
        from gassit_traction.api.sessions import ampm, their_time, window
        st_, en_ = window(s)
        from gassit_traction.eos import messaging
        for m in leaders():
            messaging.send([m], "Email", "custom", sent_by=None,
                           body=f"Hi {{name}}, a reminder: the {session_label(s.session_type)} is tomorrow, {ampm(st_)} to {ampm(en_)} Lagos time"
                                f"{their_time(st_, en_, add_days(d, 1), m)}. "
                                "Have your preparation in, read the session reading, and come ready to decide. Open the app: {url}")
        frappe.db.set_value("EOS Session", s.name, "reminder_sent", 1)
    # To-dos due tomorrow
    owners = frappe.get_all("EOS Todo", filters={"status": "Open", "due_date": add_days(d, 1)}, pluck="owner_member")
    _send_each(sorted(set(owners)), "todo_due")
    # L10 day
    s = frappe.get_single("Traction Settings")
    if current_step() >= 3 and s.l10_day and d.strftime("%A") == s.l10_day:
        _send_each(leaders(), "l10_reminder")
    frappe.db.commit()
