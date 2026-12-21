"""EOS sessions: agree the date, private input, bring it together, the session, everyone in."""
import frappe
from frappe.utils import add_days, getdate, now_datetime

from gassit_traction.eos import activity, messaging
from gassit_traction.eos.claude import QUESTIONS, synthesise
from gassit_traction.eos.common import (current_member, session_label, current_step, integrator, is_admin, is_board, is_leader, leaders,
                                        require_approver, require_leader)

# The Focus Day is agreed in step 0 and covers steps 1 to 4 (chart, Rocks, meeting pulse, Scorecard)
STEPS_FOR = {"fd": (0, 1, 2, 3, 4), "v5": (5,), "v6": (6,)}
SESSION_HOURS = {"fd": ("09:00", "17:00"), "v5": ("09:00", "17:00"), "v6": ("09:00", "17:00")}


def window(s):
    """The agreed time window (Lagos time) for a session, falling back to the standard day."""
    d = SESSION_HOURS.get(s.name, ("09:00", "17:00"))
    return (s.get("start_time") or d[0], s.get("end_time") or d[1])


def _tz(name):
    from zoneinfo import ZoneInfo
    try:
        return ZoneInfo(name) if name else None
    except Exception:  # noqa: BLE001
        return None


def to_zone(t, date, tz):
    """Lagos time (UTC+1) on that date, in another time zone (daylight saving included)."""
    from datetime import datetime, timedelta, timezone
    lagos = datetime.combine(getdate(date) if date else getdate(), datetime.min.time()).replace(
        hour=int(t[:2]), minute=int(t[3:5]), tzinfo=timezone(timedelta(hours=1)))
    return lagos.astimezone(_tz(tz)).strftime("%H:%M")


def their_time(start, end, date, member):
    """' (9:00 am to 1:00 pm your time in New York)' for someone outside Lagos time, '' otherwise."""
    from datetime import datetime, timedelta, timezone
    from gassit_traction.eos.nudge import member_tz
    tz = member_tz(member) if member else None
    z = _tz(tz)
    if not z:
        return ""
    noon = datetime.combine(getdate(date) if date else getdate(), datetime.min.time()).replace(hour=12, tzinfo=timezone.utc)
    if noon.astimezone(z).utcoffset() == timedelta(hours=1):
        return ""
    city = tz.split("/")[-1].replace("_", " ")
    span = ampm(to_zone(start, date, tz)) + (f" to {ampm(to_zone(end, date, tz))}" if end else "")
    return f" ({span} your time in {city})"


def ampm(t):
    h, m = int(t[:2]), t[3:5]
    return "12 noon" if (h, m) == (12, "00") else f"{h % 12 or 12}:{m} {'am' if h < 12 else 'pm'}"


def _hhmm(t):
    import re
    t = (t or "").strip()[:5]
    if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", t):
        frappe.throw("Give times as HH:MM, for example 09:00.")
    return t


def steps_for(key):
    """Steps at which a session is live. Quarterly reviews (q2027-Q2 …) run from step 3 on, every quarter."""
    if key and key.startswith("q"):
        return tuple(range(3, 20))
    return STEPS_FOR.get(key)


def _plan_steps(key):
    """Steps at which a session's dates can be offered, voted and locked."""
    return steps_for(key) if key.startswith("q") else (STEPS_FOR[key][0],)


def _require_session_step(key, steps=None):
    allowed = steps or steps_for(key)
    if allowed is not None and current_step() not in allowed:
        frappe.throw("This session is not the current EOS step.")


@frappe.whitelist(methods=["POST"])
def vote(session, option_date, answer):
    me = require_leader()
    _require_session_step(session, _plan_steps(session))
    if answer not in ("Works", "Could", "Can't"):
        frappe.throw("Choose Works, Could or Can't.")
    s = frappe.get_doc("EOS Session", session)
    if s.status != "Polling":
        frappe.throw("The date is already agreed.")
    if str(getdate(option_date)) not in [str(o.option_date) for o in s.options]:
        frappe.throw("That date is not one of the options.")
    opts = {str(o.option_date) for o in s.options}
    mine = lambda: {str(v.option_date) for v in s.votes if v.member == me and str(v.option_date) in opts}  # noqa: E731
    was_complete = mine() == opts
    for v in s.votes:
        if v.member == me and str(v.option_date) == str(getdate(option_date)):
            v.answer = answer
            break
    else:
        s.append("votes", {"member": me, "option_date": option_date, "answer": answer})
    s.save(ignore_permissions=True)
    if not was_complete and mine() == opts:
        L = leaders()
        n = sum(1 for m in L if opts <= {str(v.option_date) for v in s.votes if v.member == m})
        activity.tell(f"{me} voted on the {session_label(s.session_type)} dates ({n} of {len(L)}).", actor=me,
                      approver_extra=(" Everyone has voted: you can lock the date." if n == len(L) else
                                      " That's enough to lock the date: pick the exact time in the app." if n == quorum() else None))
    return True


@frappe.whitelist(methods=["POST"])
def set_options(session, dates, reason=None):
    """The Visionary or Integrator proposes two dates, each with a time window (Lagos time), for the leaders to vote on.
    If dates were already out, everyone else is told at once that they changed (and why, if a reason is given)."""
    me = require_approver()
    _require_session_step(session, _plan_steps(session))
    s = frappe.get_doc("EOS Session", session)
    if s.session_date:
        frappe.throw("The date is already agreed.")
    rows = []
    for x in frappe.parse_json(dates) or []:
        if not x:
            continue
        if isinstance(x, str):
            x = {"date": x}
        if not x.get("date"):
            continue
        st, en = _hhmm(x.get("start") or "09:00"), _hhmm(x.get("end") or "17:00")
        if en <= st:
            frappe.throw("Each time window must end after it starts.")
        rows.append({"option_date": str(getdate(x["date"])), "start_time": st, "end_time": en})
    if len(rows) != 2:
        frappe.throw("Propose 2 dates, each with a time window.")
    if rows[0]["option_date"] == rows[1]["option_date"]:
        frappe.throw("Choose two different dates.")
    rows.sort(key=lambda r: r["option_date"])
    ds = [r["option_date"] for r in rows]
    had = [str(o.option_date) for o in s.options]
    voted_before = {v.member for v in s.votes}
    s.set("options", rows)
    s.set("votes", [v for v in s.votes if str(v.option_date) in ds])
    s.save(ignore_permissions=True)
    if had and sorted(had) != ds:
        _tell_dates_changed(s, rows, me, (reason or "").strip()[:200], voted_before)
    return True


def _tell_locked(s, me):
    """Everyone (who has signed in) hears at once: the locked date and time, in their own time too."""
    from gassit_traction.eos import nudge
    name = session_label(s.session_type)
    when = f"{frappe.utils.formatdate(s.session_date, 'EEE d MMM')}, {ampm(s.start_time)} to {ampm(s.end_time)} Lagos time"
    due = frappe.utils.formatdate(s.input_due, "EEE d MMM") if s.input_due else None
    for m in leaders():
        if m == me or frappe.db.get_value("Traction Member", m, "status") == "Invited":
            continue
        nudge.send_now(m, f"booked:{s.name}", f"put the {name} in your diary: {when}{their_time(s.start_time, s.end_time, s.session_date, m)}",
                       f"{me} has locked the date; your calendar invite is in your email" + (f"; your preparation is due by {due}" if due else ""),
                       respect_quiet=False, where="#team" if s.name == "fd" else "#quarter" if s.name.startswith("q") else "#vto")


def _tell_dates_changed(s, rows, me, reason, voted_before):
    from gassit_traction.eos import nudge
    name = session_label(s.session_type)
    opts = " or ".join(frappe.utils.formatdate(r["option_date"], "EEE d MMM") for r in rows)
    same = len({(r["start_time"], r["end_time"]) for r in rows}) == 1
    when = f"{opts}, {ampm(rows[0]['start_time'])} to {ampm(rows[0]['end_time'])} Lagos time" if same else \
        " or ".join(f"{frappe.utils.formatdate(r['option_date'], 'EEE d MMM')} {ampm(r['start_time'])} to {ampm(r['end_time'])}" for r in rows) + " Lagos time"
    by = nudge.vote_by({r["option_date"] for r in rows})
    for m in leaders():
        if m == me or frappe.db.get_value("Traction Member", m, "status") == "Invited":
            continue  # not signed in yet: their sign-in reminders carry on instead
        note = f"{me} changed the dates" + (f": {reason}" if reason else "") + ("; your earlier vote no longer counts" if m in voted_before else "")
        nudge.kick(m, f"vote:{s.name}", f"vote on the new {name} dates ({when}) by {by}", note)


def quorum():
    q = frappe.db.get_single_value("Traction Settings", "date_quorum") or 3
    return max(1, min(int(q), len(leaders())))


@frappe.whitelist(methods=["POST"])
def confirm_date(session, session_date, start=None, end=None):
    """Lock the date once enough leaders have voted (the quorum), at a time inside the window that was offered."""
    me = require_approver()
    _require_session_step(session, _plan_steps(session))
    s = frappe.get_doc("EOS Session", session)
    L = leaders()
    opts = {str(o.option_date) for o in s.options}
    full = [m for m in L if opts <= {str(v.option_date) for v in s.votes if v.member == m}]
    if len(full) < quorum():
        frappe.throw(f"At least {quorum()} leaders must vote before the date can be locked ({len(full)} so far).")
    d = getdate(session_date)
    opt = next((o for o in s.options if str(o.option_date) == str(d)), None)
    if not opt:
        frappe.throw("That date is not one of the options.")
    o_start, o_end = opt.start_time or "09:00", opt.end_time or "17:00"
    start, end = _hhmm(start or o_start), _hhmm(end or o_end)
    if start < o_start or end > o_end:
        frappe.throw(f"Choose a time inside the window you offered ({ampm(o_start)} to {ampm(o_end)} Lagos time).")
    if end <= start:
        frappe.throw("The meeting must end after it starts.")
    s.session_date, s.status = d, "Input"
    s.start_time, s.end_time = start, end
    s.window_start, s.window_end, s.time_change = o_start, o_end, None  # later time changes stay inside this window
    if s.session_type == "Quarterly":
        # Preparation for a quarterly review is calling your own priorities done or not done, and sending in problems
        s.status, s.input_due, s.preread_date = "Booked", add_days(d, -1), None
    else:
        # Private preparation is due before the day, then Claude brings it together as the pre-read
        days = (1, 1) if session == "fd" else (5, 3)  # Set-up Day: preparation due the day before, reading that evening
        s.input_due, s.preread_date = add_days(d, -days[0]), add_days(d, -days[1])
    s.save(ignore_permissions=True)
    _tell_locked(s, me)
    send_calendar_invites(session)
    for a in activity.recipients(me, admins_only=True):
        activity.tell(f"{me} booked the {session_label(s.session_type)} for {frappe.utils.formatdate(d, 'EEE d MMM')}, "
                      f"{ampm(s.start_time)} to {ampm(s.end_time)} Lagos{their_time(s.start_time, s.end_time, d, a)}. Invites sent.",
                      actor=me, only=a)
    return True


# ---------------- Calendar invites ----------------
def _ics(s, start, end, uid, attendees):
    from datetime import datetime, timedelta
    def utc(t):  # Lagos is UTC+1 all year
        h, m = map(int, t.split(":"))
        return (datetime.combine(getdate(s.session_date), datetime.min.time()) + timedelta(hours=h - 1, minutes=m)).strftime("%Y%m%dT%H%M%SZ")
    url = messaging.app_url()
    desc = (f"The Gassit Way: {session_label(s.session_type)}.\\n\\nPrepare in the app before the day: {url}\\n"
            "Start and end on time. Phones away, full attention.")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Gassit//The Gassit Way//EN", "METHOD:REQUEST", "BEGIN:VEVENT",
             f"UID:{uid}", f"DTSTAMP:{now_datetime().strftime('%Y%m%dT%H%M%SZ')}", f"DTSTART:{utc(start)}", f"DTEND:{utc(end)}",
             f"SUMMARY:The Gassit Way: {session_label(s.session_type)}", f"DESCRIPTION:{desc}", f"URL:{url}",
             "ORGANIZER;CN=The Gassit Way:mailto:" + messaging.sender_address()]
    lines += [f"ATTENDEE;CN={n};ROLE=REQ-PARTICIPANT;RSVP=TRUE:mailto:{e}" for n, e in attendees]
    lines += ["BEGIN:VALARM", "TRIGGER:-P1D", "ACTION:DISPLAY", "DESCRIPTION:Tomorrow: The Gassit Way session", "END:VALARM",
              "END:VEVENT", "END:VCALENDAR"]
    return "\r\n".join(lines) + "\r\n"


def send_calendar_invites(session):
    """Email every leader a calendar invite (.ics) for the agreed date, in Lagos time and their own."""
    s = frappe.get_doc("EOS Session", session)
    if not s.session_date:
        return 0
    start, end = window(s)
    people = [(m, frappe.db.get_value("Traction Member", m, "email")) for m in leaders()]
    people = [(m, e) for m, e in people if e]
    ics = _ics(s, start, end, f"gassit-way-{session}-{s.session_date}@ourway.gassit.io", people)
    when = frappe.utils.formatdate(s.session_date, "EEEE d MMMM yyyy")
    st = frappe.get_single("Traction Settings")
    sent = 0
    for m, e in people:
        text = "\n".join([
            f"Hi {m},", "",
            f"The {session_label(s.session_type)} is agreed: {when}, {ampm(start)} to {ampm(end)} Lagos time{their_time(start, end, s.session_date, m)}.", "",
            "The invite is attached: open it to add it to your calendar.", "",
            "Before the day:",
            f"- Give your private preparation in the app by {frappe.utils.formatdate(s.input_due, 'EEEE d MMMM')}. Nobody sees anyone's answers until everyone has submitted.",
            "- Read the documents on the session card.",
            "- Vote for the facilitator, if you have not yet." if session == "fd" else "- Read the summary of everyone's answers when it is ready.",
            "", f"Open the app: {messaging.app_url()}", "", "The Gassit Way",
        ])
        try:
            messaging.send_email(st, e, f"{session_label(s.session_type)}: {when}", text,
                                 attachments=[{"filename": "gassit-way.ics", "content": ics, "content_type": "text/calendar; method=REQUEST"}])
            sent += 1
        except Exception:  # noqa: BLE001
            frappe.log_error(title=f"Gassit Way: calendar invite to {m} failed")
    s.db_set("invites_sent", 1)
    return sent


@frappe.whitelist(methods=["POST"])
def resend_calendar_invites(session):
    require_approver()
    return send_calendar_invites(session)


# ---------------- Facilitator vote ----------------
def facilitator_people():
    """Candidates and voters: leaders who are registered (signed in and said "I'm in"), except the Visionary/Admin.
    Anyone not registered can't lead a meeting, and the vote doesn't wait for them."""
    out = []
    for m in leaders():
        if is_admin(m):
            continue
        st = frappe.db.get_value("Traction Member", m, ["status", "committed"], as_dict=True)
        if st and st.status not in ("Invited", "Deactivated") and st.committed:
            out.append(m)
    return out


def _fac(s):
    votes = frappe.parse_json(s.facilitator_votes) if s.facilitator_votes else {}
    agree = frappe.parse_json(s.facilitator_agree) if s.facilitator_agree else {}
    return votes, agree


def facilitator_state(s, me):
    P = facilitator_people()
    votes, agree = _fac(s)
    votes = {k: v for k, v in votes.items() if k in P and v in P}
    done = bool(P) and all(m in votes for m in P)
    tally, tied = {}, []
    if done:
        for v in votes.values():
            tally[v] = tally.get(v, 0) + 1
        top = max(tally.values())
        tied = sorted(k for k, n in tally.items() if n == top)
    return {"people": P, "can_vote": me in P, "my_vote": votes.get(me), "voted": sorted(votes), "done": done,
            "tally": tally if done else None, "tied": tied if len(tied) > 1 else [], "agree": agree if len(tied) > 1 else {},
            "facilitator": s.facilitator}


@frappe.whitelist(methods=["POST"])
def facilitator_vote(session, candidate):
    me = require_leader()
    s = frappe.get_doc("EOS Session", session)
    if s.facilitator:
        frappe.throw(f"{s.facilitator} is already the facilitator.")
    P = facilitator_people()
    if me not in P:
        frappe.throw("The facilitator is chosen by the rest of the leadership team.")
    if candidate not in P:
        frappe.throw("Choose someone from the list.")
    votes, _ = _fac(s)
    before_voted = me in votes
    votes[me] = candidate
    s.facilitator_votes = frappe.as_json(votes)
    st = facilitator_state(s, me)
    if st["done"] and not st["tied"]:
        s.facilitator = max(st["tally"], key=st["tally"].get)
    elif st["done"]:
        s.facilitator_agree = frappe.as_json({})
    s.save(ignore_permissions=True)
    after = facilitator_state(s, me)
    if s.facilitator:
        activity.tell(f"{s.facilitator} will facilitate the {session_label(s.session_type)}: everyone has voted.", actor=me)
    elif after["done"]:
        activity.tell(f"The facilitator vote is tied between {', '.join(after['tied'])}. They need to agree on one.", actor=me)
    elif not before_voted:
        activity.tell(f"{me} voted for the facilitator ({len(votes)} of {len(P)}).", actor=me)
    return after


@frappe.whitelist(methods=["POST"])
def facilitator_agree(session, candidate=None, confirm=0):
    """After a tie: someone records the name the voters agreed between the tied names; everyone else confirms."""
    me = require_leader()
    s = frappe.get_doc("EOS Session", session)
    st = facilitator_state(s, me)
    if s.facilitator or not st["tied"]:
        frappe.throw("There is no tie to settle.")
    if me not in st["people"]:
        frappe.throw("Only the voters settle a tie.")
    _, agree = _fac(s)
    if candidate:
        if candidate not in st["tied"]:
            frappe.throw("Choose one of the tied names.")
        agree = {"proposed": candidate, "by": me, "confirmed": [me]}
    elif int(confirm):
        if not agree.get("proposed"):
            frappe.throw("Nobody has recorded an agreed name yet.")
        if me not in agree["confirmed"]:
            agree["confirmed"].append(me)
    s.facilitator_agree = frappe.as_json(agree)
    if agree.get("proposed") and all(m in agree.get("confirmed", []) for m in st["people"]):
        s.facilitator = agree["proposed"]
        activity.tell(f"{s.facilitator} will facilitate the {session_label(s.session_type)}: the tie is settled.", actor=me)
    s.save(ignore_permissions=True)
    return facilitator_state(s, me)


@frappe.whitelist(methods=["POST"])
def save_input(session, answers, submit=0):
    me = require_leader()
    _require_session_step(session)
    a = frappe.parse_json(answers) or {}
    keys = [k for k, _ in QUESTIONS.get(session, [])]
    a = {k: str(a.get(k, ""))[:3000] for k in keys}
    name = frappe.db.get_value("EOS Session Input", {"session": session, "member": me})
    doc = frappe.get_doc("EOS Session Input", name) if name else frappe.get_doc({"doctype": "EOS Session Input", "session": session, "member": me})
    if doc.get("submitted"):
        frappe.throw("Your input is already submitted.")
    doc.answers = frappe.as_json(a)
    if int(submit):
        missing = [label for k, label in QUESTIONS[session] if not a.get(k, "").strip()]
        if missing:
            frappe.throw("Answer every question first: " + "; ".join(m.split(" (")[0] for m in missing))
        doc.submitted, doc.submitted_on = 1, now_datetime()
    doc.save(ignore_permissions=True) if name else doc.insert(ignore_permissions=True)
    if int(submit):
        L = leaders()
        n = frappe.db.count("EOS Session Input", {"session": session, "submitted": 1, "member": ["in", L]})
        label = session_label(frappe.db.get_value("EOS Session", session, "session_type"))
        activity.tell(f"{me} handed in their {label} preparation ({n} of {len(L)}).", actor=me,
                      approver_extra=" Everyone is in: you can bring it together." if n == len(L) else None)
    return True


@frappe.whitelist(methods=["POST"])
def remind_inputs(session):
    me = require_leader()
    missing = [m for m in leaders() if not frappe.db.get_value("EOS Session Input", {"session": session, "member": m}, "submitted")]
    messaging.send(missing, "WhatsApp", "input_due", sent_by=me)
    return len(missing)


@frappe.whitelist(methods=["POST"])
def bring_together(session):
    me = require_approver()
    _require_session_step(session)
    L = leaders()
    if frappe.db.count("EOS Session Input", {"session": session, "submitted": 1, "member": ["in", L]}) < len(L):
        frappe.throw("All leaders must submit first.")
    out = synthesise(session)
    s = frappe.get_doc("EOS Session", session)
    s.synthesis, s.synthesis_source, s.status = frappe.as_json(out), "Claude", "Pre-read"
    s.save(ignore_permissions=True)
    if session == "fd":
        # The leaders' combined issues start the Leadership Issues List; the rest is the pre-read
        for t in (out.get("draft") or {}).get("issues") or []:
            if str(t).strip():
                frappe.get_doc({"doctype": "EOS Issue", "title": str(t)[:140], "owner_member": me, "raised_by": me,
                                "source": "Focus Day", "list_type": "Leadership", "source_doctype": "EOS Session",
                                "source_name": session}).insert(ignore_permissions=True)
    else:
        _apply_draft(session, out.get("draft") or {})
    for d in out.get("differ", []):
        frappe.get_doc({"doctype": "EOS Issue", "title": f"{session_label(s.session_type)}: {str(d.get('area', ''))[:60]}: {str(d.get('question', ''))[:160]}",
                        "owner_member": integrator() or me, "raised_by": me, "source": "Focus Day" if session == "fd" else "Vision", "list_type": "Leadership",
                        "source_doctype": "EOS Session", "source_name": session}).insert(ignore_permissions=True)
    messaging.send(L, "WhatsApp and email", "preread", sent_by=me)
    return out


def _apply_draft(session, d):
    v = frappe.get_single("VTO")
    s = lambda x: str(x or "")[:500]  # noqa: E731
    lines = lambda a: "\n".join(s(x) for x in (a or []) if str(x).strip())  # noqa: E731
    if session == "v5":
        v.core_values = lines(d.get("cv"))
        for k, f in (("purpose", "purpose"), ("niche", "niche"), ("t10", "ten_year_target"), ("tm", "target_market"), ("pp", "proven_process"), ("guar", "guarantee")):
            v.set(f, s(d.get(k)))
        u = (d.get("u3") or []) + ["", "", ""]
        v.unique_1, v.unique_2, v.unique_3 = s(u[0]), s(u[1]), s(u[2])
    else:
        y3, y1 = d.get("y3") or {}, d.get("y1") or {}
        for src, pre in ((y3, "y3"), (y1, "y1")):
            v.set(f"{pre}_date", s(src.get("date")))
            v.set(f"{pre}_revenue", s(src.get("rev")))
            v.set(f"{pre}_profit", s(src.get("profit")))
            v.set(f"{pre}_measurables", s(src.get("meas")))
        v.y3_looks_like, v.y1_goals = lines(y3.get("look")), lines(y1.get("goals"))
        lti = d.get("lti")
        v.long_term_issues = lines(lti if isinstance(lti, list) else [lti])
    v.save(ignore_permissions=True)


@frappe.whitelist(methods=["POST"])
def mark_held(session):
    require_approver()
    _require_session_step(session)
    s = frappe.get_doc("EOS Session", session)
    if not s.synthesis and session != "fd":
        frappe.throw("Bring the answers together first.")
    s.held, s.status = 1, "Held"
    s.save(ignore_permissions=True)
    return True


@frappe.whitelist(methods=["POST"])
def confirm(session, answer):
    me = require_leader()
    _require_session_step(session)
    if answer not in ("In", "Cannot support"):
        frappe.throw("Answer In or Cannot support.")
    s = frappe.get_doc("EOS Session", session)
    if not s.held:
        frappe.throw("The session has not been held yet.")
    for c in s.confirmations:
        if c.member == me:
            c.answer, c.answered_on = answer, now_datetime()
            break
    else:
        s.append("confirmations", {"member": me, "answer": answer, "answered_on": now_datetime()})
    s.save(ignore_permissions=True)
    if answer == "Cannot support":
        frappe.get_doc({"doctype": "EOS Issue", "title": f"{me} can't support the vision and plan from {session_label(s.session_type)} as it stands",
                        "owner_member": me, "raised_by": me, "source": "Vision", "source_doctype": "EOS Session",
                        "source_name": session}).insert(ignore_permissions=True)
    return True


VTO_FIELDS = {
    5: ("core_values", "purpose", "niche", "ten_year_target", "target_market", "unique_1", "unique_2", "unique_3", "proven_process", "guarantee"),
    6: ("y3_date", "y3_revenue", "y3_profit", "y3_measurables", "y3_looks_like", "y1_date", "y1_revenue", "y1_profit", "y1_measurables",
        "y1_goals", "rocks_aligned", "long_term_issues"),
}


@frappe.whitelist(methods=["POST"])
def update_vto(field, value):
    """Edit the vision and plan live in the session. Any change after the session asks everyone to confirm again."""
    require_leader()
    step = current_step()
    if step not in VTO_FIELDS or field not in VTO_FIELDS[step]:
        frappe.throw("That part of the vision and plan is not open for editing now.")
    key = f"v{step}"
    s = frappe.get_doc("EOS Session", key)
    if not s.synthesis:
        frappe.throw("The vision and plan opens for editing once the answers are brought together.")
    v = frappe.get_single("VTO")
    v.set(field, int(value) if field == "rocks_aligned" else str(value)[:3000])
    v.save(ignore_permissions=True)
    if s.held and s.confirmations:
        s.set("confirmations", [])
        s.save(ignore_permissions=True)
    return True


# ---------------- Session documents (pre-reading) ----------------
MAX_DOC = 15 * 1024 * 1024
DOC_TYPES = (".pdf", ".docx", ".xlsx", ".pptx", ".png", ".jpg", ".jpeg")


@frappe.whitelist(methods=["POST"])
def add_document(session, filename, filedata):
    """The Visionary or Integrator attaches reading to a session. Stored as a private file."""
    import base64
    require_approver()
    if not frappe.db.exists("EOS Session", session):
        frappe.throw("Unknown session")
    name = (filename or "").strip().replace("/", "-")[:140]
    if not name.lower().endswith(DOC_TYPES):
        frappe.throw("Attach a PDF, Word, Excel, PowerPoint or image file.")
    content = base64.b64decode((filedata or "").split(",")[-1])
    if not content or len(content) > MAX_DOC:
        frappe.throw("The file is empty or larger than 15 MB.")
    f = frappe.get_doc({"doctype": "File", "file_name": name, "is_private": 1, "content": content,
                        "attached_to_doctype": "EOS Session", "attached_to_name": session})
    f.save(ignore_permissions=True)
    return f.name


@frappe.whitelist(methods=["POST"])
def remove_document(file):
    require_approver()
    if frappe.db.get_value("File", file, "attached_to_doctype") != "EOS Session":
        frappe.throw("Not a session document")
    frappe.delete_doc("File", file, ignore_permissions=True)
    return True


@frappe.whitelist()
def document(file):
    """Open a session document. Leaders and the Board only."""
    me = current_member()
    if not (is_leader(me) or is_board(me)):
        frappe.throw("Session documents are for the leadership team.", frappe.PermissionError)
    f = frappe.get_doc("File", file)
    if f.attached_to_doctype != "EOS Session":
        frappe.throw("Not a session document", frappe.PermissionError)
    frappe.local.response.filename = f.file_name
    content = f.get_content()
    frappe.local.response.filecontent = content.encode() if isinstance(content, str) else content
    frappe.local.response.type = "download"
