"""Where we are: the six EOS components and the app's steps, measured from what is in the app, plus the
decisions, conflicts and next steps the leadership team keeps by hand (Admin edits them)."""
import json

import frappe
from frappe.utils import add_days, getdate, now_datetime, today

from gassit_traction.eos.common import current_member, current_step, is_admin, is_board, is_leader

NOTES_KEY = "gw_status_notes"
STEPS = ["Onboard the team", "Who does what", "90-day priorities", "Meeting rhythm", "Weekly numbers",
         "Vision Day 1", "Vision Day 2", "Quarterly review", "Roll-out to staff"]
VTO_FIELDS = ["core_values", "purpose", "niche", "ten_year_target", "target_market", "unique_1", "unique_2", "unique_3",
              "proven_process", "guarantee", "y3_date", "y3_measurables", "y3_looks_like", "y1_date", "y1_measurables", "y1_goals"]


def _require():
    me = current_member()
    if not (is_leader(me) or is_board(me)):
        frappe.throw("For the leadership team and board.", frappe.PermissionError)
    return me


def _state(done, started):
    return "Done" if done else "In progress" if started else "Not started"


@frappe.whitelist()
def overview():
    me = _require()
    s = frappe.get_single("Traction Settings")
    step = current_step()
    q = s.quarter
    signed = {int(x.step): str(x.signed_on)[:10] for x in frappe.get_all("EOS Step Signoff", fields=["step", "signed_on"])}
    v = frappe.get_single("VTO")
    vto_filled = sum(1 for f in VTO_FIELDS if v.get(f))
    vdays = {x.name: x for x in frappe.get_all("EOS Session", fields=["name", "held", "session_date", "status"])}
    seats = frappe.get_all("Accountability Seat", fields=["seat_name", "person", "role_1", "gwc_get", "gwc_want", "gwc_capacity"])
    seats_named = sum(1 for x in seats if x.person)
    gwc = sum(1 for x in seats if x.person and x.gwc_get and x.gwc_want and x.gwc_capacity)
    rocks = frappe.get_all("Rock", filters={"quarter": q}, fields=["rock_type", "status", "owner_member"])
    company_rocks = [r for r in rocks if r.rock_type == "Company"]
    meas = frappe.get_all("Scorecard Measurable", filters={"active": 1}, fields=["name", "owner_member"])
    recent = add_days(getdate(today()), -14)
    meas_live = sum(1 for m in meas if frappe.db.exists("Scorecard Entry", {"measurable": m.name, "week_start": [">=", recent]}))
    issues_open = frappe.db.count("EOS Issue", {"status": "Open"})
    issues_solved = frappe.db.count("EOS Issue", {"status": "Solved"})
    todos = frappe.get_all("EOS Todo", fields=["status", "due_date"])
    todo_done = sum(1 for t in todos if t.status == "Done")
    todo_late = sum(1 for t in todos if t.status == "Open" and t.due_date and getdate(t.due_date) < getdate(today()))
    l10_set = bool(s.l10_day and s.l10_time)
    l10_held = frappe.db.count("L10 Meeting", {"status": "Closed", "practice_run": 0})
    procs = frappe.get_all("Core Process", fields=["status"])
    procs_doc = sum(1 for p in procs if p.status != "Not documented")

    v_done = bool(vdays.get("v5") and vdays["v5"].held and vdays.get("v6") and vdays["v6"].held)
    components = [
        {"key": "vision", "name": "Vision", "tools": "Vision and plan (the 8 questions)",
         "state": "Done" if v_done else "Drafted" if vto_filled else "Not started",
         "now": f"{vto_filled} of {len(VTO_FIELDS)} parts of the Vision and plan filled in" + ("; agreed on the Vision Days" if v_done else ", as a draft (not yet agreed by the team)"),
         "gap": None if v_done else "Agree it on Vision Days 1 and 2" + ("" if any(vdays.get(k) and vdays[k].session_date for k in ("v5", "v6")) else " (not yet dated)")},
        {"key": "people", "name": "People", "tools": "Who does what; right person, right seat",
         "state": _state(1 in signed, bool(seats)),
         "now": f"{len(seats)} seats in the app, {seats_named} with a name" + (f", {gwc} checked for gets it, wants it, has the capacity" if seats_named else ""),
         "gap": None if 1 in signed else ("Enter the agreed seats in Who does what and sign off step 1" if not seats else "Name every seat and sign off step 1")},
        {"key": "data", "name": "Data", "tools": "Weekly numbers; everyone has a number",
         "state": _state(len(meas) >= 5 and meas_live >= len(meas) * 0.8, bool(meas)),
         "now": f"{len(meas)} weekly numbers set, {meas_live} entered in the last 2 weeks",
         "gap": None if len(meas) >= 5 and meas_live >= len(meas) * 0.8 else ("Put 5 to 15 numbers on the scorecard, each with one owner" if len(meas) < 5 else "Enter every number each week")},
        {"key": "issues", "name": "Issues", "tools": "Problems list; identify, discuss, solve",
         "state": _state(False, issues_solved > 0) if issues_solved else ("Listed" if issues_open else "Not started"),
         "now": f"{issues_open} open, {issues_solved} solved",
         "gap": "Solve the top 3 every week in the weekly meeting" if issues_open else None},
        {"key": "process", "name": "Process", "tools": "Core processes documented and followed by all",
         "state": _state(procs and all(p.status == "Followed by all" for p in procs), bool(procs)),
         "now": f"{len(procs)} core processes named, {procs_doc} documented" if procs else "Not started",
         "gap": "Comes after the Vision Days (step 8)" if not procs else None},
        {"key": "traction", "name": "Traction", "tools": "90-day priorities; weekly meeting; 7-day actions",
         "state": _state(3 <= len(company_rocks) <= 7 and l10_held > 0, bool(rocks) or l10_set or bool(todos)),
         "now": f"{len(company_rocks)} company priorities for {q}; weekly meeting {'set for ' + s.l10_day + ' ' + str(s.l10_time)[:5] if l10_set else 'not set up'}; "
                f"{l10_held} weekly meetings held; {todo_done} of {len(todos)} actions done" + (f", {todo_late} overdue" if todo_late else ""),
         "gap": "; ".join(x for x in [
             None if 3 <= len(company_rocks) <= 7 else f"Set 3 to 7 company priorities for {q}",
             None if l10_set else "Set the weekly meeting day and time",
             None if l10_held else "Hold the first weekly meeting"] if x) or None},
    ]

    checks = {0: True, 1: bool(seats_named), 2: 3 <= len(company_rocks) <= 7, 3: l10_set, 4: len(meas) >= 5,
              5: bool(vdays.get("v5") and vdays["v5"].held), 6: bool(vdays.get("v6") and vdays["v6"].held),
              7: bool(s.quarterly_session_held), 8: False}
    journey = [{"n": i, "name": n, "state": "Done" if i in signed or i < step else "Current" if i == step else "Ahead",
                "signed": signed.get(i), "ready": checks.get(i)} for i, n in enumerate(STEPS)]

    from gassit_traction.api.voice import can_see
    meetings = []
    for r in frappe.get_all("Gassit Recording", filters={"kind": "Meeting", "status": "Done"},
                            fields=["name", "title", "target", "creation", "duration", "notes"], order_by="creation desc", limit=30):
        if not can_see(r.target, r.name, me):
            continue
        n = json.loads(r.notes or "{}")
        meetings.append({"date": str(r.creation)[:10], "title": r.title, "minutes": round((r.duration or 0) / 60),
                         "summary": n.get("summary"), "recorded": True})
    notes = json.loads(frappe.db.get_default(NOTES_KEY) or "{}")
    for m in notes.get("meetings", []):  # meetings held outside the app, kept by hand
        meetings.append(dict(m, recorded=False))
    meetings.sort(key=lambda x: x["date"], reverse=True)

    # In the order EOS works through them: seats, priorities, meeting, numbers, problems, then vision
    gaps = [x for x in [
        None if 1 in signed else components[1]["gap"],
        None if 3 <= len(company_rocks) <= 7 else f"Set 3 to 7 company priorities for {q}, each with one owner",
        None if l10_set else "Set the weekly meeting day, time and facilitator",
        None if l10_held else "Hold the first weekly meeting",
        components[2]["gap"],
        components[3]["gap"] if issues_open and not issues_solved else None,
        components[0]["gap"]] if x]
    return {"step": step, "step_name": STEPS[step] if step < len(STEPS) else "", "of": 8, "quarter": q,
            "components": components, "journey": journey, "meetings": meetings, "gaps": gaps,
            "notes": notes, "can_edit": is_admin(me), "as_of": str(now_datetime())[:16]}


@frappe.whitelist(methods=["POST"])
def save_notes(notes):
    me = current_member()
    if not is_admin(me):
        frappe.throw("Only the Admin edits this.", frappe.PermissionError)
    n = frappe.parse_json(notes)
    if not isinstance(n, dict):
        frappe.throw("Bad notes.")
    n["updated"] = {"by": me, "at": str(now_datetime())[:16]}
    frappe.db.set_default(NOTES_KEY, json.dumps(n))
    return True
