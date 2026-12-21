"""The quarterly review (EOS Quarterly Pulse), one working day every 90 days.

Before: each leader calls their own 90-day priorities done or not done, and sends in problems and questions.
On the day, in order:
  1. Check-in: best news, what's working and what isn't, expectations for the day
  2. Review the quarter: weekly numbers and 90-day priorities, done or not done (target: 80% done)
  3. Unfinished priorities: carry into next quarter, move to the problems list, or drop
  4. Vision and plan: still true? Anything to change goes on the problems list
  5. Next quarter's 90-day priorities: 3 to 7 for the company, each owned and dated; each leader's own
  6. Solve the big problems
  7. Conclude: what we tell the rest of the team, rate the day (below 8 needs a reason)
Closing it starts the new quarter: the new priorities become the ones the weekly meeting tracks.

One EOS Session per quarter, named "q" + the quarter it plans (e.g. q2027-Q2), so history is kept.
Dates are agreed the usual way (offer 2 dates, vote, lock at quorum)."""
import json
from datetime import date

import frappe
from frappe.utils import add_days, add_months, getdate, now_datetime, today

from gassit_traction.eos import activity, messaging
from gassit_traction.eos.common import current_step, is_approver, leaders, require_leader

FIRST_STEP = 3  # once 90-day priorities exist and the weekly meeting is running
TARGET = 80
VTO_PARTS = [("core_values", "Core values"), ("core_focus", "Core focus: purpose and niche"), ("ten_year_target", "10-year target"),
             ("marketing", "Marketing strategy: target market, 3 uniques, proven process, guarantee"), ("y3", "3-year picture"),
             ("y1", "1-year plan"), ("long_term_issues", "Long-term problems list")]


def _s():
    return frappe.get_single("Traction Settings")


def is_quarterly(key):
    return bool(key) and key.startswith("q") and frappe.db.get_value("EOS Session", key, "session_type") == "Quarterly"


def next_quarter(label=None, end=None):
    """("2027-Q2", start, end) after the given quarter."""
    s = _s()
    label, end = label or s.quarter, getdate(end or s.quarter_end)
    y, q = int(label[:4]), int(label[-1])
    y, q = (y + 1, 1) if q == 4 else (y, q + 1)
    start = add_days(end, 1)
    return f"{y}-Q{q}", start, add_days(add_months(start, 3), -1)


def key_for(label):
    return f"q{label}"


def _state(doc):
    st = json.loads(doc.synthesis) if doc.synthesis else {}
    st.setdefault("carry", {})
    st.setdefault("vto", {})
    return st


def _save(doc, st):
    frappe.db.set_value("EOS Session", doc.name, "synthesis", json.dumps(st), update_modified=False)


def _require(key):
    me = require_leader()
    if not is_quarterly(key):
        frappe.throw("Unknown quarterly review.")
    doc = frappe.get_doc("EOS Session", key)
    if doc.held:
        frappe.throw("This quarterly review is closed.")
    return me, doc


# ---------------- Planning it ----------------
@frappe.whitelist(methods=["POST"])
def plan():
    """Create the quarterly review for the end of this quarter (Visionary, Integrator or Admin). It also happens by itself 3 weeks out."""
    require_leader()
    if not is_approver():
        frappe.throw("The Visionary or Integrator plans the quarterly review.")
    return ensure(force=True)


def ensure(force=False):
    s = _s()
    if current_step() < FIRST_STEP or not s.quarter or not s.quarter_end:
        if force:
            frappe.throw("The quarterly review starts once the 90-day priorities are set and the weekly meeting is running.")
        return None
    nxt, _, _ = next_quarter()
    key = key_for(nxt)
    if frappe.db.exists("EOS Session", key):
        return key
    if not force and getdate(s.quarter_end) > add_days(getdate(today()), 21):
        return None
    frappe.get_doc({"doctype": "EOS Session", "session_key": key, "session_type": "Quarterly", "status": "Polling"}).insert(ignore_permissions=True)
    activity.tell(f"The quarterly review for the end of {s.quarter} is ready to plan. The Visionary or Integrator offers 2 dates "
                  f"(the last 2 weeks of the quarter, or the first week of {nxt}).", url="/traction/#quarter")
    return key


def daily():
    try:
        ensure()
    except Exception:  # noqa: BLE001
        frappe.log_error(title="Gassit Way: planning the quarterly review failed")


def current_key():
    """The quarterly review that is not yet closed, if any."""
    r = frappe.get_all("EOS Session", filters={"session_type": "Quarterly", "held": 0}, pluck="name", order_by="creation desc", limit=1)
    return r[0] if r else None


# ---------------- Everything the screen needs ----------------
def _rocks(quarter):
    rows = frappe.get_all("Rock", filters={"quarter": quarter}, fields=["name", "title", "owner_member", "rock_type", "due_date", "status", "raised_as_issue"],
                          order_by="rock_type asc, owner_member asc")
    for r in rows:
        r.due_date = str(r.due_date) if r.due_date else None
    return rows


@frappe.whitelist()
def overview(key=None):
    require_leader()
    key = key or current_key()
    past = frappe.get_all("EOS Session", filters={"session_type": "Quarterly", "held": 1}, fields=["name", "session_date"], order_by="session_date desc", limit=8)
    s = _s()
    out = {"key": key, "quarter": s.quarter, "quarter_end": str(s.quarter_end) if s.quarter_end else None, "target": TARGET,
           "past": [{"key": p.name, "date": str(p.session_date), "summary": (json.loads(frappe.db.get_value("EOS Session", p.name, "synthesis") or "{}")).get("summary")}
                    for p in past],
           "can_plan": is_approver() and current_step() >= FIRST_STEP}
    if not key:
        return out
    doc = frappe.get_doc("EOS Session", key)
    nxt = key[1:]
    st = _state(doc)
    cur = _rocks(s.quarter)
    company = [r for r in cur if r.rock_type == "Company"]
    scored = [r for r in cur if r.status in ("Done", "Not done")]
    done = [r for r in cur if r.status == "Done"]
    v = frappe.get_single("VTO")
    out.update({
        "next": nxt, "date": str(doc.session_date) if doc.session_date else None, "start": doc.start_time, "end": doc.end_time,
        "rocks": cur, "next_rocks": _rocks(nxt), "state": st,
        "scored": len(scored), "total": len(cur), "done": len(done),
        "rate": round(100 * len(done) / len(scored)) if scored else None,
        "company_rate": round(100 * sum(1 for r in company if r.status == "Done") / len(company)) if company else None,
        "vto": [{"key": k, "label": lbl, "text": _vto_text(v, k)} for k, lbl in VTO_PARTS],
        "ready": _ready(doc, st, cur, nxt),
    })
    return out


def _vto_text(v, k):
    if k == "core_focus":
        return f"Purpose: {v.purpose or '—'}\nNiche: {v.niche or '—'}"
    if k == "marketing":
        return "\n".join([f"Target market: {v.target_market or '—'}", f"Uniques: {', '.join(x for x in (v.unique_1, v.unique_2, v.unique_3) if x) or '—'}",
                          f"Proven process: {v.proven_process or '—'}", f"Guarantee: {v.guarantee or '—'}"])
    if k == "y3":
        return "\n".join([f"{v.y3_date or ''} · revenue {v.y3_revenue or '—'} · profit {v.y3_profit or '—'}", v.y3_looks_like or ""]).strip()
    if k == "y1":
        return "\n".join([f"{v.y1_date or ''} · revenue {v.y1_revenue or '—'} · profit {v.y1_profit or '—'}", v.y1_goals or ""]).strip()
    return v.get(k) or "—"


def _ready(doc, st, cur, nxt):
    """What still stands between the team and closing the day, in agenda order."""
    left = []
    unscored = [r.title for r in cur if r.status not in ("Done", "Not done")]
    if unscored:
        left.append(f"Call done or not done for every 90-day priority ({len(unscored)} left)")
    undecided = [r.title for r in cur if r.status == "Not done" and r.name not in st["carry"]]
    if undecided:
        left.append(f"Decide what happens to each unfinished priority ({len(undecided)} left)")
    if len(st["vto"]) < len(VTO_PARTS):
        left.append(f"Review each part of the Vision and plan ({len(st['vto'])} of {len(VTO_PARTS)} done)")
    nr = _rocks(nxt)
    carried = sum(1 for r in cur if st["carry"].get(r.name) == "carry" and r.rock_type == "Company")
    nc = sum(1 for r in nr if r.rock_type == "Company") + carried
    if not 3 <= nc <= 7:
        left.append(f"Set 3 to 7 company priorities for {nxt} (now {nc}, counting those carried over)")
    elif any(not r.due_date for r in nr):
        left.append("Give every new priority a due date")
    return left


# ---------------- On the day ----------------
@frappe.whitelist(methods=["POST"])
def score(key, rock, status):
    me, doc = _require(key)
    if status not in ("Done", "Not done"):
        frappe.throw("Done or not done; nothing in between.")
    if frappe.db.get_value("Rock", rock, "quarter") != _s().quarter:
        frappe.throw("That priority is not from this quarter.")
    frappe.db.set_value("Rock", rock, "status", status)
    if status == "Done":
        st = _state(doc)
        if st["carry"].pop(rock, None):
            _save(doc, st)
    return True


@frappe.whitelist(methods=["POST"])
def decide(key, rock, choice):
    """An unfinished priority: carry it into next quarter, move it to the problems list, or drop it."""
    me, doc = _require(key)
    if choice not in ("carry", "issue", "drop"):
        frappe.throw("Carry it, move it to the problems list, or drop it.")
    if frappe.db.get_value("Rock", rock, "status") != "Not done":
        frappe.throw("Only unfinished priorities need a decision.")
    st = _state(doc)
    st["carry"][rock] = choice
    _save(doc, st)
    return True


@frappe.whitelist(methods=["POST"])
def review_vto(key, part, verdict, note=None):
    """Each part of the Vision and plan: still true, or needs a change (which goes on the problems list to solve)."""
    me, doc = _require(key)
    if part not in dict(VTO_PARTS) or verdict not in ("ok", "change"):
        frappe.throw("Mark it still true, or needs a change.")
    note = (note or "").strip()
    if verdict == "change" and len(note) < 5:
        frappe.throw("Say what needs to change.")
    st = _state(doc)
    st["vto"][part] = {"verdict": verdict, "note": note[:300], "by": me}
    _save(doc, st)
    if verdict == "change":
        frappe.get_doc({"doctype": "EOS Issue", "title": f"Change to {dict(VTO_PARTS)[part]}: {note}"[:140], "owner_member": me, "raised_by": me,
                        "list_type": "Leadership", "source": "Vision", "for_meeting": f"session:{key}"}).insert(ignore_permissions=True)
    return True


@frappe.whitelist(methods=["POST"])
def add_rock(key, title, owner, rock_type="Company", due_date=None):
    me, doc = _require(key)
    nxt, start, end = key[1:], *next_quarter()[1:]
    title = (title or "").strip()
    if len(title) < 5:
        frappe.throw("Write the priority so anyone can tell at quarter end whether it is done.")
    if rock_type == "Company" and owner not in leaders():
        frappe.throw("Company priorities are owned by a leader.")
    if not frappe.db.exists("Traction Member", owner):
        frappe.throw("Choose an owner.")
    if rock_type == "Company" and frappe.db.count("Rock", {"quarter": nxt, "rock_type": "Company"}) >= 7:
        frappe.throw("No more than 7 company priorities.")
    d = getdate(due_date) if due_date else end
    if not start <= d <= end:
        frappe.throw(f"The due date must be inside {nxt} ({frappe.utils.formatdate(start, 'd MMM')} to {frappe.utils.formatdate(end, 'd MMM')}).")
    frappe.get_doc({"doctype": "Rock", "title": title[:140], "owner_member": owner, "rock_type": rock_type, "quarter": nxt,
                    "due_date": d, "status": "On track"}).insert(ignore_permissions=True)
    return True


@frappe.whitelist(methods=["POST"])
def delete_rock(key, rock):
    _require(key)
    if frappe.db.get_value("Rock", rock, "quarter") != key[1:]:
        frappe.throw("Only next quarter's priorities can be removed here.")
    frappe.delete_doc("Rock", rock, ignore_permissions=True)
    return True


@frappe.whitelist(methods=["POST"])
def close(key, ratings, reasons=None, messages=None, no_messages=0):
    me, doc = _require(key)
    s = _s()
    st = _state(doc)
    cur, nxt = _rocks(s.quarter), key[1:]
    left = _ready(doc, st, cur, nxt)
    if left:
        frappe.throw("Before closing: " + "; ".join(left) + ".")
    r = {k: int(v) for k, v in (frappe.parse_json(ratings) or {}).items() if str(v).isdigit() and 1 <= int(v) <= 10 and k in leaders()}
    if not r:
        frappe.throw("Rate the day before closing.")
    why = {k: str(v).strip() for k, v in (frappe.parse_json(reasons) or {}).items() if str(v or "").strip()}
    low = [k for k, v in r.items() if v < 8 and not why.get(k)]
    if low:
        frappe.throw(f"Anything below 8 needs a reason, so the next one is better: {', '.join(low)}.")
    msgs = [str(x).strip() for x in (frappe.parse_json(messages) or []) if str(x or "").strip()]
    if not msgs and not int(no_messages or 0):
        frappe.throw("Agree what to tell the rest of the team, or tick that there is nothing to pass on.")

    # Unfinished priorities
    _, start, end = next_quarter()
    carried, moved, dropped = [], [], []
    for x in cur:
        c = st["carry"].get(x.name) if x.status == "Not done" else None
        if c == "carry":
            frappe.get_doc({"doctype": "Rock", "title": x.title, "owner_member": x.owner_member, "rock_type": x.rock_type, "quarter": nxt,
                            "due_date": end, "status": "On track"}).insert(ignore_permissions=True)
            carried.append(x)
        elif c == "issue":
            frappe.get_doc({"doctype": "EOS Issue", "title": f"Not done in {s.quarter}: {x.title}"[:140], "owner_member": x.owner_member, "raised_by": me,
                            "list_type": "Leadership", "source": "Rock", "source_doctype": "Rock", "source_name": x.name}).insert(ignore_permissions=True)
            moved.append(x)
        elif c == "drop":
            dropped.append(x)

    done = [x for x in cur if x.status == "Done"]
    rate = round(100 * len(done) / len(cur)) if cur else 0
    new = _rocks(nxt)
    avg = round(sum(r.values()) / len(r), 1)
    vto_changes = [f"- {dict(VTO_PARTS)[k]}: {v['note']}" for k, v in st["vto"].items() if v["verdict"] == "change"]
    L = lambda xs: [f"- {x.title} ({x.owner_member})" for x in xs] or ["- None"]  # noqa: E731
    lines = [f"Gassit quarterly review, {frappe.utils.formatdate(doc.session_date or today(), 'd MMMM yyyy')}", "",
             f"{s.quarter}: {len(done)} of {len(cur)} 90-day priorities done ({rate}%; the target is {TARGET}%)", "", "Done:"] + L(done) + \
            ["", "Carried into " + nxt + ":"] + L(carried) + ["", "Moved to the problems list:"] + L(moved) + ["", "Dropped:"] + L(dropped) + \
            ["", "Vision and plan: " + ("changes to make" if vto_changes else "all still true")] + vto_changes + \
            ["", f"90-day priorities for {nxt} ({frappe.utils.formatdate(start, 'd MMM')} to {frappe.utils.formatdate(end, 'd MMM yyyy')}):"] + \
            [f"- {x.title} ({x.owner_member}{', own' if x.rock_type == 'Individual' else ''}), due {frappe.utils.formatdate(x.due_date, 'd MMM')}" for x in new] + \
            ["", "To tell the rest of the team (each leader passes these on within 24 hours):"] + ([f"- {x}" for x in msgs] or ["- Nothing this time"]) + \
            ["", f"Rating: {avg}"] + [f"- {k} gave {v}: {why[k]}" for k, v in r.items() if v < 8]
    summary = "\n".join(lines)

    st.update({"summary": summary, "ratings": r, "reasons": why, "messages": msgs, "rate": rate, "closed_by": me, "closed_on": str(now_datetime())})
    _save(doc, st)
    frappe.db.set_value("EOS Session", key, {"held": 1, "status": "Held"})
    # The new quarter starts: the weekly meeting now tracks the new priorities
    frappe.db.set_single_value("Traction Settings", {"quarter": nxt, "quarter_start": start, "quarter_end": end, "quarterly_session_held": 1})
    cfg = _s()
    for m in leaders():
        email = frappe.db.get_value("Traction Member", m, "email")
        if email:
            try:
                messaging.send_email(cfg, email, f"Quarterly review summary: {s.quarter} closed, {nxt} priorities set", summary)
            except Exception:  # noqa: BLE001
                frappe.log_error(title="Gassit Way: quarterly summary email failed")
    activity.tell(f"Quarterly review closed by {me}: {rate}% of {s.quarter} priorities done (target {TARGET}%). "
                  f"{len(new)} priorities set for {nxt}. The full summary is in your email.", actor=None, url="/traction/#rocks")
    return summary
