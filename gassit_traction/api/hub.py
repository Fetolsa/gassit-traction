"""Meetings: everything a leader needs about meetings, in one place.

- Upcoming meetings (locked date) and meetings still being scheduled.
- "Meet now about a problem": an unplanned meeting always has a named problem, and runs the EOS way
  (identify, discuss, solve), ending with 7-day actions or the problem solved.
- Changing the time of a locked meeting: anyone registered proposes a time inside the agreed window; it applies
  once enough people approve (the quorum), and is dropped once that can no longer happen. Everyone is told.
- The pack before each meeting: the EOS agenda with timings, your part, the reading, and questions sent in advance.
"""
import json
from datetime import datetime, timedelta

import frappe
from frappe.utils import add_days, getdate, now_datetime

from gassit_traction.eos import activity
from gassit_traction.eos.common import current_member, current_step, is_approver, leaders, require_leader, session_label

# ---------------- EOS agendas ----------------
AGENDAS = {
    # Set-up Day (EOS Focus Day): share of the time for each part
    "fd": [("Check-in: name, best personal and business news, what you expect from today", 5),
           ("Hitting the ceiling: the 5 leadership abilities (simplify, delegate and elevate, predict, systemise, structure)", 10),
           ("Who does what (Accountability Chart): structure first, then names; one person per seat; gets it, wants it, has the capacity", 30),
           ("90-day priorities (Rocks): brainstorm, then keep, kill or combine; 3 to 7 for the company, then each leader's own", 20),
           ("Meeting rhythm (Meeting Pulse): the weekly meeting agenda, how we solve problems (identify, discuss, solve), day and time", 15),
           ("Weekly numbers (Scorecard): 5 to 15 numbers, each with one owner and a weekly goal", 15),
           ("Next steps: preparation for Vision Day 1, and its date", 3),
           ("Conclude: feedback, were expectations met, rate the day 1 to 10", 2)],
    "v5": [("Check-in", 5), ("Review the Set-up Day tools", 15), ("Core values: what we stand for", 25),
           ("Core focus: our purpose and niche", 20), ("10-year target", 15), ("Questions from the team", 10), ("Next steps and rating", 10)],
    "v6": [("Check-in", 5), ("Marketing strategy: who we serve, our uniques, our promise", 20), ("3-year picture", 20),
           ("1-year plan", 20), ("90-day priorities", 15), ("Problems to solve", 10), ("Next steps and rating", 10)],
    # Quarterly review (EOS Quarterly Pulse)
    "quarterly": [("Check-in: best news, what's working and what isn't, expectations for today", 10),
                  ("Review the quarter: weekly numbers and 90-day priorities, done or not done", 15),
                  ("Unfinished priorities: carry over, move to the problems list, or drop", 5),
                  ("Vision and plan: is it all still true?", 15), ("Next quarter's 90-day priorities: company, then each leader's own", 25),
                  ("Solve the big problems", 25), ("Questions from the team", 0), ("What we tell the team, and rate the day 1 to 10", 5)],
    "weekly": [("Good news (personal and business)", 5), ("Weekly numbers: on or off target", 5), ("90-day priorities: on or off track", 5),
               ("Customer and team headlines", 5), ("7-day actions: done or not done", 5), ("Problems to solve: pick the top 3, solve them", 60),
               ("Wrap up: actions repeated back, messages to share, rate the meeting", 5)],
}


def agenda(kind, start, end):
    """[(from, to, item)] with times shared out by EOS weighting and rounded to 5 minutes. The weekly meeting is fixed.
    A session can carry its own agenda for one sitting (e.g. a follow-up part 2), in fixed minutes: default gw_agenda_<key>."""
    import json as _j
    own = frappe.db.get_default(f"gw_agenda_{kind}")
    if own:
        out, t = [], datetime.strptime(start, "%H:%M")
        for label, m in _j.loads(own):
            out.append((t.strftime("%H:%M"), (t + timedelta(minutes=m)).strftime("%H:%M"), label))
            t += timedelta(minutes=m)
        return out
    items = AGENDAS[kind]
    t0 = datetime.strptime(start, "%H:%M")
    if kind == "weekly":
        mins = [m for _, m in items]
    else:
        total = (datetime.strptime(end, "%H:%M") - t0).seconds // 60
        w = sum(m for _, m in items)
        items = [x for x in items if x[1]]
        mins = [max(5, int(round(total * m / w / 5.0)) * 5) for _, m in items]
        mins[-1] += total - sum(mins)  # end on time
    out, t = [], t0
    for (label, _), m in zip(items, mins):
        out.append((t.strftime("%H:%M"), (t + timedelta(minutes=m)).strftime("%H:%M"), label))
        t += timedelta(minutes=m)
    return out


# ---------------- Who is registered ----------------
def registered():
    """Leaders who have signed in and said "I'm in"."""
    out = []
    for m in leaders():
        st = frappe.db.get_value("Traction Member", m, ["status", "committed"], as_dict=True)
        if st and st.status not in ("Invited", "Deactivated") and st.committed:
            out.append(m)
    return out


# ---------------- Overview ----------------
def _weekly_next():
    cfg = frappe.get_single("Traction Settings")
    if current_step() < 3 or not cfg.l10_day or not cfg.l10_time:
        return None
    d = getdate(now_datetime())
    for _ in range(8):
        if d.strftime("%A") == cfg.l10_day:
            break
        d = add_days(d, 1)
    end = (datetime.strptime(cfg.l10_time[:5], "%H:%M") + timedelta(minutes=90)).strftime("%H:%M")
    from gassit_traction.eos.common import resolve_target
    return {"target": resolve_target("l10:weekly"), "kind": "weekly", "title": "Weekly meeting", "date": str(d), "start": cfg.l10_time[:5], "end": end,
            "facilitator": cfg.l10_facilitator}


@frappe.whitelist()
def overview():
    me = require_leader()
    from gassit_traction.api.sessions import facilitator_state, quorum
    up, sched = [], []
    L = leaders()
    for s in frappe.get_all("EOS Session", filters={"held": 0}, fields=["name", "session_type", "session_date", "start_time", "end_time",
                                                                      "status", "input_due", "window_start", "window_end", "time_change", "facilitator"]):
        doc = frappe.get_doc("EOS Session", s.name)
        if s.session_date:
            tc = json.loads(s.time_change) if s.time_change else None
            up.append({"target": f"session:{s.name}", "kind": s.name, "title": session_label(s.session_type), "date": str(s.session_date),
                       "start": s.start_time, "end": s.end_time, "window": [s.window_start or s.start_time, s.window_end or s.end_time],
                       "status": s.status, "prep_due": str(s.input_due) if s.input_due else None,
                       "my_prep": bool(frappe.db.get_value("EOS Session Input", {"session": s.name, "member": me}, "submitted")),
                       "facilitator": s.facilitator, "time_change": tc, "questions": questions(f"session:{s.name}")})
        elif doc.options:
            opts = {str(o.option_date) for o in doc.options}
            n = sum(1 for m in L if opts <= {str(v.option_date) for v in doc.votes if v.member == m})
            f = facilitator_state(doc, me) if s.name == "fd" else None
            sched.append({"target": f"session:{s.name}", "kind": s.name, "title": session_label(s.session_type), "voted": n, "of": len(L),
                          "quorum": quorum(), "options": sorted(opts), "facilitator_voted": len(f["voted"]) if f else None,
                          "facilitator_of": len(f["people"]) if f else None})
    w = _weekly_next()
    if w:
        w["questions"] = questions("l10:weekly")
        w["open"] = w["target"] != "l10:weekly"
        up.append(w)
    up += scheduled_for(me)
    up.sort(key=lambda x: (x["date"], x["start"] or ""))
    live = [{"target": f"meet:{m.name}", "kind": "meet", "title": m.title, "issue": m.issue, "by": m.started_by, "started": str(m.started_on)}
            for m in frappe.get_all("Gassit Meeting", filters={"status": "Open", "started_on": [">", add_days(now_datetime(), -1)]},
                                    fields=["name", "title", "issue", "started_by", "started_on"], order_by="started_on desc")]
    problems = frappe.get_all("EOS Issue", filters={"status": "Open", "list_type": ["!=", "Long-term (V/TO)"]},
                              fields=["name", "title", "owner_member"], order_by="creation desc", limit=50)
    return {"upcoming": up, "scheduling": sched, "problem_meetings": live, "problems": problems, "registered": registered()}


# ---------------- Meet now about a problem ----------------
@frappe.whitelist(methods=["POST"])
def meet_now(problem=None, issue=None):
    me = require_leader()
    if issue:
        title = frappe.db.get_value("EOS Issue", issue, "title")
        if not title:
            frappe.throw("Unknown problem.")
    else:
        title = (problem or "").strip()
        if len(title) < 5:
            frappe.throw("Say what the problem is, in a few words.")
        issue = frappe.get_doc({"doctype": "EOS Issue", "title": title[:140], "owner_member": me, "raised_by": me,
                                "list_type": "Leadership", "source": "Problem meeting"}).insert(ignore_permissions=True).name
    m = frappe.get_doc({"doctype": "Gassit Meeting", "title": title[:140], "issue": issue, "started_by": me, "status": "Open",
                        "started_on": now_datetime()}).insert(ignore_permissions=True)
    activity.tell(f"{me} started a meeting about a problem: {title}. Open the app to join.", actor=me, url="/traction/#home")
    return {"target": f"meet:{m.name}", "title": m.title}


@frappe.whitelist(methods=["POST"])
def end_meeting(name, solved=0, outcome=None, action=None, owner=None):
    """EOS: a problem is solved when someone owns what happens next. So "solved" needs a 7-day action with an owner,
    or, where nothing more needs doing, the decision written down."""
    me = require_leader()
    m = frappe.get_doc("Gassit Meeting", name)
    if m.status == "Done":
        return True
    solved, action, outcome = int(solved), (action or "").strip(), (outcome or "").strip()
    if solved and not action and len(outcome) < 5:
        frappe.throw("Say what happens next: a 7-day action with an owner, or the decision if nothing more needs doing.")
    if action and owner not in leaders():
        frappe.throw("Choose who owns the 7-day action.")
    m.status, m.ended_on, m.outcome = "Done", now_datetime(), outcome[:500]
    m.save(ignore_permissions=True)
    if action:
        frappe.get_doc({"doctype": "EOS Todo", "title": action[:140], "owner_member": owner, "status": "Open",
                        "due_date": add_days(getdate(now_datetime()), 7), "from_issue": m.issue}).insert(ignore_permissions=True)
    if solved and m.issue:
        frappe.db.set_value("EOS Issue", m.issue, {"status": "Solved", "closed_on": getdate(now_datetime())})
    elif m.issue and outcome:
        d = frappe.get_doc("EOS Issue", m.issue)
        d.details = ((d.details or "") + f"\n\nMeeting {frappe.utils.formatdate(now_datetime(), 'd MMM')}: {outcome}").strip()[:2000]
        d.save(ignore_permissions=True)
    bits = [f"{me} closed the meeting about “{m.title}”: " + ("solved." if solved else "not solved yet; it stays on the problems list.")]
    if action:
        bits.append(f"7-day action: {action} ({owner}).")
    if outcome:
        bits.append(f"Decision: {outcome}" if solved else f"Where it got to: {outcome}")
    activity.tell(" ".join(bits), actor=me)
    return True


# ---------------- Changing the time of a locked meeting ----------------
def _hhmm(t):
    from gassit_traction.api.sessions import _hhmm as h
    return h(t)


@frappe.whitelist(methods=["POST"])
def propose_time(session, start, end, reason=None):
    me = require_leader()
    if me not in registered():
        frappe.throw("Sign in and say “I'm in” first.")
    s = frappe.get_doc("EOS Session", session)
    if not s.session_date or s.held:
        frappe.throw("This meeting has no locked date.")
    if s.time_change and json.loads(s.time_change).get("state") == "open":
        frappe.throw("A time change is already waiting for answers.")
    start, end = _hhmm(start), _hhmm(end)
    ws, we = s.window_start or s.start_time, s.window_end or s.end_time
    if start < ws or end > we or end <= start:
        frappe.throw(f"Choose a time inside the agreed window ({ws} to {we} Lagos time).")
    if (start, end) == (s.start_time, s.end_time):
        frappe.throw("That is the time already agreed.")
    tc = {"by": me, "start": start, "end": end, "reason": (reason or "").strip()[:200], "votes": {me: "yes"}, "state": "open",
          "when": str(now_datetime())}
    s.db_set("time_change", json.dumps(tc))
    _tell_time(s, tc, "proposed", me)
    _settle(s, tc)
    return tc


@frappe.whitelist(methods=["POST"])
def answer_time(session, answer):
    me = require_leader()
    if me not in registered():
        frappe.throw("Sign in and say “I'm in” first.")
    s = frappe.get_doc("EOS Session", session)
    tc = json.loads(s.time_change or "{}")
    if tc.get("state") != "open":
        frappe.throw("There is no time change waiting.")
    tc["votes"][me] = "yes" if answer in ("yes", "approve", 1, "1", True) else "no"
    s.db_set("time_change", json.dumps(tc))
    activity.tell(f"{me} {'approved' if tc['votes'][me] == 'yes' else 'rejected'} the new time for the {session_label(s.session_type)} "
                  f"({_t(tc['start'])} to {_t(tc['end'])} Lagos).", actor=me)
    _settle(s, tc)
    return tc


def _t(x):
    from gassit_traction.api.sessions import ampm
    return ampm(x)


def _settle(s, tc):
    from gassit_traction.api.sessions import quorum, send_calendar_invites
    R = registered()
    yes = sum(1 for m, v in tc["votes"].items() if v == "yes" and m in R)
    no = sum(1 for m, v in tc["votes"].items() if v == "no" and m in R)
    q = min(quorum(), len(R))
    if yes >= q:
        tc["state"] = "approved"
        s.db_set({"start_time": tc["start"], "end_time": tc["end"], "time_change": json.dumps(tc), "reminder_sent": 0})
        send_calendar_invites(s.name)
        _tell_time(s, tc, "approved", None)
    elif len(R) - no < q:
        tc["state"] = "rejected"
        s.db_set("time_change", json.dumps(tc))
        _tell_time(s, tc, "rejected", None)


def _tell_time(s, tc, what, actor):
    from gassit_traction.api.sessions import their_time
    from gassit_traction.eos import nudge
    name = session_label(s.session_type)
    day = frappe.utils.formatdate(s.session_date, "EEE d MMM")
    new = f"{_t(tc['start'])} to {_t(tc['end'])} Lagos time"
    for m in registered():
        if m == actor:
            continue
        yours = their_time(tc["start"], tc["end"], s.session_date, m)
        if what == "proposed":
            nudge.send_now(m, f"time:{s.name}", f"approve or reject a new time for the {name} on {day}: {new}{yours}",
                           f"{tc['by']} suggested it" + (f": {tc['reason']}" if tc["reason"] else "") +
                           f"; it is now {_t(s.start_time)} to {_t(s.end_time)}", respect_quiet=True, where="#home")
        elif what == "approved":
            nudge.send_now(m, f"timeok:{s.name}", f"note the new time for the {name} on {day}: {new}{yours}",
                           "enough of the team approved it; your calendar updates by itself", respect_quiet=False, where="#home")
        else:
            activity.tell(f"The suggested new time for the {name} was not approved. It stays {_t(s.start_time)} to {_t(s.end_time)} Lagos.",
                          only=m)


# ---------------- Questions and the pack ----------------
@frappe.whitelist()
def questions(target):
    rows = frappe.get_all("EOS Issue", filters={"for_meeting": target, "status": "Open"},
                          fields=["name", "title", "details", "raised_by", "creation"], order_by="creation asc")
    return [dict(r, creation=str(r.creation)) for r in rows]


@frappe.whitelist(methods=["POST"])
def add_question(target, text, details=None):
    me = require_leader()
    text = (text or "").strip()
    if len(text) < 3:
        frappe.throw("Write your question or problem.")
    from gassit_traction.api.voice import _check_target
    title = _check_target(target)
    frappe.get_doc({"doctype": "EOS Issue", "title": text[:140], "details": (details or "")[:1000], "owner_member": me, "raised_by": me,
                    "list_type": "Leadership", "source": "Before meeting", "for_meeting": target}).insert(ignore_permissions=True)
    activity.tell(f"{me} added a question for the {title}: {text[:90]}", actor=me)
    return questions(target)


def my_part(member, target):
    """What this person should do before the meeting, EOS style."""
    kind, _, ref = target.partition(":")
    out = []
    if kind == "session" and frappe.db.get_value("EOS Session", ref, "session_type") == "Quarterly":
        q = frappe.db.get_single_value("Traction Settings", "quarter")
        left = frappe.get_all("Rock", filters={"quarter": q, "owner_member": member, "status": ["not in", ["Done", "Not done"]]}, pluck="title")
        if left:
            out.append("Call each of your 90-day priorities done or not done (no “nearly”): " + ", ".join(left[:5]))
        out += ["Note one thing that is working and one that isn't, for the check-in",
                "Think about what must get done next quarter: 1 to 3 priorities you could own",
                "Send in the big problems you want solved on the day",
                "Look at the Vision and plan: is anything no longer true?"]
        return out
    if kind == "session":
        s = frappe.db.get_value("EOS Session", ref, ["status", "input_due", "facilitator", "name"], as_dict=True)
        if s.status == "Input" and not frappe.db.get_value("EOS Session Input", {"session": ref, "member": member}, "submitted"):
            out.append(f"Hand in your preparation" + (f" by {frappe.utils.formatdate(s.input_due, 'EEE d MMM')}" if s.input_due else "")
                       + " (you can answer by voice)")
        if s.status in ("Pre-read", "Input"):
            out.append("Read the reading on the session card when it is ready")
        out.append("Send any question you want covered, so it is on the list for the day")
        out.append("Be on time, phones away; join the call from the app if you are not in the room")
    else:  # weekly meeting
        week = add_days(getdate(now_datetime()), -getdate(now_datetime()).weekday())
        mine = frappe.get_all("Scorecard Measurable", filters={"owner_member": member, "active": 1}, fields=["name", "title"])
        missing = [m.title for m in mine if not frappe.db.exists("Scorecard Entry", {"measurable": m.name, "week_start": week})]
        if missing:
            out.append("Enter your weekly numbers: " + ", ".join(missing[:5]))
        rocks = frappe.get_all("Rock", filters={"owner_member": member, "status": ["not in", ["Done", "Not done"]]}, fields=["title", "status"])
        if rocks:
            out.append("Mark your 90-day priorities on or off track: " + ", ".join(r.title for r in rocks[:4]))
        todos = frappe.get_all("EOS Todo", filters={"owner_member": member, "status": "Open"}, fields=["title"])
        if todos:
            out.append(f"Tick off your 7-day actions ({len(todos)} open)")
        out.append("Add any problem you want solved to the list; the team picks the top 3 in the meeting")
    return out


def insights():
    """Things the numbers say, flagged as likely problems to solve (rules first; nothing is invented)."""
    out = []
    for m in frappe.get_all("Scorecard Measurable", filters={"active": 1}, fields=["name", "title", "goal", "goal_type", "owner_member"]):
        e = frappe.get_all("Scorecard Entry", filters={"measurable": m.name}, fields=["value"], order_by="week_start desc", limit=2)
        if len(e) == 2 and m.goal is not None:
            below = lambda v: (v < m.goal) if (m.goal_type or "At least") == "At least" else (v > m.goal)  # noqa: E731
            if all(below(x.value) for x in e):
                out.append(f"{m.title} off target 2 weeks running ({m.owner_member})")
    for r in frappe.get_all("Rock", filters={"status": "Off track"}, fields=["title", "owner_member"]):
        out.append(f"90-day priority off track: {r.title} ({r.owner_member})")
    return out[:8]


@frappe.whitelist()
def pack(target):
    me = current_member()
    if not (me and (me in leaders() or (target.startswith("meet:") and me in invitees(target[5:])))):
        frappe.throw("Not invited.", frappe.PermissionError)
    return build_pack(me, target)


@frappe.whitelist()
def my_meetings():
    """Meetings this person was invited to by name (works for staff as well as leaders)."""
    me = current_member()
    return scheduled_for(me) if me else []


def build_pack(member, target):
    from gassit_traction.api.sessions import window
    kind, _, ref = target.partition(":")
    if kind == "session":
        s = frappe.get_doc("EOS Session", ref)
        a, b = window(s)
        return {"title": session_label(s.session_type), "date": str(s.session_date), "start": a, "end": b,
                "agenda": agenda("quarterly" if s.session_type == "Quarterly" else ref, a, b), "my_part": my_part(member, target), "questions": questions(target),
                "reading_ready": s.status == "Pre-read", "facilitator": s.facilitator}
    if kind == "meet":
        import json as _j
        g = frappe.get_doc("Gassit Meeting", ref)
        spec = _j.loads(g.agenda or "[]")
        items = spec.get("items", []) if isinstance(spec, dict) else spec
        a = g.scheduled_start.strftime("%H:%M") if g.scheduled_start else "00:00"
        out, t = [], datetime.strptime(a, "%H:%M")
        for label, m in items:
            out.append((t.strftime("%H:%M"), (t + timedelta(minutes=m)).strftime("%H:%M"), label))
            t += timedelta(minutes=m)
        return {"title": g.title, "date": str(g.scheduled_start.date()) if g.scheduled_start else None, "start": a,
                "end": g.scheduled_end.strftime("%H:%M") if g.scheduled_end else a, "agenda": out,
                "my_part": (spec.get("prep", {}).get(member) if isinstance(spec, dict) else None) or ["Bring your draft ideas; what you agree here goes to the whole team to confirm"],
                "outcomes": spec.get("outcomes", []) if isinstance(spec, dict) else [], "lead": spec.get("lead") if isinstance(spec, dict) else None,
                "facilitator": spec.get("timekeeper") if isinstance(spec, dict) else None,
                "questions": questions(target), "invited": invitees(ref),
                "asked": {k: {"questions": v, "answers": _meet_answers(ref).get(k, {})} for k, v in ((spec.get("questions") or {}).items() if isinstance(spec, dict) else [])
                          if k == member or member in invitees(ref)},
                "my_questions": (spec.get("questions") or {}).get(member) if isinstance(spec, dict) else None}
    w = _weekly_next()
    if not w:
        frappe.throw("The weekly meeting is not set up yet.")
    return {"title": "Weekly meeting", "date": w["date"], "start": w["start"], "end": w["end"], "agenda": agenda("weekly", w["start"], w["end"]),
            "my_part": my_part(member, "l10:weekly"), "questions": questions("l10:weekly"), "insights": insights(),
            "problems": [i.title for i in frappe.get_all("EOS Issue", filters={"status": "Open", "list_type": "Leadership"}, fields=["title"], limit=15)],
            "facilitator": w["facilitator"]}


# ---------------- A review the leaders must answer (e.g. the draft 2027 goals) ----------------
# Set up with default gw_review = {"id", "title", "due" (Lagos datetime), "who": [...], "target", "sections": [[heading, text], ...]}.
# Each person answers once: no changes, or a suggested change (which goes on the meeting's list). Nudged until answered.
def _review():
    import json as _j
    raw = frappe.db.get_default("gw_review")
    return _j.loads(raw) if raw else None


def review_answers(r=None):
    import json as _j
    r = r or _review()
    raw = frappe.db.get_default(f"gw_review_answers_{r['id']}") if r else None
    return _j.loads(raw) if raw else {}


def review_open(r):
    return bool(r) and str(now_datetime()) < r["due"]


@frappe.whitelist()
def review():
    me = require_leader()
    r = _review()
    if not r:
        return None
    a = review_answers(r)
    author = me not in r["who"]
    # Whoever is not asked to review (the author) sees who answered and what they suggested
    return dict(r, answers={k: {"answer": v["answer"], "note": v.get("note") if (author or is_approver()) else None} for k, v in a.items()},
                mine=a.get(me), open=review_open(r), author=author)


@frappe.whitelist(methods=["POST"])
def review_answer(answer, note=None):
    import json as _j
    me = require_leader()
    r = _review()
    if not r or me not in r["who"]:
        frappe.throw("Nothing to review.")
    if not review_open(r):
        frappe.throw("The review has closed. Raise it in the meeting instead.")
    note = (note or "").strip()
    if answer not in ("ok", "change"):
        frappe.throw("Confirm no changes, or suggest a change.")
    if answer == "change" and len(note) < 5:
        frappe.throw("Say what you would change.")
    a = review_answers(r)
    a[me] = {"answer": answer, "note": note[:1000], "when": str(now_datetime())}
    frappe.db.set_default(f"gw_review_answers_{r['id']}", _j.dumps(a))
    if answer == "change":
        frappe.get_doc({"doctype": "EOS Issue", "title": f"{r['title']}: {note}"[:140], "details": note[:1000], "owner_member": me, "raised_by": me,
                        "list_type": "Leadership", "source": "Before meeting", "for_meeting": r.get("target")}).insert(ignore_permissions=True)
        activity.tell(f"{me} suggested a change to the {r['title']}: {note[:200]}", actor=me, url="/traction/#home")
    else:
        activity.tell(f"{me} reviewed the {r['title']}: no changes.", actor=me, url="/traction/#home")
    left = [m for m in r["who"] if m not in a]
    return {"left": left}


# ---------------- Scheduled meetings for named people only ----------------
def invitees(name):
    import json as _j
    raw = frappe.db.get_value("Gassit Meeting", name, "invitees")
    return _j.loads(raw) if raw else []


def schedule_meeting(title, start, minutes, people, agenda_items, by):
    """A meeting for named people only (e.g. drafting proposals for the team). start: 'YYYY-MM-DD HH:MM' Lagos time."""
    import json as _j
    from datetime import datetime as _dt
    st = _dt.strptime(start, "%Y-%m-%d %H:%M")
    en = st + timedelta(minutes=int(minutes))
    g = frappe.get_doc({"doctype": "Gassit Meeting", "title": title[:140], "started_by": by, "status": "Scheduled",
                        "scheduled_start": st, "scheduled_end": en, "invitees": _j.dumps(people),
                        "agenda": _j.dumps(agenda_items)}).insert(ignore_permissions=True)
    _invite(g, people)
    return g.name


def _invite(g, people):
    from gassit_traction.api.sessions import ampm, their_time
    from gassit_traction.eos import messaging, nudge
    st, en = g.scheduled_start, g.scheduled_end
    a, b = st.strftime("%H:%M"), en.strftime("%H:%M")
    def utc(d):
        return (d - timedelta(hours=1)).strftime("%Y%m%dT%H%M%SZ")  # Lagos is UTC+1 all year
    att = [(m, frappe.db.get_value("Traction Member", m, "email")) for m in people]
    att = [(m, e) for m, e in att if e]
    url = messaging.app_url()
    ics = "\r\n".join(["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Gassit//The Gassit Way//EN", "METHOD:REQUEST", "BEGIN:VEVENT",
                        f"UID:gassit-way-meet-{g.name}@ourway.gassit.io", f"DTSTAMP:{now_datetime().strftime('%Y%m%dT%H%M%SZ')}",
                        f"DTSTART:{utc(st)}", f"DTEND:{utc(en)}", f"SUMMARY:The Gassit Way: {g.title}",
                        f"DESCRIPTION:Join the call in the app: {url}", f"URL:{url}",
                        "ORGANIZER;CN=The Gassit Way:mailto:" + messaging.sender_address()] +
                       [f"ATTENDEE;CN={n};ROLE=REQ-PARTICIPANT;RSVP=TRUE:mailto:{e}" for n, e in att] +
                       ["END:VEVENT", "END:VCALENDAR"]) + "\r\n"
    cfg = frappe.get_single("Traction Settings")
    day = frappe.utils.formatdate(st.date(), "EEEE d MMMM")
    for m, e in att:
        body = "\n".join([f"Hi {m.split(' ')[0]},", "", f"{g.title}: {day}, {ampm(a)} to {ampm(b)} Lagos time{their_time(a, b, st.date(), m)}.",
                          f"Invited: {', '.join(people)}.", "", "Join the call in the app at the time; the invite is attached for your calendar.", "", url, "", "The Gassit Way"])
        try:
            messaging.send_email(cfg, e, f"{g.title}: {day}", body,
                                 attachments=[{"filename": "gassit-way.ics", "content": ics, "content_type": "text/calendar; method=REQUEST"}])
        except Exception:  # noqa: BLE001
            frappe.log_error(title="Gassit Way: meeting invite failed")
    for m in people:
        if m != g.started_by:
            nudge.send_now(m, f"meet:{g.name}", f"join {g.title.lower() if g.title[:1].isupper() and not g.title[:2].isupper() else g.title} on {frappe.utils.formatdate(st.date(), 'EEE d MMM')}, {ampm(a)} to {ampm(b)} Lagos time{their_time(a, b, st.date(), m)}",
                           f"invited: {', '.join(people)}. The call is in the app; a calendar invite is in your email", respect_quiet=False, where="#home")


def scheduled_for(me):
    out = []
    for g in frappe.get_all("Gassit Meeting", filters={"status": "Scheduled", "scheduled_end": [">", now_datetime()]},
                            fields=["name", "title", "scheduled_start", "scheduled_end", "started_by"], order_by="scheduled_start asc"):
        who = invitees(g.name)
        if me in who:
            out.append({"target": f"meet:{g.name}", "kind": "meet", "title": g.title, "date": str(g.scheduled_start.date()),
                        "start": g.scheduled_start.strftime("%H:%M"), "end": g.scheduled_end.strftime("%H:%M"),
                        "facilitator": None, "invited": who, "questions": questions(f"meet:{g.name}")})
    return out


# ---------------- Questions a meeting asks someone to answer beforehand ----------------
def _meet_answers(ref):
    import json as _j
    raw = frappe.db.get_default(f"gw_meet_answers_{ref}")
    return _j.loads(raw) if raw else {}


def _invited_or_throw(target):
    me = current_member()
    if not (me and target.startswith("meet:") and (me in invitees(target[5:]) or me in leaders() and me == frappe.db.get_value("Gassit Meeting", target[5:], "started_by"))):
        frappe.throw("Not invited.", frappe.PermissionError)
    return me


@frappe.whitelist(methods=["POST"])
def meet_answer(target, idx, text):
    import json as _j
    me = _invited_or_throw(target)
    ref = target[5:]
    spec = _j.loads(frappe.db.get_value("Gassit Meeting", ref, "agenda") or "{}")
    qs = (spec.get("questions") or {}).get(me) if isinstance(spec, dict) else None
    i = int(idx)
    if not qs or not 0 <= i < len(qs):
        frappe.throw("No such question.")
    a = _meet_answers(ref)
    a.setdefault(me, {})[str(i)] = (text or "").strip()[:4000]
    frappe.db.set_default(f"gw_meet_answers_{ref}", _j.dumps(a))
    left = sum(1 for k in range(len(qs)) if not a[me].get(str(k)))
    if not left and not frappe.cache().get_value(f"gw-ans:{ref}:{me}", expires=True):
        frappe.cache().set_value(f"gw-ans:{ref}:{me}", 1, expires_in_sec=86400)
        title = frappe.db.get_value("Gassit Meeting", ref, "title")
        activity.tell(f"{me} answered all the questions for the {title} meeting. Read them in the meeting's agenda.", actor=me,
                      url="/traction/#home", only=[m for m in invitees(ref) if m != me])
        from gassit_traction.eos import nudge
        for m in invitees(ref):
            if m != me:
                nudge.send_now(m, f"answered:{ref}", f"read {me}'s answers before the {title} meeting",
                               "they are in the meeting's agenda in the app (Get ready)", respect_quiet=False, where="#home", channels=("WhatsApp",))
    return {"left": left}
