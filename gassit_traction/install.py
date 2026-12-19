"""Install: roles, settings and the first Admin only.

Production starts empty on purpose. The team, seats, Accountability Chart, Rocks, Scorecard,
clean-up items, dates and the V/TO are all added and agreed in the app and in the sessions.
For a demo on staging, load sample data with gassit_traction.eos.sample.load.
Everything is idempotent so `bench migrate` can run it again safely."""
import frappe

ROLES = ("Traction Admin", "Traction Leader", "Traction Member")
FIRST_ADMIN = "Tolu"
SESSIONS = [("fd", "Focus Day"), ("v5", "Vision Building Day 1"), ("v6", "Vision Building Day 2")]


def after_install():
    seed()


def after_migrate():
    seed()


def seed():
    for r in ROLES:
        if not frappe.db.exists("Role", r):
            frappe.get_doc({"doctype": "Role", "role_name": r, "desk_access": 0}).insert(ignore_permissions=True)

    if not frappe.db.count("Traction Member"):
        frappe.get_doc({"doctype": "Traction Member", "member_name": FIRST_ADMIN, "member_role": "Admin",
                        "status": "Invited"}).insert(ignore_permissions=True)

    # Session shells only: the Visionary or Integrator proposes the dates in the app.
    for key, kind in SESSIONS:
        if not frappe.db.exists("EOS Session", key):
            frappe.get_doc({"doctype": "EOS Session", "session_key": key, "session_type": kind,
                            "status": "Polling"}).insert(ignore_permissions=True)

    s = frappe.get_single("Traction Settings")
    if not s.quarter_start:
        # Rocks run from 1 January 2027 (decided by Tolu). Editable in Settings.
        s.quarter, s.quarter_start, s.quarter_end = "2027-Q1", "2027-01-01", "2027-03-31"
        s.claude_model = s.claude_model or "claude-sonnet-5-5"
        s.whatsapp_template_language = s.whatsapp_template_language or "en"
        s.save(ignore_permissions=True)

    frappe.db.commit()
