"""One call loads everything the signed-in person may see; sign-off moves the journey on."""
import frappe
from frappe.utils import add_days, getdate, now_datetime, today

from gassit_traction.eos import messaging
from gassit_traction.eos.common import (STEPS, UNLOCK, current_member, current_step, integrator, is_admin,
                                        is_approver, is_board, is_leader, leaders, require_approver, settings, visionary)
from gassit_traction.eos.gates import gates, gates_ok
from gassit_traction.eos.scorecard import is_ready, week_start


def _lines(t):
    return [x.strip() for x in (t or "").splitlines() if x.strip()]


@frappe.whitelist()
def get_state():
    me = current_member()
    step = current_step()
    leader = is_leader(me)
    s = settings()
    mdoc = frappe.get_doc("Traction Member", me)
    if mdoc.status == "Invited":
        mdoc.db_set("status", "Signed in")
        from gassit_traction.eos import activity
        activity.tell(f"{me} signed in to The Gassit Way for the first time.", actor=me)

    out = {
        "me": {"name": me, "seat": mdoc.seat, "role": mdoc.member_role, "leader": leader, "admin": is_admin(me), "is_administrator": frappe.session.user == "Administrator",
               "approver": is_approver(me), "board": is_board(me), "status": mdoc.status,
               "tour_seen": int(mdoc.tour_seen or 0), "committed": int(mdoc.committed or 0), "email": mdoc.email, "time_zone": mdoc.get("time_zone"),
               "prefs": frappe.parse_json(mdoc.notification_prefs or "{}") or {}},
        "step": step,
        "steps": STEPS,
        "unlock": UNLOCK,
        "gates": [{"label": g, "ok": ok} for g, ok in gates(step)] if step < 8 else [],
        "gates_ok": gates_ok(step) if step < 8 else True,
        "leaders": leaders(),
        "today": today(),
        "vapid_public_key": s.vapid_public_key,
        "quarter": {"name": s.quarter, "start": s.quarter_start, "end": s.quarter_end},
        "visionary": visionary(),
        "integrator": integrator(),
    }
    if not leader and not is_board(me) and step < 8:
        out["waiting"] = True
        return out

    out["team"] = frappe.get_all(
        "Traction Member",
        fields=["name", "seat", "member_role", "entity", "reports_to", "status", "committed"] + (["email", "whatsapp"] if leader or is_board(me) else []),
        order_by="creation asc")

    if step >= 1:
        out["seats"] = frappe.get_all("Accountability Seat", fields=["name", "seat_name", "seat_kind", "parent_seat", "level", "sort_order",
                                       "role_1", "role_2", "role_3", "role_4", "role_5", "person", "gwc_get", "gwc_want", "gwc_capacity"],
                                      order_by="level asc, sort_order asc, creation asc")
        out["ac"] = {"agreed": s.ac_structure_agreed, "q": [s.ac_q_structure, s.ac_q_seats, s.ac_q_time]}

    if step >= 1:
        out["issues"] = frappe.get_all("EOS Issue", fields=["name", "title", "owner_member", "raised_by", "source", "top_three", "status", "list_type", "about_member"],
                                       order_by="top_three desc, creation asc")

    if step >= 2:
        rocks = frappe.get_all("Rock", filters={"quarter": s.quarter},
                               fields=["name", "title", "owner_member", "rock_type", "due_date", "status", "raised_as_issue"],
                               order_by="rock_type asc, creation asc")
        for r in rocks:
            r["milestones"] = frappe.get_all("Rock Milestone", filters={"parent": r.name, "parenttype": "Rock"},
                                             fields=["name", "description", "due_date", "done"], order_by="idx asc")
        out["rocks"] = rocks if leader else [r for r in rocks if r.rock_type == "Company" or r.owner_member == me]

    if step >= 3:
        out["l10"] = {"day": s.l10_day, "time": s.l10_time, "facilitator": s.l10_facilitator, "ids": s.ids_walked_through,
                      "quarterly_held": s.quarterly_session_held}
        open_m = frappe.get_all("L10 Meeting", filters={"status": "Open"}, pluck="name", order_by="creation desc", limit=1)
        out["meeting"] = _meeting(open_m[0]) if open_m else None
        closed = frappe.get_all("L10 Meeting", filters={"status": "Closed"}, fields=["name", "meeting_date", "average_rating", "practice_run"], order_by="meeting_date desc")
        out["meetings_held"] = closed

    # Meeting notes drafted from a recording, with items nobody has added or dismissed yet
    if leader:
        import json as _json
        waiting = []
        from gassit_traction.api.voice import can_see as _cs
        for r in frappe.get_all("Gassit Recording", filters={"kind": "Meeting", "status": "Done", "creation": [">", frappe.utils.add_days(frappe.utils.now_datetime(), -14)]},
                                fields=["name", "title", "target", "notes", "accepted"]):
            if not _cs(r.target, r.name, mdoc.name):
                continue
            n = _json.loads(r.notes or "{}"); acc = set(_json.loads(r.accepted or "[]"))
            ids = [i["id"] for k in ("todos", "issues", "headlines") for i in (n.get(k) or [])]
            if any(i not in acc for i in ids):
                waiting.append({"name": r.name, "title": r.title, "target": r.target})
        out["notes_waiting"] = waiting
        # What meetings leave behind for this person: approvals, notes to check, overdue 7-day actions (same list the nudges chase)
        try:
            from gassit_traction.eos import nudge as _n
            me_ = out.get("me", {}).get("name")
            out["after_part"] = [{"key": a[0], "t": a[1][0].upper() + a[1][1:], "why": _n.WHY.get(a[0].split(":")[0], "")}
                                 for a in _n.pending_full(me_) if a[0].split(":")[0] in ("time", "notes", "todo", "review")] if me_ else []
        except Exception:  # noqa: BLE001
            out["after_part"] = []

    out["date_quorum"] = __import__("gassit_traction.api.sessions", fromlist=["quorum"]).quorum()

    # 7-day actions show from the start, so actions from the Leadership room are tracked before the weekly meeting opens
    out["todos"] = frappe.get_all("EOS Todo", fields=["name", "title", "owner_member", "due_date", "status", "from_meeting"], order_by="due_date asc")

    if step >= 4:
        out["measurables"] = _measurables()
        out["cleanup"] = frappe.get_all("Data Cleanup Item", fields=["name", "title", "owner_member", "done_by", "verifier", "due_date", "status", "is_proof_check"],
                                        order_by="due_date asc")

    if step >= 5:
        v = frappe.get_single("VTO")
        out["vto"] = {k: v.get(k) for k in ("core_values", "purpose", "niche", "ten_year_target", "target_market", "unique_1", "unique_2", "unique_3",
                                             "proven_process", "guarantee", "y3_date", "y3_revenue", "y3_profit", "y3_measurables", "y3_looks_like",
                                             "y1_date", "y1_revenue", "y1_profit", "y1_measurables", "y1_goals", "rocks_aligned", "long_term_issues")}
    if step >= 6:
        out["people"] = frappe.get_all("People Analysis", filters={"quarter": s.quarter}, fields=["name", "member", "ratings", "result"])
    if step >= 8:
        out["processes"] = frappe.get_all("Core Process", fields=["name", "title", "owner_member", "status"], order_by="sort_order asc")

    out["sessions"] = [_session(k, me) for k in frappe.get_all("EOS Session", pluck="name", order_by="creation asc")]
    msg_filters = {} if leader else {"recipients": ["like", f"%{me}%"]}
    out["messages"] = frappe.get_all("Traction Message", filters=msg_filters,
                                     fields=["name", "recipients", "channel", "template", "body", "sent_count", "delivered_count", "read_count", "failed_count", "creation"],
                                     order_by="creation desc", limit=50)
    out["templates"] = {k: v[1] for k, v in messaging.TEMPLATES.items()}
    out["signoffs"] = frappe.get_all("EOS Step Signoff", fields=["step", "step_title", "signed_by", "signed_on"], order_by="step asc")
    return out


def _meeting(name):
    m = frappe.get_doc("L10 Meeting", name)
    return {"name": m.name, "date": m.meeting_date, "practice": m.practice_run, "segment": m.current_segment or 0,
            "seconds": frappe.parse_json(m.segment_seconds or "[]") or [0] * 7,
            "headlines": [{"kind": h.kind, "text": h.text, "by": h.by_member} for h in m.headlines],
            "ratings": {r.member: r.rating for r in m.ratings}}


def _measurables():
    ms = frappe.get_all("Scorecard Measurable", filters={"active": 1},
                        fields=["name", "title", "owner_member", "unit", "goal", "goal_type", "source", "aggregate", "sort_order"],
                        order_by="sort_order asc, creation asc")
    start = add_days(week_start(), -7 * 13)
    for m in ms:
        m["depends_on"] = frappe.get_all("Measurable Dependency", filters={"parent": m.name, "parenttype": "Scorecard Measurable"}, pluck="cleanup_item")
        m["ready"] = is_ready(m.name)
        m["entries"] = frappe.get_all("Scorecard Entry", filters={"measurable": m.name, "week_start": [">=", start]},
                                      fields=["week_start", "value", "entry_source", "override_reason"], order_by="week_start asc")
    return ms


def session_docs(key):
    return [{"name": f.name, "file_name": f.file_name, "size": f.file_size, "added": f.creation}
            for f in frappe.get_all("File", filters={"attached_to_doctype": "EOS Session", "attached_to_name": key},
                                    fields=["name", "file_name", "file_size", "creation"], order_by="creation asc")]


def _session(key, me):
    from gassit_traction.eos.common import session_label
    from gassit_traction.api.sessions import facilitator_state
    from gassit_traction.eos.claude import QUESTIONS
    s = frappe.get_doc("EOS Session", key)
    L = leaders()
    inputs = {i.member: i for i in frappe.get_all("EOS Session Input", filters={"session": key}, fields=["member", "answers", "submitted"])}
    submitted = [m for m in L if inputs.get(m) and inputs[m].submitted]
    all_in = len(submitted) == len(L) and len(L) > 0
    return {
        "key": key, "type": session_label(s.session_type), "status": s.status, "date": s.session_date, "input_due": s.input_due,
        "preread_date": s.preread_date, "held": s.held,
        "options": [o.option_date for o in s.options],
        "windows": {str(o.option_date): [o.start_time or "09:00", o.end_time or "17:00"] for o in s.options},
        "window": list(__import__("gassit_traction.api.sessions", fromlist=["window"]).window(s)),
        "docs": session_docs(key),
        "votes": [{"member": v.member, "date": v.option_date, "answer": v.answer} for v in s.votes],
        "submitted": submitted,
        "my_input": frappe.parse_json(inputs[me].answers) if inputs.get(me) and inputs[me].answers else {},
        "my_submitted": bool(inputs.get(me) and inputs[me].submitted),
        # Private until everyone has submitted, so nobody anchors on anyone else
        "all_inputs": {m: frappe.parse_json(inputs[m].answers or "{}") for m in submitted} if all_in else None,
        "synthesis": frappe.parse_json(s.synthesis) if s.synthesis else None,
        "synthesis_source": s.synthesis_source,
        "confirmations": {c.member: c.answer for c in s.confirmations},
        "facilitator": facilitator_state(s, me) if key == "fd" else None,
        "questions": [{"key": k, "label": lbl} for k, lbl in QUESTIONS.get(key, [])],
        "invites_sent": s.invites_sent,
    }


@frappe.whitelist(methods=["POST"])
def sign_off():
    me = require_approver()
    step = current_step()
    if step >= 8:
        frappe.throw("All steps are signed off.")
    if not gates_ok(step):
        frappe.throw("Every item must be ticked before sign-off.")
    frappe.get_doc({"doctype": "EOS Step Signoff", "step": step, "step_title": STEPS[step]["title"], "signed_by": me,
                    "signed_on": now_datetime(), "gates": frappe.as_json([{"label": g, "ok": ok} for g, ok in gates(step)])}).insert(ignore_permissions=True)
    frappe.db.set_single_value("Traction Settings", "current_step", step + 1)
    if step == 1:
        # Lock in the Visionary and Integrator from the agreed chart
        frappe.db.set_single_value("Traction Settings", "visionary", frappe.db.get_value("Accountability Seat", {"seat_kind": "Visionary"}, "person"))
        frappe.db.set_single_value("Traction Settings", "integrator", frappe.db.get_value("Accountability Seat", {"seat_kind": "Integrator"}, "person"))
        held = {}
        for x in frappe.get_all("Accountability Seat", filters={"person": ["is", "set"]}, fields=["person", "seat_name"], order_by="sort_order"):
            held.setdefault(x.person, []).append(x.seat_name)
        for person, seats in held.items():
            frappe.db.set_value("Traction Member", person, "seat", " and ".join(seats))
    if step == 7:
        # Roll-out: invite everyone held back
        from gassit_traction.api.team import _ensure_user
        held = frappe.get_all("Traction Member", filters={"status": "Held until roll-out"}, pluck="name")
        for m in held:
            frappe.db.set_value("Traction Member", m, "status", "Invited")
            _ensure_user(m)
        messaging.send(held, "WhatsApp and email", "invite", sent_by=me)
    messaging.send(leaders(), "WhatsApp", "eos_step", sent_by=me)
    from gassit_traction.eos import activity
    activity.tell(f"{me} signed off step {step}: {STEPS[step]['title']}. Next: {STEPS[step + 1]['title']}.", actor=me)
    frappe.clear_cache(doctype="Traction Settings")
    return get_state()
