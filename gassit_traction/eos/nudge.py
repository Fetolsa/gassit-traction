"""Nudges: anything on someone's "Your part" list is chased every 3 hours until it is done.

Rules
- Only between 06:00 and 22:00 in the person's own time zone, at most 4 a day, at least 3 hours apart.
- The first nudge goes 3 hours after the action first appears (the invite or message itself is the first contact).
- After 24 hours undone, the Admin (Tolu) is told once, so a phone call can do what messages can't.
- Channel: app notification, WhatsApp or email. Each nudge carries a tracked link (?n=<token>), so we learn which
  channel each person actually opens, and use that one. Until we know, we rotate through what they have.

Every row of Gassit Nudge is one nudge; a row with channel "Waiting" marks when an action was first seen."""
from datetime import datetime, timedelta

import frappe
from frappe.rate_limiter import rate_limit
from frappe.utils import get_datetime, now_datetime

from gassit_traction.eos import activity, messaging
from gassit_traction.eos.common import (current_step, is_approver, is_board, is_leader, leaders, session_label)

GAP = timedelta(hours=3)
PER_DAY = 4
DAY_START, DAY_END = 6, 22
ESCALATE = timedelta(hours=24)
ORDER = ("App", "WhatsApp", "Email")
# Until the new template is approved, WhatsApp nudges use an existing template where one fits
WA_FALLBACK = {"signin": "invite", "input": "input_due", "reading": "preread"}
NEW_TEMPLATE = "gassit_action_needed"


# ---------------- What each person has to do ----------------
def _has_password(user):
    return messaging._has_password(user)


def pending(member):
    """[(key, text)] in order of importance: the server-side twin of the app's "Your part" card."""
    return [(a[0], a[1]) for a in pending_full(member)]



def pending_full(member):
    """Like pending(), with an optional third item: live context (who has voted, etc.)."""
    m = frappe.db.get_value("Traction Member", member, ["name", "user", "status", "committed", "tour_seen", "member_role"], as_dict=True)
    if not m or m.status in ("Deactivated", "Held until roll-out"):
        return []
    out = []
    if m.status == "Invited":
        return [("signin", "create your password and sign in")]
    leader, board, ap = is_leader(member), is_board(member), is_approver(member)
    if leader and not m.committed:
        out.append(("tour", "take the welcome tour and say “I'm in”"))
    elif board and not m.tour_seen:
        out.append(("tour", "read the welcome tour"))
    if not leader:
        return out
    step, L = current_step(), leaders()
    for s in frappe.get_all("EOS Session", fields=["name", "session_type", "status", "session_date", "held", "facilitator", "input_due"]):
        from gassit_traction.api.sessions import steps_for
        steps = steps_for(s.name) or ()
        if step not in steps or s.held:
            continue
        name = session_label(s.session_type)
        doc = frappe.get_doc("EOS Session", s.name)
        opts = {str(o.option_date) for o in doc.options}
        by = vote_by(opts)
        if not s.session_date:
            if not opts:
                if ap:
                    out.append((f"propose:{s.name}", f"propose 2 dates for the {name}"))
            else:
                voted = lambda x: opts <= {str(v.option_date) for v in doc.votes if v.member == x}  # noqa: E731
                if not voted(member):
                    n = sum(1 for x in L if voted(x))
                    out.append((f"vote:{s.name}", f"vote on the {name} dates by {by}",
                                f"{n} of {len(L)} leaders have voted; the date is locked once {__import__('gassit_traction.api.sessions', fromlist=['quorum']).quorum()} have"))
                elif ap and sum(1 for x in L if voted(x)) >= __import__("gassit_traction.api.sessions", fromlist=["quorum"]).quorum():
                    out.append((f"confirm:{s.name}", f"lock the {name} date"))
        if s.name == "fd" and not s.facilitator:
            from gassit_traction.api.sessions import facilitator_state
            f = facilitator_state(doc, member)
            if f["can_vote"] and not f["done"] and not f["my_vote"]:
                out.append((f"facil:{s.name}", f"vote for the {name} facilitator by {by}",
                            f"{len(f.get('voted') or [])} of {len(f.get('people') or [])} have voted; results show when all have"))
            elif f["can_vote"] and f["tied"] and member not in (f["agree"] or {}).get("confirmed", []):
                out.append((f"agree:{s.name}", f"agree the {name} facilitator ({' or '.join(f['tied'])})"))
        if s.session_date and s.status == "Input":
            if not frappe.db.get_value("EOS Session Input", {"session": s.name, "member": member}, "submitted"):
                due = frappe.utils.formatdate(s.input_due, "EEE d MMM") if s.input_due else None
                out.append((f"input:{s.name}", f"hand in your {name} preparation" + (f" by {due}" if due else "")))
            elif ap and frappe.db.count("EOS Session Input", {"session": s.name, "submitted": 1, "member": ["in", L]}) == len(L):
                out.append((f"together:{s.name}", f"bring the {name} preparation together"))
        if s.session_date and s.status == "Pre-read":
            out.append((f"reading:{s.name}", f"read the {name} reading"))
        if s.session_type == "Quarterly" and s.session_date and frappe.utils.date_diff(s.session_date, frappe.utils.today()) <= 7:
            q = frappe.db.get_single_value("Traction Settings", "quarter")
            mine = frappe.get_all("Rock", filters={"quarter": q, "owner_member": member, "status": ["not in", ["Done", "Not done"]]}, pluck="title")
            if mine:
                out.append((f"qscore:{s.name}", (f"call your 90-day priority done or not done before the quarterly review" if len(mine) == 1 else f"call each of your {len(mine)} 90-day priorities done or not done before the quarterly review")))
        if s.session_date and doc.time_change:
            import json as _j
            tc = _j.loads(doc.time_change)
            if tc.get("state") == "open" and member not in tc.get("votes", {}):
                from gassit_traction.api.sessions import ampm
                out.append((f"time:{s.name}", f"approve or reject {tc['by']}'s new time for the {name}: {ampm(tc['start'])} to {ampm(tc['end'])} Lagos time"))
    out += _after_meetings(member)
    try:
        from gassit_traction.api.hub import _review, review_answers, review_open
        r = _review()
        if review_open(r) and member in r["who"] and member not in review_answers(r):
            out.append((f"review:{r['id']}", f"review the {r['title']}: suggest changes, or confirm no changes, by {r['due_text']}"))
    except Exception:  # noqa: BLE001
        pass
    if ap and step < 8:
        from gassit_traction.eos.gates import gates_ok
        if gates_ok(step):
            from gassit_traction.eos.common import STEPS
            out.append((f"signoff:{step}", f"sign off step {step}: {STEPS[step]['title']}"))
    return out


def notes_owner(target, recorder):
    """Who checks a recording's draft notes: the meeting's facilitator, else whoever started it, else whoever recorded."""
    from gassit_traction.eos.common import resolve_target
    kind, _, ref = resolve_target(target).partition(":")
    who = None
    if kind == "l10":
        who = frappe.db.get_value("L10 Meeting", ref, "facilitator") or frappe.db.get_single_value("Traction Settings", "l10_facilitator")
    elif kind == "session":
        who = frappe.db.get_value("EOS Session", ref, "facilitator")
    elif kind == "meet":
        who = frappe.db.get_value("Gassit Meeting", ref, "started_by")
    return who if who in leaders() else recorder


def _after_meetings(member):
    """What a meeting leaves behind: notes to check, and 7-day actions past their due date to mark done or not done."""
    import json as _j
    from frappe.utils import add_days, getdate
    out = []
    for r in frappe.get_all("Gassit Recording", filters={"kind": "Meeting", "status": "Done", "modified": ["<", now_datetime() - timedelta(hours=1)],
                                                         "creation": [">", add_days(now_datetime(), -14)]},
                            fields=["name", "title", "target", "member", "notes", "accepted"]):
        if notes_owner(r.target, r.member) != member:
            continue
        n, acc = _j.loads(r.notes or "{}"), set(_j.loads(r.accepted or "[]"))
        left = [i for k in ("todos", "issues", "headlines") for i in (n.get(k) or []) if i["id"] not in acc]
        if left:
            out.append((f"notes:{r.name}", f"check the notes from the {r.title} recording ({len(left)} drafted item{'s' if len(left) != 1 else ''} to add or dismiss)"))
    for t in frappe.get_all("EOS Todo", filters={"owner_member": member, "status": "Open", "due_date": ["<", getdate(now_datetime())]},
                            fields=["name", "title"], order_by="due_date asc", limit=3):
        out.append((f"todo:{t.name}", f"mark your 7-day action “{t.title[:80]}” done or not done"))
    return out


def _kind(key):
    return key.split(":")[0]


def vote_by(dates):
    """Votes are needed two days before the earliest option, so the date can be confirmed and preparation can start."""
    from frappe.utils import add_days, getdate, now_datetime
    if not dates:
        return "today"
    d = add_days(getdate(min(dates)), -2)
    return "today" if d <= getdate(now_datetime()) else frappe.utils.formatdate(d, "EEE d MMM") + ", 12 noon"


# What each task is for, in a line, so a nudge makes sense on its own
WHY = {
    "signin": "The Gassit Way is the app Gassit's leaders will use to agree our plan, our roles and our weekly numbers for 2027, together",
    "tour": "it explains in 3 minutes what The Gassit Way is and what it asks of you",
    "vote": "the Set-up Day is our first working session as a leadership team, where we agree who does what, our 90-day priorities and our weekly numbers",
    "facil": "Tolu doesn't vote, so the team chooses who runs the Set-up Day",
    "agree": "the facilitator vote was a tie, so the voters need to agree on one",
    "input": "your answers stay private until everyone has handed in, then they are brought together as the reading for the day",
    "reading": "it brings everyone's preparation together, so we start the session ready to decide",
    "propose": "the leaders then vote on them",
    "confirm": "enough leaders have voted; pick the exact time and everyone is told at once",
    "together": "everyone has handed in, so the reading can be prepared",
    "qscore": "the quarterly review starts by scoring the quarter; deciding yours beforehand leaves the day for planning and solving",
    "review": "the team agrees them in the next meeting; anything you suggest goes on the list for it",
    "time": "the time only changes if enough of the team approves, and it stays inside the agreed window",
    "notes": "nothing from the recording becomes an action or problem until someone checks it, and you facilitated",
    "todo": "it was due; an action still not done after 2 weeks moves to the problems list for the team to solve",
}


def explained(key, text, extra=None):
    why = "; ".join(x for x in (extra, WHY.get(_kind(key))) if x)
    return f"{text} ({why})" if why else text


# ---------------- Time ----------------
# Until a person's phone reports its time zone, guess from the WhatsApp country code
COUNTRY_TZ = {"+234": "Africa/Lagos", "+233": "Africa/Accra", "+44": "Europe/London", "+1": "America/Chicago",
              "+27": "Africa/Johannesburg", "+971": "Asia/Dubai", "+49": "Europe/Berlin", "+33": "Europe/Paris"}


def member_tz(member):
    tz, wa = frappe.db.get_value("Traction Member", member, ["time_zone", "whatsapp"])
    if tz:
        return tz
    num = "+" + "".join(c for c in (wa or "") if c.isdigit())
    for code in sorted(COUNTRY_TZ, key=len, reverse=True):
        if num.startswith(code):
            return COUNTRY_TZ[code]
    return "Africa/Lagos"


def _local_now(member):
    """Now, in the person's own time zone (guessed from their number until their phone reports it)."""
    from zoneinfo import ZoneInfo

    from frappe.utils import get_system_timezone
    tz = member_tz(member)
    try:
        z = ZoneInfo(tz)
    except Exception:  # noqa: BLE001
        z = ZoneInfo("Africa/Lagos")
    return now_datetime().replace(tzinfo=ZoneInfo(get_system_timezone() or "Africa/Lagos")).astimezone(z)


def _daytime(member):
    h = _local_now(member).hour
    return DAY_START <= h < DAY_END


# ---------------- Channels ----------------
def _available(member, key):
    mem = frappe.db.get_value("Traction Member", member, ["whatsapp", "email"], as_dict=True)
    s = frappe.get_single("Traction Settings")
    out = []
    if _kind(key) != "signin" and frappe.db.exists("Push Subscription", {"member": member}) and s.vapid_public_key:
        out.append("App")
    if s.whatsapp_enabled and messaging._wa_number(mem.whatsapp) and (s.nudge_template_ready or _kind(key) in WA_FALLBACK):
        out.append("WhatsApp")
    if mem.email:
        out.append("Email")
    return out


def stats(member=None):
    """Per channel: sent, opened (via that channel's link), acted, and hours from nudge to done."""
    f = {"channel": ["!=", "Waiting"]}
    if member:
        f["member"] = member
    rows = frappe.get_all("Gassit Nudge", filters=f, fields=["member", "channel", "sent_on", "opened_on", "opened_via", "acted_on"])
    out = {c: {"sent": 0, "opened": 0, "acted": 0, "hours": []} for c in ORDER}
    for r in rows:
        c = out.setdefault(r.channel, {"sent": 0, "opened": 0, "acted": 0, "hours": []})
        c["sent"] += 1
        if r.opened_on and r.opened_via == r.channel:
            c["opened"] += 1
        if r.acted_on:
            c["acted"] += 1
            c["hours"].append(round((get_datetime(r.acted_on) - get_datetime(r.sent_on)).total_seconds() / 3600, 1))
    return out


def choose(member, key):
    avail = _available(member, key)
    if not avail:
        return None
    st = stats(member)
    opened = {c: st[c]["opened"] for c in avail if st.get(c)}
    last = frappe.get_all("Gassit Nudge", filters={"member": member, "channel": ["!=", "Waiting"]},
                          fields=["channel", "opened_on"], order_by="sent_on desc", limit=2)
    nxt = lambda c: avail[(avail.index(c) + 1) % len(avail)] if c in avail else avail[0]  # noqa: E731
    if any(opened.values()):
        best = max(avail, key=lambda c: (opened.get(c, 0), -st[c]["sent"]))
        # If the favourite has been ignored twice running, try another
        if len(last) == 2 and all(x.channel == best and not x.opened_on for x in last):
            return nxt(best)
        return best
    return nxt(last[0].channel) if last else avail[0]


# ---------------- Sending ----------------
def _link(token, key, member):
    if _kind(key) == "signin":
        user = frappe.db.get_value("Traction Member", member, "user")
        if user and not _has_password(user):
            from gassit_traction.api.account import set_password_link
            return set_password_link(user) + f"&n={token}"
    return messaging.app_path(f"/?n={token}")


def _x(a):
    return a[2] if len(a) > 2 else None


def _send(member, channel, acts, token, where=""):
    key, text = acts[0][0], acts[0][1]
    extra = _x(acts[0])
    more = f" (and {len(acts) - 1} more thing{'s' if len(acts) > 2 else ''})" if len(acts) > 1 else ""
    first = (frappe.db.get_value("Traction Member", member, "member_name") or member).split(" ")[0]
    line = text[0].upper() + text[1:]
    if channel == "App":
        from gassit_traction.eos.push import send_push
        r = send_push(member, "The Gassit Way", f"{explained(key, line, extra)}{more}.", url=f"/traction/?n={token}{where}")
        if not r.get("sent"):
            raise Exception("; ".join(r.get("failed") or ["no device"]))
        return
    s = frappe.get_single("Traction Settings")
    link = _link(token, key, member) + (where if _kind(key) != "signin" else "")
    if channel == "Email":
        mem = frappe.get_doc("Traction Member", member)
        lines = [f"Hi {first},", "",
                 "The Gassit Way is how Gassit's leadership team will run the company from 2027: one shared plan, "
                 "clear roles, a few weekly numbers and a weekly meeting, all agreed together in the app.", "",
                 "Something is waiting for you there:", ""]
        lines += [f"- {explained(a[0], a[1][0].upper() + a[1][1:], _x(a))}" for a in acts]
        lines += ["", ("Create your password and sign in here:" if _kind(key) == "signin" else "Open the app here:"), link, "",
                  "It takes a few minutes. Thank you.", "", "The Gassit Way"]
        messaging.send_email(s, mem.email, f"Waiting for you: {line}", "\n".join(lines))
        return
    # WhatsApp
    num = messaging._wa_number(frappe.db.get_value("Traction Member", member, "whatsapp"))
    import requests
    token_wa = s.get_password("whatsapp_token")
    if s.nudge_template_ready:
        suffix = link.split("/traction/", 1)[-1]
        tpl = {"name": NEW_TEMPLATE, "language": {"code": s.whatsapp_template_language or "en"},
               "components": [{"type": "body", "parameters": [{"type": "text", "text": first}, {"type": "text", "text": f"{explained(key, text, extra)}{more}"}]},
                              {"type": "button", "sub_type": "url", "index": "0", "parameters": [{"type": "text", "text": suffix}]}]}
    else:
        tpl = {"name": messaging.TEMPLATES[WA_FALLBACK[_kind(key)]][0], "language": {"code": s.whatsapp_template_language or "en"},
               "components": [{"type": "body", "parameters": [{"type": "text", "text": first}]}]}
        if _kind(key) == "signin":  # the fixed-link template can't carry the password link, so the email goes too
            _send(member, "Email", acts, token)
    r = requests.post(f"{messaging.GRAPH}/{s.whatsapp_phone_number_id}/messages",
                      json={"messaging_product": "whatsapp", "to": num, "type": "template", "template": tpl},
                      headers={"Authorization": f"Bearer {token_wa}"}, timeout=20)
    if r.status_code >= 300:
        raise Exception(r.text[:300])


def run():
    """Hourly."""
    if not frappe.db.get_single_value("Traction Settings", "nudges_enabled"):
        return
    now = now_datetime()
    for member in frappe.get_all("Traction Member", filters={"status": ["not in", ["Deactivated", "Held until roll-out"]]}, pluck="name"):
        try:
            _one(member, now)
            frappe.db.commit()
        except Exception:  # noqa: BLE001
            frappe.db.rollback()
            frappe.log_error(title=f"Gassit Way: nudge for {member} failed")


def _one(member, now):
    acts = pending_full(member)
    keys = {a[0] for a in acts}
    open_rows = frappe.get_all("Gassit Nudge", filters={"member": member, "acted_on": ["is", "not set"]},
                               fields=["name", "action_key", "channel", "sent_on", "escalated"], order_by="sent_on asc")
    # Done since last time
    for r in open_rows:
        if r.action_key not in keys:
            frappe.db.set_value("Gassit Nudge", r.name, "acted_on", now, update_modified=False)
    if not acts:
        return
    seen = {}
    for r in open_rows:
        if r.action_key in keys:
            seen.setdefault(r.action_key, r)
    for k, t, *_ in acts:
        if k not in seen:
            seen[k] = frappe.get_doc({"doctype": "Gassit Nudge", "member": member, "action_key": k, "action_text": t,
                                      "channel": "Waiting", "sent_on": now}).insert(ignore_permissions=True)
    # Tell the Admin once if something has waited 24 hours
    for k, t, *_ in acts:
        first = seen[k]
        if now - get_datetime(first.sent_on) >= ESCALATE and not first.escalated:
            frappe.db.set_value("Gassit Nudge", first.name, "escalated", 1, update_modified=False)
            name = frappe.db.get_value("Traction Member", member, "member_name") or member
            for a in activity.recipients(member, admins_only=True):
                activity.tell(f"{name} still hasn't done this after 24 hours: {t}. A quick call may help.", actor=member, only=a)
    # Send now?
    if not _daytime(member):
        return
    oldest = min(get_datetime(seen[k].sent_on) for k in keys)
    if now - oldest < GAP:
        return
    sent = frappe.get_all("Gassit Nudge", filters={"member": member, "channel": ["!=", "Waiting"]},
                          fields=["sent_on"], order_by="sent_on desc", limit=PER_DAY + 1)
    if sent and now - get_datetime(sent[0].sent_on) < GAP:
        return
    today = _local_now(member).date()
    from zoneinfo import ZoneInfo

    from frappe.utils import get_system_timezone
    site_off = now.replace(tzinfo=ZoneInfo(get_system_timezone() or "Africa/Lagos")).utcoffset()
    lag = _local_now(member).utcoffset() - site_off  # person's clock relative to the site's
    if sum(1 for x in sent if (get_datetime(x.sent_on) + lag).date() == today) >= PER_DAY:
        return
    key, text = acts[0][0], acts[0][1]
    ch = choose(member, key)
    if not ch:
        return
    token = frappe.generate_hash(length=16)
    row = frappe.get_doc({"doctype": "Gassit Nudge", "member": member, "action_key": key, "action_text": text,
                          "channel": ch, "sent_on": now, "token": token}).insert(ignore_permissions=True)
    try:
        if frappe.flags.gw_nudge_log is not None:  # smoke tests collect instead of sending
            frappe.flags.gw_nudge_log.append((member, ch, key))
        else:
            _send(member, ch, acts, token)
    except Exception as e:  # noqa: BLE001
        row.db_set("error", str(e)[:500])
        # Try the next channel straight away, once
        alt = [c for c in _available(member, key) if c != ch]
        if alt:
            row2 = frappe.get_doc({"doctype": "Gassit Nudge", "member": member, "action_key": key, "action_text": text,
                                   "channel": alt[0], "sent_on": now, "token": frappe.generate_hash(length=16)}).insert(ignore_permissions=True)
            try:
                _send(member, alt[0], acts, row2.token)
            except Exception as e2:  # noqa: BLE001
                row2.db_set("error", str(e2)[:500])


def send_now(member, key, text, note=None, respect_quiet=True, where="", channels=("WhatsApp", "App")):
    """Send one message now (WhatsApp and app notification), outside the 3-hourly rhythm: a change, a locked date,
    or a meeting starting. With respect_quiet, nothing goes at night for that person."""
    now = now_datetime()
    if frappe.flags.gw_nudge_log is not None:  # tests collect instead of sending
        frappe.flags.gw_nudge_log.append((member, "now", key, text, note))
        return
    if respect_quiet and not _daytime(member):
        return
    acts = [(key, text, note)]
    avail = _available(member, key)
    for ch in [c for c in channels if c in avail] or avail[:1]:
        token = frappe.generate_hash(length=16)
        row = frappe.get_doc({"doctype": "Gassit Nudge", "member": member, "action_key": key, "action_text": text[:140],
                              "channel": ch, "sent_on": now, "token": token}).insert(ignore_permissions=True)
        try:
            _send(member, ch, acts, token, where=where)
        except Exception as e:  # noqa: BLE001
            row.db_set("error", str(e)[:500])


def kick(member, key, text, note):
    send_now(member, key, text, note)


# ---------------- Tracking ----------------
@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=60, seconds=600)
def opened(token):
    """The app calls this when it is opened from a nudge link (?n=<token>)."""
    return mark_opened(token)


def mark_opened(token):
    if not token or len(token) > 40:
        return False
    r = frappe.db.get_value("Gassit Nudge", {"token": token}, ["name", "channel", "opened_on"], as_dict=True)
    if r and not r.opened_on:
        frappe.db.set_value("Gassit Nudge", r.name, {"opened_on": now_datetime(), "opened_via": r.channel}, update_modified=False)
    return True


# ---------------- Report ----------------
def _median(xs):
    xs = sorted(xs)
    return None if not xs else xs[len(xs) // 2] if len(xs) % 2 else round((xs[len(xs) // 2 - 1] + xs[len(xs) // 2]) / 2, 1)


@frappe.whitelist()
def report():
    from gassit_traction.eos.common import current_member, is_admin
    if not is_admin(current_member()):
        frappe.throw("For the Admin only.", frappe.PermissionError)
    return _report()


def _report():
    st = stats()
    channels = [{"channel": c, "sent": v["sent"], "opened": v["opened"], "acted": v["acted"], "median_hours": _median(v["hours"])}
                for c, v in st.items() if c in ORDER]
    people = []
    for m in frappe.get_all("Traction Member", filters={"status": ["!=", "Deactivated"]}, pluck="name"):
        s = stats(m)
        tot = sum(v["sent"] for v in s.values())
        if not tot:
            continue
        best = max(ORDER, key=lambda c: (s[c]["opened"], s[c]["acted"]))
        people.append({"member": m, "sent": tot, "best": best if s[best]["opened"] else None,
                       "waiting": [t for _, t in pending(m)]})
    return {"channels": channels, "people": people}


def weekly():
    """Monday morning: which medium works, sent to the Admin by email and app."""
    r = _report()
    if not any(c["sent"] for c in r["channels"]):
        return
    lines = ["Nudges in The Gassit Way: which medium works", ""]
    for c in r["channels"]:
        if c["sent"]:
            pct = round(100 * c["opened"] / c["sent"])
            lines.append(f"- {c['channel']}: {c['sent']} sent, {c['opened']} opened ({pct}%), {c['acted']} led to action"
                         + (f", typically done in {c['median_hours']} h" if c["median_hours"] is not None else ""))
    lines += ["", "By person:"]
    for p in r["people"]:
        lines.append(f"- {p['member']}: {p['sent']} nudges; responds best to {p['best'] or 'not known yet'}"
                     + (f"; still to do: {', '.join(p['waiting'])}" if p["waiting"] else ""))
    s = frappe.get_single("Traction Settings")
    for a in frappe.get_all("Traction Member", filters={"member_role": "Admin", "status": ["!=", "Deactivated"]}, fields=["name", "email"]):
        if a.email:
            try:
                messaging.send_email(s, a.email, "The Gassit Way: which nudges work", "\n".join(lines))
            except Exception:  # noqa: BLE001
                frappe.log_error(title="Gassit Way: nudge report failed")
