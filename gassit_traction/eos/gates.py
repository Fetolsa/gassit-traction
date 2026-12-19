"""EOS step gates. Each step lists what must be true before it can be signed off.

The order follows Traction (chapter 10) and the EOS Process:
Set-up Day (Who does what, 90-day priorities, Meeting rhythm, Weekly numbers),
Vision Day 1 and Day 2, then the 90-day world.
"""
import frappe

from gassit_traction.eos.common import leaders, settings


def _lines(text):
    return [x.strip() for x in (text or "").splitlines() if x.strip()]


def _session(key):
    return frappe.db.get_value("EOS Session", key, ["name", "session_date", "status", "held", "synthesis", "facilitator"], as_dict=True)


def _session_gates(key):
    s = _session(key)
    L = leaders()
    if not s:
        return [("Session date agreed and invites sent", False), (f"All {len(L)} leaders submitted their input (0 of {len(L)})", False),
                ("Answers brought together and reading shared", False), ("Session held", False)]
    sub = frappe.db.count("EOS Session Input", {"session": key, "submitted": 1, "member": ["in", L or [""]]})
    return [
        ("Session date agreed and invites sent", bool(s.session_date) and s.status != "Polling"),
        (f"All {len(L)} leaders submitted their input ({sub} of {len(L)})", sub == len(L) and len(L) > 0),
        ("Answers brought together and reading shared", bool(s.synthesis)),
        ("Session held", bool(s.held)),
    ]


def _everyone_in(key):
    L = leaders()
    n = frappe.db.count("EOS Session Confirmation", {"parent": key, "parenttype": "EOS Session", "answer": "In", "member": ["in", L or [""]]})
    return (f"Everyone is in ({n} of {len(L)})", n == len(L) and len(L) > 0)


def gates(step: int):
    s = settings()
    L = leaders()

    if step == 0:
        import re
        people = frappe.get_all("Traction Member", filters={"status": ["!=", "Deactivated"]},
                                fields=["name", "seat", "whatsapp", "email", "member_role"])
        ok_wa = lambda w: bool(re.match(r"^\+\d[\d\s]{7,}$", w or ""))  # noqa: E731
        missing = [p.name for p in people if not (ok_wa(p.whatsapp) and (p.email or p.member_role == "Member"))]
        out = [(f"Everyone's details captured: WhatsApp for all, email for leaders and board ({len(people) - len(missing)} of {len(people)})"
                + (f"; missing: {', '.join(missing[:6])}" if missing else ""), not missing)]
        for m in L:
            st, committed = frappe.db.get_value("Traction Member", m, ["status", "committed"])
            out.append((f"{m} has signed in and said 'I'm in'", st not in ("Invited", "Held until roll-out") and bool(committed)))
        fd = _session("fd")
        out.append(("Set-up Day date agreed and calendar invites sent", bool(fd and fd.session_date and fd.status != "Polling")))
        out.append(("Set-up Day facilitator chosen by the leadership team" + (f": {fd.facilitator}" if fd and fd.facilitator else ""),
                    bool(fd and fd.facilitator)))
        return out

    if step == 1:
        seats = frappe.get_all("Accountability Seat", filters={"level": 1},
                               fields=["name", "seat_kind", "person", "role_1", "role_2", "role_3", "role_4", "role_5", "gwc_get", "gwc_want", "gwc_capacity"])
        front = [x for x in seats if x.seat_kind == "Function"]
        five = all(sum(1 for i in range(1, 6) if (x.get(f"role_{i}") or "").strip()) == 5 for x in seats) and bool(seats)
        named = [x for x in seats if x.person]
        people = sorted({x.person for x in named})

        def person_gwc(p):
            # GWC is per person; any seat holding the person carries it
            vals = {"g": set(), "w": set(), "c": set()}
            for x in named:
                if x.person == p:
                    vals["g"].add(x.gwc_get or ""); vals["w"].add(x.gwc_want or ""); vals["c"].add(x.gwc_capacity or "")
            return vals

        answered = bool(people) and all(all(v - {""} for v in person_gwc(p).values()) for p in people)
        no_people = [p for p in people if any("No" in v for v in person_gwc(p).values())]
        logged = all(frappe.db.exists("EOS Issue", {"source": "GWC", "about_member": p}) for p in no_people)
        return [
            (f"Front-line functions: 3 to 7 (now {len(front)})", 3 <= len(front) <= 7),
            ("Every function has 5 roles", five),
            ("Structure agreed before any names went in", bool(s.ac_structure_agreed)),
            ("Every role has one name", bool(s.ac_structure_agreed) and bool(seats) and all(x.person for x in seats)),
            ("gets it, wants it, has capacity answered for every person in a role", answered),
            ('Any "no" on gets it, wants it or capacity logged as an issue', logged),
            ("Is this the right structure for the next level?", bool(s.ac_q_structure)),
            ("Right people in the right roles?", bool(s.ac_q_seats)),
            ("Does everyone have the time to do their job well?", bool(s.ac_q_time)),
        ]

    if step == 2:
        rocks = frappe.get_all("Rock", filters={"quarter": s.quarter, "rock_type": "Company"}, fields=["owner_member", "due_date"])
        return [
            (f"3 to 7 company priorities for the next 90 days (now {len(rocks)})", 3 <= len(rocks) <= 7),
            ("Each company 90-day priority owned by one leader", bool(rocks) and all(r.owner_member in L for r in rocks)),
            ("Each 90-day priority has a due date", bool(rocks) and all(r.due_date for r in rocks)),
        ]

    if step == 3:
        held = frappe.db.count("L10 Meeting", {"status": "Closed"})
        return [
            ("Day and time fixed", bool(s.l10_day and s.l10_time)),
            ("Facilitator named", bool(s.l10_facilitator)),
            ("Leadership team walked through how we solve problems: spot, discuss, solve", bool(s.ids_walked_through)),
            (f"First weekly meeting held and rated, on the Set-up Day as a practice run ({held} held)", held >= 1),
        ]

    if step == 4:
        ms = frappe.get_all("Scorecard Measurable", filters={"active": 1}, fields=["owner_member", "goal", "source"])
        return [
            (f"5 to 15 weekly numbers (now {len(ms)})", 5 <= len(ms) <= 15),
            ("Each has one owner on the leadership team", bool(ms) and all(m.owner_member in L for m in ms)),
            ("Each has a weekly goal", bool(ms) and all(m.goal is not None for m in ms)),
            ("Each has a data source (auto or manual)", bool(ms) and all(m.source for m in ms)),
        ]

    if step == 5:
        v = frappe.get_cached_doc("VTO")
        cv = _lines(v.core_values)
        return _session_gates("v5") + [
            (f"3 to 7 core values (now {len(cv)})", 3 <= len(cv) <= 7),
            ("Core focus: purpose and niche", bool((v.purpose or "").strip() and (v.niche or "").strip())),
            ("10-year target", bool((v.ten_year_target or "").strip())),
            ("Target market", bool((v.target_market or "").strip())),
            ("3 uniques", all((v.get(f"unique_{i}") or "").strip() for i in (1, 2, 3))),
            ("Proven process", bool((v.proven_process or "").strip())),
            ("Guarantee", bool((v.guarantee or "").strip())),
            _everyone_in("v5"),
        ]

    if step == 6:
        v = frappe.get_cached_doc("VTO")
        y3 = all((v.get(k) or "").strip() for k in ("y3_date", "y3_revenue", "y3_profit", "y3_measurables"))
        y1 = all((v.get(k) or "").strip() for k in ("y1_date", "y1_revenue", "y1_profit", "y1_measurables"))
        look, goals = _lines(v.y3_looks_like), _lines(v.y1_goals)
        return _session_gates("v6") + [
            ("3-year picture: date, revenue, profit, numbers", y3),
            (f"3-year picture: what it looks like, 3 or more lines (now {len(look)})", len(look) >= 3),
            ("1-year plan: date, revenue, profit, numbers", y1),
            (f"1-year plan: 3 to 7 goals (now {len(goals)})", 3 <= len(goals) <= 7),
            ("90-day priorities checked against the 1-year plan", bool(v.rocks_aligned)),
            ("Long-term list of problems started", bool(_lines(v.long_term_issues))),
            _everyone_in("v6"),
        ]

    if step == 7:
        meetings = frappe.get_all("L10 Meeting", filters={"status": "Closed", "practice_run": 0}, pluck="average_rating")
        avg = (sum(meetings) / len(meetings)) if meetings else 0
        cv = _lines(frappe.db.get_single_value("VTO", "core_values"))
        done = 0
        for m in L:
            pa = frappe.db.get_value("People Analysis", {"member": m, "quarter": s.quarter}, "ratings")
            r = frappe.parse_json(pa) if pa else {}
            if cv and all(r.get(c) for c in cv):
                done += 1
        return [
            (f"Leadership weekly meetings held: 12 or more, about 3 months (now {len(meetings)})", len(meetings) >= 12),
            (f"Average meeting rating 8 or more (now {avg:.1f})" if meetings else "Average meeting rating 8 or more (none yet)", avg >= 8),
            ("Quarterly review held", bool(s.quarterly_session_held)),
            (f"Values check done for every leader ({done} of {len(L)})", done == len(L) and len(L) > 0),
        ]

    return []


def gates_ok(step: int) -> bool:
    g = gates(step)
    return bool(g) and all(ok for _, ok in g)
