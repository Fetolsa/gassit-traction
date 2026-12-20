"""A private calendar link for each person: their sessions, the weekly meeting and their own deadlines.

Phones subscribe to it once and keep it up to date by themselves. The link carries a secret token for that person
only; it can be reset at any time. Times are written in UTC, so every phone shows them in its own time zone."""
from datetime import datetime, timedelta

import frappe
from frappe.rate_limiter import rate_limit
from frappe.utils import add_days, getdate, now_datetime

from gassit_traction.eos.common import current_member, is_leader, session_label
from gassit_traction.eos.messaging import app_url

DAYS = {"Monday": "MO", "Tuesday": "TU", "Wednesday": "WE", "Thursday": "TH", "Friday": "FR"}


def _token(member, reset=False):
    t = frappe.db.get_value("Traction Member", member, "calendar_token")
    if reset or not t:
        t = frappe.generate_hash(length=32)
        frappe.db.set_value("Traction Member", member, "calendar_token", t, update_modified=False)
    return t


def _links(member, reset=False):
    host = app_url().split("://", 1)[-1].rstrip("/")
    path = f"{host}/api/method/gassit_traction.api.cal.feed?t={_token(member, reset)}"
    from urllib.parse import quote
    return {"https": f"https://{path}", "webcal": f"webcal://{path}",
            "google": "https://calendar.google.com/calendar/r?cid=" + quote(f"webcal://{path}", safe="")}


@frappe.whitelist()
def my_calendar():
    return _links(current_member())


@frappe.whitelist(methods=["POST"])
def reset_calendar():
    """A new secret link; the old one stops working."""
    return _links(current_member(), reset=True)


def _esc(t):
    return str(t or "").replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def _utc(day, hhmm):  # Lagos is UTC+1 all year
    h, m = map(int, (hhmm or "09:00").split(":")[:2])
    return (datetime.combine(getdate(day), datetime.min.time()) + timedelta(hours=h - 1, minutes=m)).strftime("%Y%m%dT%H%M%SZ")


def _fold(line):
    out, b = [], line.encode()
    while len(b) > 74:
        cut = 74
        while (b[cut] & 0xC0) == 0x80:  # don't split a multi-byte character
            cut -= 1
        out.append(b[:cut].decode()); b = b" " + b[cut:]
    out.append(b.decode())
    return "\r\n".join(out)


def build(member):
    url = app_url()
    stamp = now_datetime().strftime("%Y%m%dT%H%M%SZ")
    ev = []

    def event(uid, start, end, summary, desc, allday=False, rrule=None, alarm=None):
        e = ["BEGIN:VEVENT", f"UID:{uid}", f"DTSTAMP:{stamp}"]
        e += [f"DTSTART;VALUE=DATE:{start}", f"DTEND;VALUE=DATE:{end}"] if allday else [f"DTSTART:{start}", f"DTEND:{end}"]
        if rrule:
            e.append(f"RRULE:{rrule}")
        e += [f"SUMMARY:{_esc(summary)}", f"DESCRIPTION:{_esc(desc)}", f"URL:{url}"]
        if alarm:
            e += ["BEGIN:VALARM", f"TRIGGER:{alarm}", "ACTION:DISPLAY", f"DESCRIPTION:{_esc(summary)}", "END:VALARM"]
        ev.append(e + ["END:VEVENT"])

    if is_leader(member):
        from gassit_traction.api.sessions import window
        for s in frappe.get_all("EOS Session", filters={"session_date": ["is", "set"]},
                                fields=["name", "session_type", "session_date", "start_time", "end_time", "held"]):
            a, b = window(s)
            event(f"gassit-way-{s.name}-{s.session_date}@ourway.gassit.io", _utc(s.session_date, a), _utc(s.session_date, b),
                  f"The Gassit Way: {session_label(s.session_type)}",
                  f"Prepare in the app before the day. Join the call from the session card if you are not in the room.\n{url}",
                  alarm="-P1D")
        st = frappe.get_single("Traction Settings")
        if st.l10_day in DAYS and st.l10_time:
            first = getdate(now_datetime())
            while first.strftime("%A") != st.l10_day:
                first = add_days(first, 1)
            end = (datetime.strptime(st.l10_time[:5], "%H:%M") + timedelta(minutes=90)).strftime("%H:%M")
            event("gassit-way-weekly-meeting@ourway.gassit.io", _utc(first, st.l10_time[:5]), _utc(first, end),
                  "The Gassit Way: weekly meeting",
                  f"90 minutes. Weekly numbers, priorities, problems to solve. Join from the app.\n{url}",
                  rrule=f"FREQ=WEEKLY;BYDAY={DAYS[st.l10_day]}", alarm="-PT15M")

    for t in frappe.get_all("EOS Todo", filters={"owner_member": member, "status": "Open", "due_date": ["is", "set"]},
                            fields=["name", "title", "due_date"]):
        d = getdate(t.due_date)
        event(f"gassit-way-todo-{t.name}@ourway.gassit.io", d.strftime("%Y%m%d"), add_days(d, 1).strftime("%Y%m%d"),
              f"Due: {t.title}", f"7-day action in The Gassit Way. Tick it off in the app when done.\n{url}", allday=True, alarm="PT9H")
    for r in frappe.get_all("Rock", filters={"owner_member": member, "status": ["not in", ["Done", "Not done"]]}, fields=["name", "title", "due_date"]):
        for m in frappe.get_all("Rock Milestone", filters={"parent": r.name, "done": 0, "due_date": ["is", "set"]}, fields=["name", "description", "due_date"]):
            d = getdate(m.due_date)
            event(f"gassit-way-ms-{m.name}@ourway.gassit.io", d.strftime("%Y%m%d"), add_days(d, 1).strftime("%Y%m%d"),
                  f"Milestone: {m.description}", f"For the 90-day priority “{r.title}”.\n{url}", allday=True)
        if r.due_date:
            d = getdate(r.due_date)
            event(f"gassit-way-rock-{r.name}@ourway.gassit.io", d.strftime("%Y%m%d"), add_days(d, 1).strftime("%Y%m%d"),
                  f"90-day priority due: {r.title}", f"Done or not done by today.\n{url}", allday=True)

    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Gassit//The Gassit Way//EN", "CALSCALE:GREGORIAN", "METHOD:PUBLISH",
             "X-WR-CALNAME:The Gassit Way", "X-WR-CALDESC:Sessions\\, weekly meetings and deadlines from The Gassit Way",
             "REFRESH-INTERVAL;VALUE=DURATION:PT1H", "X-PUBLISHED-TTL:PT1H"]
    for e in ev:
        lines += e
    lines.append("END:VCALENDAR")
    return "\r\n".join(_fold(x) for x in lines) + "\r\n"


@frappe.whitelist(allow_guest=True)
@rate_limit(limit=120, seconds=3600)
def feed(t=None):
    member = frappe.db.get_value("Traction Member", {"calendar_token": t, "status": ["!=", "Deactivated"]}) if t and len(t) >= 20 else None
    if not member:
        frappe.throw("Unknown calendar link.", frappe.PermissionError)
    frappe.local.response.update({"type": "download", "filename": "the-gassit-way.ics", "filecontent": build(member),
                                  "content_type": "text/calendar; charset=utf-8", "display_content_as": "inline"})
