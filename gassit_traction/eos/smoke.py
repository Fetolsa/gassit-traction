"""End-to-end smoke test: walks the EOS journey from step 0 to 8 through the real APIs,
then rolls everything back. Nothing is sent: messaging and Claude are stubbed.

    bench --site <staging-site> execute gassit_traction.eos.smoke.run
"""
import frappe
from frappe.utils import add_days, today

from gassit_traction.eos import messaging


def _as(member):
    user = frappe.db.get_value("Traction Member", member, "user")
    frappe.set_user(user)


def _sign():
    from gassit_traction.api.state import sign_off
    frappe.set_user("Administrator")
    st = sign_off()
    return st["step"]


def run():
    sent = []
    orig_send = messaging.send
    frappe.flags.gw_activity_log = []
    frappe.flags.gw_nudge_log = []
    messaging.send = lambda members, channel, template="custom", body=None, **kw: sent.append((tuple(members), channel, template)) or "stub"
    orig_email = messaging.send_email
    messaging.send_email = lambda st_, to, subject, text, extra=None, attachments=None: sent.append(((to,), "Email", subject)) or "stub"
    import gassit_traction.api.sessions as sessions
    orig_syn = sessions.synthesise
    sessions.synthesise = lambda key: {
        "agree": [{"area": "Proven process", "text": "All five agree."}],
        "differ": [{"area": "Target market", "question": "60/40 which way?", "views": [{"who": "Tolu", "view": "60% B2B"}]}],
        "draft": ({"ceiling": ["Cash tied up in receivables"], "issues": ["Receivables are overstated", "No NMDPRA licence yet"],
                   "roles": ["No owner per department"], "numbers": ["Tonnes sold"], "q1": ["Licence stage 1"]} if key == "fd" else
                  {"cv": ["Safety first", "Integrity", "Customer first"], "purpose": "Clean gas", "niche": "Last-mile LPG", "t10": "100,000 t a year",
                   "tm": "", "u3": ["Plant", "Hubs", "Platform"], "pp": "Source, Fill, Dispatch, Deliver, Reorder", "guar": ""} if key == "v5" else
                  {"y3": {"date": "2030", "rev": "", "profit": "", "meas": "25,000 t a year", "look": ["3 plants", "10 hubs", "60% B2B"]},
                   "y1": {"date": "31 Dec 2027", "rev": "", "profit": "", "meas": "500 t a month", "goals": ["Licence", "Quokit hubs", "Lekki hubs"]}, "lti": ["HR"]}),
    }
    log = []
    try:
        from gassit_traction.api import state, team, tools
        from gassit_traction.eos.common import current_step, leaders
        from gassit_traction.eos.gates import gates
        frappe.set_user("Administrator")
        from gassit_traction.eos import sample
        sample.load(commit=False)
        L = leaders()
        log.append(f"leaders: {L}")

        # Step 0: onboard everyone (details), invite leaders (creates users), they sign in, Focus Day poll
        for i, p in enumerate(frappe.get_all("Traction Member", fields=["name", "member_role"])):
            frappe.db.set_value("Traction Member", p.name, {"whatsapp": f"+234 800 000 {1000 + i}",
                                "email": f"smoke{i}@example.com" if p.member_role != "Member" else None})
        for m in L:
            team.invite(m)
        # The Admin, signed in as their own (non-System Manager) user, adds someone: roles must save
        _as("Tolu"); team.save_member("Smoke Newcomer", "", "Board", "Gassit Corporate", None, "newcomer@example.com", "+234 800 999 0000", send_invite=0)
        log.append(f"added by Tolu's own user: {frappe.db.get_value('Traction Member', 'Smoke Newcomer', 'user')} as {frappe.session.user}")
        for m in L:
            _as(m); state.get_state()
            team.tour_done(commit=1)  # the welcome tour ends with "I'm in"
        # Two dates, each with a time window; anything else is refused
        _as("Tolu")
        for bad in ([{"date": "2026-12-29"}], [{"date": "2026-12-29", "start": "15:00", "end": "10:00"}, {"date": "2026-12-30"}]):
            try:
                sessions.set_options("fd", frappe.as_json(bad)); log.append("WRONG: bad options accepted")
            except frappe.ValidationError:
                frappe.clear_messages()
        sessions.set_options("fd", frappe.as_json([{"date": "2026-12-29", "start": "10:00", "end": "15:00"}, {"date": "2026-12-30", "start": "09:00", "end": "14:00"}]))
        for m in L:
            _as(m)
            for o in ["2026-12-29", "2026-12-30"]:
                sessions.vote("fd", o, "Works" if o == "2026-12-29" else "Could")
        _as("Tolu"); sessions.confirm_date("fd", "2026-12-29")
        _fd = frappe.get_doc("EOS Session", "fd")
        log.append(f"fd booked window: {_fd.session_date} {_fd.start_time}-{_fd.end_time}")
        assert (_fd.start_time, _fd.end_time) == ("10:00", "15:00"), "window not carried to the booking"
        log.append(f"calendar invites emailed: {sum(1 for x in sent if x[1] == 'Email' and 'Focus Day' in str(x[2]))}")
        # Facilitator: everyone but Tolu votes; force a tie, then the tied pair is agreed and confirmed
        P = sessions.facilitator_people()
        picks = {P[0]: P[1], P[1]: P[2], P[2]: P[1], P[3]: P[2]} if len(P) >= 4 else {m: P[0] for m in P}
        log.append(f"step 0 gates before facilitator: {[ok for _, ok in gates(0)]}")
        for m, c in picks.items():
            _as(m); st_ = sessions.facilitator_vote("fd", c)
        log.append(f"facilitator vote: tally {st_['tally']}, tied {st_['tied']}")
        if st_["tied"]:
            _as(P[0]); sessions.facilitator_agree("fd", candidate=st_["tied"][0])
            for m in P[1:]:
                _as(m); st_ = sessions.facilitator_agree("fd", confirm=1)
        log.append(f"facilitator: {frappe.db.get_value('EOS Session', 'fd', 'facilitator')}")
        # Focus Day preparation: private input, then brought together; issues seed the Leadership list
        from gassit_traction.eos.claude import QUESTIONS
        for m in L:
            _as(m); sessions.save_input("fd", frappe.as_json({k: f"{m} prep {k}" for k, _ in QUESTIONS["fd"]}), 1)
        _as("Tolu"); sessions.bring_together("fd")
        log.append(f"Focus Day issues seeded: {frappe.db.count('EOS Issue', {'source': 'Focus Day'})}")
        log.append(f"step 0 gates: {[ok for _, ok in gates(0)]}"); log.append(f"-> {_sign()}")

        # Step 1: structure, agree, names, GWC, questions
        _as("Tolu")
        for s in frappe.get_all("Accountability Seat", fields=["name", "seat_name", "role_5"]):
            if not s.role_5:
                tools.save_seat(s.seat_name, frappe.as_json(["LMA", "P&L", "Obstacles", "Projects", "Bokku"]), s.name)
        tools.agree_structure()
        who = {"Visionary": "Tolu", "Integrator": "Lami", "Sales and Marketing": "Austyne", "Operations": "Lami", "Finance": "Deolu"}
        for s in frappe.get_all("Accountability Seat", fields=["name", "seat_name"]):
            tools.assign_person(s.name, who.get(s.seat_name, "Uma"))
        for p in set(who.values()):
            for k in "gwc":
                tools.set_gwc(p, k, "No" if (p == "Lami" and k == "c") else "Yes")
        tools.log_gwc_issue("Lami")
        for k in ("structure", "seats", "time"):
            tools.set_ac_question(k, 1)
        log.append(f"step 1 gates: {[ok for _, ok in gates(1)]}"); log.append(f"-> {_sign()}")

        # Step 2: Rocks
        _as("Tolu")
        for t, o in [("NMDPRA Stage 1 report issued", "Uma"), ("3 Quokit hubs taken over", "Lami"), ("Bokku 150 stores", "Lami"), ("Epe campus: 20 accounts", "Austyne")]:
            r = tools.add_rock(t, o, "Company", "2027-03-31", frappe.as_json([{"description": "First milestone", "due_date": "2027-01-29"}]))
        log.append(f"step 2 gates: {[ok for _, ok in gates(2)]}"); log.append(f"-> {_sign()}")

        # Step 3: L10 set-up and a practice L10
        tools.save_l10_settings(day="Monday", time="14:00", facilitator="Lami", ids=1)
        _as("Lami")
        mt = tools.start_meeting()
        tools.add_headline(mt, "Good news", "Focus Day done")
        iss = tools.add_issue("Driver app has no delivered time")
        tools.set_top_three(iss, 1)
        tools.solve_issue(iss, "Add delivered-time field", "Tolu", mt)
        tools.close_meeting(mt, frappe.as_json({m: 8 for m in L}), no_messages=1)
        log.append(f"step 3 gates: {[ok for _, ok in gates(3)]}"); log.append(f"-> {_sign()}")

        # Step 4: Scorecard
        _as("Tolu")
        dep = frappe.db.get_value("Data Cleanup Item", {"is_proof_check": 0}, "name")
        for t, o, src in [("Tonnes sold", "Lami", "Auto"), ("Businesses visited", "Austyne", "Manual"), ("Cash collected", "Deolu", "Manual"),
                          ("Bokku stores", "Lami", "Auto"), ("Truck trips", "Lami", "Manual")]:
            tools.add_measurable(t, o, "Count", 10, "At least", src, "Sum", None, frappe.as_json([dep] if src == "Auto" else []))
        log.append(f"step 4 gates: {[ok for _, ok in gates(4)]}"); log.append(f"-> {_sign()}")

        # Scorecard entry by owner, clean-up flow
        _as("Austyne")
        m = frappe.db.get_value("Scorecard Measurable", {"title": "Businesses visited"})
        tools.set_entry(m, add_days(today(), -7), 22)
        log.append(f"entry saved: {frappe.db.count('Scorecard Entry')}")

        # Steps 5 and 6: Vision Building
        for key, step in (("v5", 5), ("v6", 6)):
            for mm in L:
                _as(mm)
                opts = [str(o.option_date) for o in frappe.get_doc("EOS Session", key).options]
                for o in opts:
                    sessions.vote(key, o, "Works")
            _as("Tolu"); sessions.confirm_date(key, opts[0])
            q = [k for k, _ in __import__("gassit_traction.eos.claude", fromlist=["QUESTIONS"]).QUESTIONS[key]]
            for mm in L:
                _as(mm); sessions.save_input(key, frappe.as_json({k: f"{mm} answer {k}" for k in q}), 1)
            _as("Tolu"); sessions.bring_together(key)
            sessions.mark_held(key)
            if key == "v5":
                sessions.update_vto("target_market", "60% B2B, 40% resellers")
                sessions.update_vto("guarantee", "Delivered within 24 hours, or the next fill is discounted")
            else:
                for f in ("y3_revenue", "y3_profit", "y1_revenue", "y1_profit"):
                    sessions.update_vto(f, "From the model")
                sessions.update_vto("rocks_aligned", 1)
            for mm in L:
                _as(mm); sessions.confirm(key, "In")
            log.append(f"step {step} gates: {[ok for _, ok in gates(step)]}"); log.append(f"-> {_sign()}")

        # Step 7: 12 L10s, quarterly, People Analyzer
        _as("Lami")
        for _ in range(12):
            mt = tools.start_meeting()
            tools.close_meeting(mt, frappe.as_json({m: 9 for m in L}), no_messages=1)
        tools.mark_quarterly_held()
        cv = [x.strip() for x in (frappe.db.get_single_value("VTO", "core_values") or "").splitlines() if x.strip()]
        for mm in L:
            for c in cv:
                tools.set_people_rating(mm, c, "+")
        log.append(f"step 7 gates: {[ok for _, ok in gates(7)]}"); log.append(f"-> {_sign()}")
        log.append(f"held members now: {frappe.db.count('Traction Member', {'status': 'Held until roll-out'})}")

        # A staff member can now load state
        _as("Tolu"); team.invite("Josephine"); _as("Josephine")
        s = state.get_state()
        log.append(f"Josephine waiting: {s.get('waiting')} step {s['step']}")
        log.append(f"messages stubbed: {len(sent)}")
        log.append("RESULT: PASS" if current_step() == 8 else "RESULT: FAIL")
    except Exception:
        log.append(frappe.get_traceback())
        log.append("RESULT: ERROR")
    finally:
        messaging.send = orig_send
        acts = frappe.flags.gw_activity_log or []
        log.append(f"activity alerts for Tolu: {len(acts)}, e.g. {acts[:3]} ... {acts[-2:]}")
        assert any("for the first time" in a for a in acts) and any("I'm in" in a for a in acts), "activity alerts missing"
        frappe.flags.gw_activity_log = None
        frappe.flags.gw_nudge_log = None
        sessions.synthesise = orig_syn
        messaging.send_email = orig_email
        frappe.set_user("Administrator")
        frappe.db.rollback()
    print("\n".join(log))


def run_empty():
    """Production start: wipe EOS data inside a transaction, seed, and check the team can build
    everything from empty in the app. Rolls back; changes nothing."""
    log = []
    try:
        frappe.set_user("Administrator")
        for dt in ("Traction Member", "Accountability Seat", "Data Cleanup Item", "Core Process", "EOS Session",
                   "EOS Session Option", "EOS Session Vote", "EOS Session Confirmation"):
            frappe.db.delete(dt)  # rolled back at the end; child rows go too, so nothing points at removed people
        from gassit_traction.install import seed
        orig = frappe.db.commit
        frappe.db.commit = lambda: None
        try:
            seed()
        finally:
            frappe.db.commit = orig
        log.append(f"members after seed: {frappe.get_all('Traction Member', pluck='name')}")
        log.append(f"seats {frappe.db.count('Accountability Seat')}, clean-up {frappe.db.count('Data Cleanup Item')}, processes {frappe.db.count('Core Process')}")
        log.append(f"fd options: {len(frappe.get_doc('EOS Session', 'fd').options)}")
        from gassit_traction.api import sessions, tools
        sessions.set_options("fd", frappe.as_json([{"date": "2026-12-29", "start": "10:00", "end": "15:00"}, {"date": "2026-12-30", "start": "09:00", "end": "14:00"}]))
        log.append(f"fd options after proposing: {[str(o.option_date) for o in frappe.get_doc('EOS Session', 'fd').options]}")
        frappe.db.set_single_value("Traction Settings", "current_step", 1)
        tools.start_chart("eos")
        log.append(f"chart from EOS default: {frappe.get_all('Accountability Seat', fields=['seat_name', 'parent_seat'], order_by='sort_order')}")
        import base64
        from gassit_traction.api.state import session_docs
        pdf = base64.b64decode("JVBERi0xLjMKJeLjz9MKMSAwIG9iago8PAovUHJvZHVjZXIgKHB5cGRmKQo+PgplbmRvYmoKMiAwIG9iago8PAovVHlwZSAvUGFnZXMKL0NvdW50IDEKL0tpZHMgWyA0IDAgUiBdCj4+CmVuZG9iagozIDAgb2JqCjw8Ci9UeXBlIC9DYXRhbG9nCi9QYWdlcyAyIDAgUgo+PgplbmRvYmoKNCAwIG9iago8PAovVHlwZSAvUGFnZQovUmVzb3VyY2VzIDw8Cj4+Ci9NZWRpYUJveCBbIDAuMCAwLjAgMjAwIDIwMCBdCi9QYXJlbnQgMiAwIFIKPj4KZW5kb2JqCnhyZWYKMCA1CjAwMDAwMDAwMDAgNjU1MzUgZiAKMDAwMDAwMDAxNSAwMDAwMCBuIAowMDAwMDAwMDU0IDAwMDAwIG4gCjAwMDAwMDAxMTMgMDAwMDAgbiAKMDAwMDAwMDE2MiAwMDAwMCBuIAp0cmFpbGVyCjw8Ci9TaXplIDUKL1Jvb3QgMyAwIFIKL0luZm8gMSAwIFIKPj4Kc3RhcnR4cmVmCjI1NgolJUVPRgo=")  # a one-page blank PDF
        before = len(session_docs("fd"))
        fid = sessions.add_document("fd", "smoke test.pdf", "data:application/pdf;base64," + base64.b64encode(pdf).decode())
        docs = session_docs("fd")
        sessions.document(fid)
        got = frappe.local.response.get("filecontent")
        sessions.remove_document(fid)
        log.append(f"session document: listed {len(docs)}, opened {got == pdf}, removed {not frappe.db.exists('File', fid)}")
        docs_ok = len(docs) == before + 1 and got == pdf and not frappe.db.exists("File", fid)
        ok = docs_ok and frappe.db.count("Traction Member") == 1 and not frappe.db.count("Data Cleanup Item") and not frappe.db.count("Core Process")
        log.append("RESULT: " + ("PASS" if ok else "FAIL"))
    except Exception as e:  # noqa: BLE001
        log.append(f"ERROR: {e!r}")
        import traceback
        log.append(traceback.format_exc())
    finally:
        frappe.db.rollback()
    print("\n".join(log))


def nudges():
    """Time-travel test of the nudge rules. Rolls back. bench --site <site> execute gassit_traction.eos.smoke.nudges"""
    from datetime import datetime, timedelta

    from gassit_traction.eos import nudge
    log = []
    real_now = nudge.now_datetime
    frappe.flags.gw_nudge_log, frappe.flags.gw_activity_log = [], []
    commit = frappe.db.commit
    frappe.db.commit = lambda *a, **k: None
    try:
        frappe.db.set_single_value("Traction Settings", "nudges_enabled", 1)
        m = frappe.get_doc({"doctype": "Traction Member", "member_name": "Nudge Test", "member_role": "Leader", "status": "Invited",
                            "email": "nudge.test@example.com", "whatsapp": "+234 800 000 4242", "time_zone": frappe.utils.get_system_timezone()}).insert(ignore_permissions=True)
        T0 = datetime(2027, 1, 5, 9, 0)
        def at(h):
            nudge.now_datetime = lambda: T0 + timedelta(hours=h)
            nudge._one(m.name, T0 + timedelta(hours=h))
            return [x for x in frappe.flags.gw_nudge_log if x[0] == m.name]
        assert nudge.pending(m.name)[0][0] == "signin", nudge.pending(m.name)
        log.append(f"0h: sent {len(at(0))} (first seen only)"); assert len(at(0)) == 0
        s1 = at(3); log.append(f"3h: {s1}"); assert len(s1) == 1
        assert len(at(4)) == 1, "nudged within 3 hours"
        s2 = at(6); log.append(f"6h: {s2[-1]}"); assert len(s2) == 2
        # Opened from the second nudge's link: that channel becomes the favourite
        tok = frappe.get_all("Gassit Nudge", filters={"member": m.name, "channel": ["!=", "Waiting"]}, fields=["token", "channel"], order_by="sent_on desc", limit=1)[0]
        nudge.mark_opened(tok.token)
        s3 = at(9); log.append(f"9h (after opening via {tok.channel}): {s3[-1]}"); assert s3[-1][1] == tok.channel
        n = len(at(12))  # 9 pm: still allowed
        log.append(f"9 pm: {n} sent so far"); assert n == len(s3) + 1, "no nudge at 9 pm"
        assert len(at(15)) == n, "nudged after 10 pm"   # midnight
        assert len(at(19)) == n, "nudged before 6 am"   # 4 am
        esc = [a for a in frappe.flags.gw_activity_log if "Nudge Test" in a]
        log.append(f"escalated before 24h: {len(esc)}"); assert not esc
        at(24)  # 09:00 next day
        esc = [a for a in frappe.flags.gw_activity_log if "Nudge Test" in a]
        log.append(f"24h alert: {esc}"); assert len(esc) == 1
        at(27); at(30); at(33); at(36); at(37)
        day2 = [x for x in frappe.flags.gw_nudge_log if x[0] == m.name][n:]
        log.append(f"day 2 nudges: {len(day2)} (cap {nudge.PER_DAY})"); assert len(day2) <= nudge.PER_DAY
        # Done: stops, and the nudges are marked as led to action
        frappe.db.set_value("Traction Member", m.name, "status", "Signed in")
        before = len(frappe.flags.gw_nudge_log)
        at(48)
        acted = frappe.db.count("Gassit Nudge", {"member": m.name, "acted_on": ["is", "set"]})
        log.append(f"after signing in: new nudges {len(frappe.flags.gw_nudge_log) - before}, rows marked done {acted}")
        # A leader who has signed in now has the tour to do, so the chase moves on to that
        log.append(f"next on their list: {[k for k, _ in nudge.pending(m.name)]}")
        log.append(f"report: {[(c['channel'], c['sent'], c['opened'], c['acted']) for c in nudge._report()['channels']]}")
        log.append("RESULT: PASS")
    except AssertionError as e:
        log.append(f"RESULT: FAIL {e}")
    finally:
        nudge.now_datetime = real_now
        frappe.flags.gw_nudge_log = frappe.flags.gw_activity_log = None
        frappe.db.commit = commit
        frappe.db.rollback()
    print("\n".join(log))
    return log
