"""The EOS tools: Who does what, 90-day priorities, Problems to solve, 7-day actions, Weekly meeting, Weekly numbers, data clean-up,
Values check, the way we do things and team messages. Each tool checks that its step is open."""
import frappe
from frappe.utils import add_days, getdate, now_datetime, today

from gassit_traction.eos import messaging
from gassit_traction.eos.common import (current_member, current_step, is_admin, is_leader, leaders, require_leader,
                                        require_rolled_out_or_leader, require_unlocked, settings)
from gassit_traction.eos.scorecard import is_ready, week_start

SEGMENTS = 7


def _set_setting(field, value):
    frappe.db.set_single_value("Traction Settings", field, value)
    frappe.clear_cache(doctype="Traction Settings")


# ---------------- Accountability Chart ----------------
def _ac_editable():
    require_unlocked("ac")
    if current_step() != 1:
        frappe.throw("The Who does what chart is signed off. Changes now go through the quarterly review.")
    return require_leader()


@frappe.whitelist(methods=["POST"])
def save_seat(seat_name, roles, name=None):
    _ac_editable()
    if settings().ac_structure_agreed:
        frappe.throw("The structure is agreed. Put names in the roles now.")
    roles = (frappe.parse_json(roles) or []) + [""] * 5
    if name:
        d = frappe.get_doc("Accountability Seat", name)
    else:
        integ = frappe.db.get_value("Accountability Seat", {"seat_kind": "Integrator"})
        n = frappe.db.count("Accountability Seat")
        d = frappe.get_doc({"doctype": "Accountability Seat", "seat_kind": "Function", "level": 1, "parent_seat": integ, "sort_order": n})
    d.seat_name = (seat_name or "").strip() or "New function"
    for i in range(5):
        d.set(f"role_{i + 1}", str(roles[i] or "")[:140])
    d.save(ignore_permissions=True) if name else d.insert(ignore_permissions=True)
    return d.name


@frappe.whitelist(methods=["POST"])
def start_chart(template="eos"):
    """Start an empty chart: the EOS default structure, or just the Visionary and Integrator roles."""
    _ac_editable()
    if frappe.db.count("Accountability Seat"):
        frappe.throw("The chart has already been started.")
    from gassit_traction.eos.sample import SEATS
    rows = SEATS if template == "eos" else [(t, k, [""] * 5) for t, k, _ in SEATS[:2]]
    names = {}
    for i, (t, kind, roles) in enumerate(rows):
        d = {"doctype": "Accountability Seat", "seat_name": t, "seat_kind": kind, "level": 1, "sort_order": i,
             "parent_seat": names.get("Integrator") if kind == "Function" else names.get("Visionary") if kind == "Integrator" else None}
        for j, r in enumerate(roles):
            d[f"role_{j + 1}"] = r
        names[kind if kind != "Function" else t] = frappe.get_doc(d).insert(ignore_permissions=True).name
    return True


@frappe.whitelist(methods=["POST"])
def delete_seat(name):
    _ac_editable()
    if settings().ac_structure_agreed:
        frappe.throw("The structure is agreed.")
    if frappe.db.get_value("Accountability Seat", name, "seat_kind") != "Function":
        frappe.throw("The Visionary and Integrator roles stay.")
    frappe.delete_doc("Accountability Seat", name, ignore_permissions=True)
    return True


@frappe.whitelist(methods=["POST"])
def agree_structure():
    _ac_editable()
    seats = frappe.get_all("Accountability Seat", filters={"level": 1}, fields=["*"])
    front = [s for s in seats if s.seat_kind == "Function"]
    if not 3 <= len(front) <= 7:
        frappe.throw("EOS needs 3 to 7 front-line functions.")
    if not all(sum(1 for i in range(1, 6) if (s.get(f"role_{i}") or "").strip()) == 5 for s in seats):
        frappe.throw("Every function needs 5 roles.")
    _set_setting("ac_structure_agreed", 1)
    return True


@frappe.whitelist(methods=["POST"])
def assign_person(seat, person):
    _ac_editable()
    if not settings().ac_structure_agreed:
        frappe.throw("Structure first, names second: agree the structure before putting names in.")
    if person and person not in leaders():
        frappe.throw("Front-line roles are held by the leadership team.")
    frappe.db.set_value("Accountability Seat", seat, "person", person or None)
    return True


@frappe.whitelist(methods=["POST"])
def set_gwc(person, key, value):
    _ac_editable()
    field = {"g": "gwc_get", "w": "gwc_want", "c": "gwc_capacity"}[key]
    if value not in ("", "Yes", "No"):
        frappe.throw("Yes or No")
    for s in frappe.get_all("Accountability Seat", filters={"person": person}, pluck="name"):
        frappe.db.set_value("Accountability Seat", s, field, value)
    return True


@frappe.whitelist(methods=["POST"])
def log_gwc_issue(person):
    me = _ac_editable()
    if not frappe.db.exists("EOS Issue", {"source": "GWC", "about_member": person, "status": "Open"}):
        frappe.get_doc({"doctype": "EOS Issue", "title": f'{person}: a "no" on gets it, wants it or capacity in Who does what', "owner_member": frappe.db.get_single_value("Traction Settings", "visionary") or me,
                        "raised_by": me, "source": "GWC", "about_member": person}).insert(ignore_permissions=True)
    return True


@frappe.whitelist(methods=["POST"])
def set_ac_question(key, value):
    _ac_editable()
    _set_setting({"structure": "ac_q_structure", "seats": "ac_q_seats", "time": "ac_q_time"}[key], int(value))
    return True


# ---------------- Rocks ----------------
@frappe.whitelist(methods=["POST"])
def add_rock(title, owner_member, rock_type, due_date, milestones=None):
    require_unlocked("rocks")
    require_leader()
    s = settings()
    if rock_type == "Company":
        if owner_member not in leaders():
            frappe.throw("Company priorities are owned by a leader.")
        if frappe.db.count("Rock", {"quarter": s.quarter, "rock_type": "Company"}) >= 7:
            frappe.throw("No more than 7 company priorities.")
    ms = [{"description": m.get("description"), "due_date": m.get("due_date")} for m in (frappe.parse_json(milestones) or []) if m.get("description")]
    d = frappe.get_doc({"doctype": "Rock", "title": title.strip(), "owner_member": owner_member, "rock_type": rock_type,
                        "quarter": s.quarter, "due_date": due_date, "milestones": ms}).insert(ignore_permissions=True)
    return d.name


@frappe.whitelist(methods=["POST"])
def add_milestone(rock, description, due_date):
    require_leader()
    d = frappe.get_doc("Rock", rock)
    d.append("milestones", {"description": description, "due_date": due_date})
    d.save(ignore_permissions=True)
    return True


@frappe.whitelist(methods=["POST"])
def delete_rock(rock):
    require_leader()
    if current_step() != 2:
        frappe.throw("90-day priorities are fixed for the quarter once signed off.")
    frappe.delete_doc("Rock", rock, ignore_permissions=True)
    return True


def _rock_owner_or_leader(rock):
    me = current_member()
    if not (is_leader(me) or frappe.db.get_value("Rock", rock, "owner_member") == me):
        frappe.throw("Only the owner or a leader can update this 90-day priority.", frappe.PermissionError)
    return me


@frappe.whitelist(methods=["POST"])
def set_rock_status(rock, status):
    require_unlocked("l10")
    _rock_owner_or_leader(rock)
    if status in ("Done", "Not done") and not is_leader():
        frappe.throw("Done or not done is called by the leadership team at quarter end.")
    frappe.db.set_value("Rock", rock, "status", status)
    return True


@frappe.whitelist(methods=["POST"])
def toggle_milestone(rock, milestone):
    require_unlocked("l10")
    _rock_owner_or_leader(rock)
    done = frappe.db.get_value("Rock Milestone", milestone, "done")
    frappe.db.set_value("Rock Milestone", milestone, {"done": 0 if done else 1, "done_on": None if done else today()})
    return True


@frappe.whitelist(methods=["POST"])
def rock_to_issue(rock):
    me = _rock_owner_or_leader(rock)
    r = frappe.get_doc("Rock", rock)
    frappe.get_doc({"doctype": "EOS Issue", "title": f"Off track: {r.title}", "owner_member": r.owner_member, "raised_by": me,
                    "source": "Rock", "source_doctype": "Rock", "source_name": rock}).insert(ignore_permissions=True)
    r.db_set("raised_as_issue", 1)
    return True


# ---------------- Issues & To-dos ----------------
@frappe.whitelist(methods=["POST"])
def add_issue(title, owner_member=None, details=None):
    require_unlocked("issues")
    require_rolled_out_or_leader()
    me = current_member()
    d = frappe.get_doc({"doctype": "EOS Issue", "title": title.strip()[:140], "details": details, "owner_member": owner_member or me,
                        "raised_by": me, "list_type": "Leadership" if is_leader(me) else "Departmental"}).insert(ignore_permissions=True)
    return d.name


@frappe.whitelist(methods=["POST"])
def set_top_three(issue, value):
    require_leader()
    if int(value) and frappe.db.count("EOS Issue", {"status": "Open", "top_three": 1, "name": ["!=", issue]}) >= 3:
        frappe.throw("Only 3 issues can be top 3. Remove one first.")
    frappe.db.set_value("EOS Issue", issue, "top_three", int(value))
    return True


@frappe.whitelist(methods=["POST"])
def solve_issue(issue, todo_title, todo_owner, meeting=None):
    require_leader()
    d = frappe.get_doc("EOS Issue", issue)
    d.status, d.top_three, d.closed_on = "Solved", 0, today()
    d.save(ignore_permissions=True)
    frappe.get_doc({"doctype": "EOS Todo", "title": (todo_title or f"Follow up: {d.title}")[:140], "owner_member": todo_owner,
                    "due_date": add_days(today(), 7), "from_issue": issue, "from_meeting": meeting}).insert(ignore_permissions=True)
    return True


@frappe.whitelist(methods=["POST"])
def drop_issue(issue):
    require_leader()
    frappe.db.set_value("EOS Issue", issue, {"status": "Dropped", "top_three": 0, "closed_on": today()})
    return True


@frappe.whitelist(methods=["POST"])
def set_todo_status(todo, status):
    me = current_member()
    owner = frappe.db.get_value("EOS Todo", todo, "owner_member")
    if not (is_leader(me) or owner == me):
        frappe.throw("Only the owner or a leader can update this 7-day action.", frappe.PermissionError)
    if status not in ("Open", "Done", "Not done"):
        frappe.throw("Unknown status")
    frappe.db.set_value("EOS Todo", todo, "status", status)
    return True


# ---------------- L10 ----------------
@frappe.whitelist(methods=["POST"])
def save_l10_settings(day=None, time=None, facilitator=None, ids=None):
    require_unlocked("l10")
    require_leader()
    if day is not None:
        _set_setting("l10_day", day)
    if time is not None:
        _set_setting("l10_time", time)
    if facilitator is not None:
        _set_setting("l10_facilitator", facilitator)
    if ids is not None:
        _set_setting("ids_walked_through", int(ids))
    return True


@frappe.whitelist(methods=["POST"])
def start_meeting():
    require_unlocked("l10")
    me = require_leader()
    s = settings()
    if not (s.l10_day and s.l10_time and s.l10_facilitator and s.ids_walked_through):
        frappe.throw("Set the day, time and facilitator, and walk through how we solve problems first.")
    open_m = frappe.get_all("L10 Meeting", filters={"status": "Open"}, pluck="name", limit=1)
    if open_m:
        return open_m[0]
    practice = current_step() == 3 and not frappe.db.count("L10 Meeting", {"status": "Closed"})
    d = frappe.get_doc({"doctype": "L10 Meeting", "meeting_date": today(), "facilitator": s.l10_facilitator or me, "practice_run": int(practice),
                        "segment_seconds": frappe.as_json([0] * SEGMENTS)}).insert(ignore_permissions=True)
    return d.name


@frappe.whitelist(methods=["POST"])
def save_meeting_clock(meeting, segment, seconds):
    require_leader()
    sec = [int(x) for x in (frappe.parse_json(seconds) or [])][:SEGMENTS]
    frappe.db.set_value("L10 Meeting", meeting, {"current_segment": int(segment), "segment_seconds": frappe.as_json(sec)}, update_modified=False)
    return True


@frappe.whitelist(methods=["POST"])
def add_headline(meeting, kind, text):
    me = require_leader()
    d = frappe.get_doc("L10 Meeting", meeting)
    d.append("headlines", {"kind": kind, "text": text[:240], "by_member": me})
    d.save(ignore_permissions=True)
    return True


@frappe.whitelist(methods=["POST"])
def measurable_to_issue(measurable):
    me = require_leader()
    m = frappe.get_doc("Scorecard Measurable", measurable)
    frappe.get_doc({"doctype": "EOS Issue", "title": f"Off goal or missing: {m.title}", "owner_member": m.owner_member, "raised_by": me,
                    "source": "Measure", "source_doctype": "Scorecard Measurable", "source_name": measurable}).insert(ignore_permissions=True)
    return True


@frappe.whitelist(methods=["POST"])
def close_meeting(meeting, ratings, reasons=None, messages=None, no_messages=0):
    me = require_leader()
    r = {k: int(v) for k, v in (frappe.parse_json(ratings) or {}).items() if str(v).isdigit() and 1 <= int(v) <= 10}
    if not r:
        frappe.throw("Rate the meeting before closing.")
    why = {k: str(v).strip() for k, v in (frappe.parse_json(reasons) or {}).items() if str(v or "").strip()}
    low = [k for k, v in r.items() if v < 8 and not why.get(k)]
    if low:
        frappe.throw(f"Anything below 8 needs a reason, so the next meeting can be better: {', '.join(low)}.")
    msgs = [str(x).strip() for x in (frappe.parse_json(messages) or []) if str(x or "").strip()]
    if not msgs and not int(no_messages or 0):
        frappe.throw("Agree what to tell the rest of the team, or tick that there is nothing to pass on this week.")
    d = frappe.get_doc("L10 Meeting", meeting)
    d.set("ratings", [{"member": k, "rating": v} for k, v in r.items() if k in leaders()])
    d.average_rating = round(sum(r.values()) / len(r), 1)
    d.status = "Closed"
    new_todos = frappe.get_all("EOS Todo", filters={"creation": [">=", d.creation]}, fields=["title", "owner_member", "due_date"])
    solved = frappe.get_all("EOS Issue", filters={"status": "Solved", "closed_on": today()}, pluck="title")
    off = frappe.get_all("Rock", filters={"status": "Off track", "quarter": settings().quarter}, fields=["title", "owner_member"])
    lines = ["Gassit weekly meeting summary, " + str(d.meeting_date), "", "90-day priorities off track:"] + [f"- {x.title} ({x.owner_member})" for x in off] + ["", "Problems solved:"] + \
        [f"- {t}" for t in solved] + ["", "New 7-day actions:"] + [f"- {t.title}: {t.owner_member}, due {t.due_date}" for t in new_todos] + ["", "To tell the rest of the team (each leader passes these on to their people within 24 hours):"] + \
        ([f"- {x}" for x in msgs] or ["- Nothing this week"]) + ["", f"Meeting rating: {d.average_rating}"] + \
        ([f"- {k} gave {r[k]}: {why[k]}" for k in r if r[k] < 8] if any(v < 8 for v in r.values()) else [])
    d.summary = "\n".join(lines)
    d.save(ignore_permissions=True)
    messaging.send(leaders(), "WhatsApp and email", "l10_summary", sent_by=me, extra_email_body=d.summary)
    return d.summary


@frappe.whitelist(methods=["POST"])
def mark_quarterly_held():
    require_leader()
    _set_setting("quarterly_session_held", 1)
    return True


# ---------------- Scorecard ----------------
UNITS = ("Count", "Tonnes", "Percent", "Naira million", "Naira thousand")


@frappe.whitelist(methods=["POST"])
def add_measurable(title, owner_member, unit, goal, goal_type, source, aggregate="Sum", auto_method=None, depends_on=None):
    require_unlocked("scorecard")
    require_leader()
    if current_step() != 4 and not is_admin():
        frappe.throw("Numbers change at the quarterly review.")
    if frappe.db.count("Scorecard Measurable", {"active": 1}) >= 15:
        frappe.throw("No more than 15 numbers.")
    if owner_member not in leaders():
        frappe.throw("Each number is owned by a leader.")
    d = frappe.get_doc({"doctype": "Scorecard Measurable", "title": title.strip(), "owner_member": owner_member, "unit": unit if unit in UNITS else "Count",
                        "goal": float(goal), "goal_type": goal_type, "source": source, "aggregate": aggregate, "auto_method": auto_method,
                        "sort_order": frappe.db.count("Scorecard Measurable"),
                        "depends_on": [{"cleanup_item": c} for c in (frappe.parse_json(depends_on) or [])]}).insert(ignore_permissions=True)
    return d.name


@frappe.whitelist(methods=["POST"])
def delete_measurable(measurable):
    require_leader()
    if current_step() != 4:
        frappe.throw("Numbers change at the quarterly review.")
    frappe.db.set_value("Scorecard Measurable", measurable, "active", 0)
    return True


@frappe.whitelist(methods=["POST"])
def set_entry(measurable, week, value=None, reason=None):
    require_unlocked("scorecard")
    me = current_member()
    m = frappe.get_doc("Scorecard Measurable", measurable)
    if not is_ready(m):
        frappe.throw("This number starts tracking once its data clean-up is verified.")
    if m.source == "Manual" and not (m.owner_member == me or is_leader(me)):
        frappe.throw("Only the owner or a leader can enter this number.", frappe.PermissionError)
    if m.source == "Auto" and not is_leader(me):
        frappe.throw("Only the leadership team can override an auto number.", frappe.PermissionError)
    if m.source == "Auto" and not (reason or "").strip():
        frappe.throw("Give a reason for the override.")
    ws = week_start(week)
    name = f"{measurable}-{ws}"
    val = None if value in (None, "") else float(value)
    if frappe.db.exists("Scorecard Entry", name):
        e = frappe.get_doc("Scorecard Entry", name)
    else:
        e = frappe.get_doc({"doctype": "Scorecard Entry", "measurable": measurable, "week_start": ws})
    e.value, e.entered_by = val, me
    e.entry_source = "Override" if m.source == "Auto" else "Manual"
    e.override_reason = reason if m.source == "Auto" else None
    e.save(ignore_permissions=True) if e.get("name") and frappe.db.exists("Scorecard Entry", name) else e.insert(ignore_permissions=True)
    return True


@frappe.whitelist(methods=["POST"])
def remind_missing():
    me = require_leader()
    ws = add_days(week_start(), -7)
    owners = set()
    for m in frappe.get_all("Scorecard Measurable", filters={"active": 1}, fields=["name", "owner_member"]):
        if is_ready(m.name) and not frappe.db.get_value("Scorecard Entry", f"{m.name}-{ws}", "value"):
            owners.add(m.owner_member)
    messaging.send(sorted(owners), "WhatsApp", "numbers_due", sent_by=me)
    return len(owners)


@frappe.whitelist(methods=["POST"])
def add_cleanup(title, owner_member, verifier, due_date, done_by=None, is_proof_check=0):
    require_unlocked("scorecard")
    require_leader()
    if not (title or "").strip():
        frappe.throw("Say what needs cleaning up.")
    if owner_member == verifier:
        frappe.throw("Someone other than the owner verifies it.")
    return frappe.get_doc({"doctype": "Data Cleanup Item", "title": title.strip(), "owner_member": owner_member,
                           "done_by": done_by or owner_member, "verifier": verifier, "due_date": due_date,
                           "is_proof_check": int(is_proof_check or 0)}).insert(ignore_permissions=True).name


@frappe.whitelist(methods=["POST"])
def delete_cleanup(item):
    require_unlocked("scorecard")
    require_leader()
    if frappe.db.get_value("Data Cleanup Item", item, "status") == "Verified":
        frappe.throw("A verified item stays on the record.")
    frappe.delete_doc("Data Cleanup Item", item, ignore_permissions=True)
    return True


@frappe.whitelist(methods=["POST"])
def set_cleanup_status(item, status):
    require_unlocked("scorecard")
    me = current_member()
    d = frappe.get_doc("Data Cleanup Item", item)
    if status == "Verified":
        if not (d.verifier == me or is_admin(me)):
            frappe.throw(f"{d.verifier} verifies this item.", frappe.PermissionError)
        if d.status not in ("Done", "Verified"):
            frappe.throw("The owner marks it done first.")
        d.verified_on = today()
    else:
        if not (d.owner_member == me or is_admin(me)):
            frappe.throw(f"{d.owner_member} owns this item.", frappe.PermissionError)
    d.status = status
    d.save(ignore_permissions=True)
    return True


@frappe.whitelist(methods=["POST"])
def nudge_cleanup(item):
    me = require_leader()
    d = frappe.get_doc("Data Cleanup Item", item)
    if d.status == "Done":
        messaging.send([d.verifier], "WhatsApp", "verify", sent_by=me)
    else:
        messaging.send([d.owner_member], "WhatsApp", "cleanup", sent_by=me)
    return True


# ---------------- People Analyzer & process ----------------
@frappe.whitelist(methods=["POST"])
def set_people_rating(member, value, rating):
    require_unlocked("people")
    require_leader()
    if rating not in ("+", "±", "−", ""):
        frappe.throw("Rate +, ± or −")
    s = settings()
    name = frappe.db.get_value("People Analysis", {"member": member, "quarter": s.quarter})
    d = frappe.get_doc("People Analysis", name) if name else frappe.get_doc({"doctype": "People Analysis", "member": member, "quarter": s.quarter})
    r = frappe.parse_json(d.ratings or "{}") or {}
    r[value] = rating
    d.ratings = frappe.as_json(r)
    cv = [x.strip() for x in (frappe.db.get_single_value("VTO", "core_values") or "").splitlines() if x.strip()]
    if cv and all(r.get(c) for c in cv):
        minus, pm = sum(1 for c in cv if r[c] == "−"), sum(1 for c in cv if r[c] == "±")
        d.result = "Above the bar" if not minus and pm <= 1 else "Below the bar"
    d.save(ignore_permissions=True) if name else d.insert(ignore_permissions=True)
    return True


@frappe.whitelist(methods=["POST"])
def add_process(title, owner_member):
    require_unlocked("process")
    require_leader()
    n = frappe.db.count("Core Process")
    return frappe.get_doc({"doctype": "Core Process", "title": (title or "").strip(), "owner_member": owner_member,
                           "sort_order": n}).insert(ignore_permissions=True).name


@frappe.whitelist(methods=["POST"])
def processes_from_vto():
    """Start the list from the proven process agreed in the vision and plan (comma or line separated)."""
    require_unlocked("process")
    require_leader()
    if frappe.db.count("Core Process"):
        frappe.throw("These are already listed.")
    import re
    pp = frappe.db.get_single_value("VTO", "proven_process") or ""
    steps = [x.strip() for x in re.split(r"[,\n→>]+|\bthen\b", pp) if x.strip()]
    for i, t in enumerate(steps):
        frappe.get_doc({"doctype": "Core Process", "title": t, "sort_order": i}).insert(ignore_permissions=True)
    return len(steps)


@frappe.whitelist(methods=["POST"])
def delete_process(process):
    require_unlocked("process")
    require_leader()
    frappe.delete_doc("Core Process", process, ignore_permissions=True)
    return True


@frappe.whitelist(methods=["POST"])
def set_process_status(process, status):
    require_unlocked("process")
    require_leader()
    frappe.db.set_value("Core Process", process, "status", status)
    return True


# ---------------- Messages ----------------
@frappe.whitelist(methods=["POST"])
def send_message(recipients, channel, template, body=None):
    me = require_leader()
    rec = [r for r in (frappe.parse_json(recipients) or []) if frappe.db.exists("Traction Member", r)]
    if not rec:
        frappe.throw("Choose who to send to.")
    if template == "custom" and not (body or "").strip():
        frappe.throw("Write a message.")
    return messaging.send(rec, channel, template, body, sent_by=me)
