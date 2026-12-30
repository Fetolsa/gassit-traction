"""Shared helpers: who is calling, what they may do, and the EOS step definitions."""
import frappe
from frappe import _

STEPS = [
    {"title": "Onboard the team", "phase": "Getting started", "tool": "team"},
    {"title": "Who does what", "phase": "Set-up Day", "tool": "ac"},
    {"title": "90-day priorities", "phase": "Set-up Day", "tool": "rocks"},
    {"title": "Our meeting rhythm", "phase": "Set-up Day", "tool": "l10"},
    {"title": "Weekly numbers", "phase": "Set-up Day", "tool": "scorecard"},
    {"title": "Vision Day 1", "phase": "About 30 days later", "tool": "vto"},
    {"title": "Vision Day 2", "phase": "About 30 days later", "tool": "vto"},
    {"title": "Running The Gassit Way", "phase": "Every 90 days", "tool": "l10"},
    {"title": "How we do things, and a number for everyone", "phase": "Next 6 to 12 months", "tool": "process"},
]

# Plain names for the sessions (the stored session types keep the EOS names)
SESSION_NAMES = {"Focus Day": "Set-up Day", "Vision Building Day 1": "Vision Day 1", "Vision Building Day 2": "Vision Day 2",
                 "Quarterly": "Quarterly review", "Annual": "Annual planning"}


def resolve_target(target):
    """The weekly meeting has one record per week: a call or recording started from the Meetings card ("l10:weekly")
    belongs to this week's open weekly meeting, so its notes land in that meeting's summary."""
    if target == "l10:weekly":
        m = frappe.get_all("L10 Meeting", filters={"status": "Open"}, pluck="name", order_by="creation desc", limit=1) \
            or frappe.get_all("L10 Meeting", filters={"meeting_date": frappe.utils.today()}, pluck="name", limit=1)
        if m:
            return f"l10:{m[0]}"
    return target


def session_label(session_type):
    return SESSION_NAMES.get(session_type, session_type)


# The step at which each tool opens. Tools for later steps are locked.
UNLOCK = {
    "home": 0, "status": 0, "journey": 0, "team": 0, "messages": 0,
    "ac": 1, "rocks": 1, "l10": 3, "quarter": 3, "issues": 0, "todos": 0, "calendar": 3,
    "scorecard": 4, "vto": 5, "people": 6, "process": 8, "settings": 0,
}

LEADER_ROLES = ("Leader", "Admin")


def settings():
    return frappe.get_cached_doc("Traction Settings")


def current_step() -> int:
    return int(frappe.db.get_single_value("Traction Settings", "current_step") or 0)


def current_member(required=True):
    """The Traction Member linked to the logged-in user."""
    name = frappe.db.get_value("Traction Member", {"user": frappe.session.user}, "name")
    if not name and frappe.session.user == "Administrator":
        name = frappe.db.get_value("Traction Member", {"member_role": "Admin"}, "name")
    if not name and required:
        frappe.throw(_("Your user is not linked to a Gassit Way member."), frappe.PermissionError)
    return name


def member_role(member: str) -> str:
    return frappe.db.get_value("Traction Member", member, "member_role") or "Member"


def is_leader(member=None) -> bool:
    member = member or current_member(required=False)
    return bool(member) and member_role(member) in LEADER_ROLES


def is_board(member=None) -> bool:
    member = member or current_member(required=False)
    return bool(member) and member_role(member) == "Board"


def is_admin(member=None) -> bool:
    member = member or current_member(required=False)
    return bool(member) and member_role(member) == "Admin"


def leaders():
    return frappe.get_all(
        "Traction Member",
        filters={"member_role": ["in", LEADER_ROLES], "status": ["!=", "Deactivated"]},
        pluck="name", order_by="creation asc",
    )


def active_members():
    return frappe.get_all(
        "Traction Member",
        filters={"status": ["not in", ["Held until roll-out", "Deactivated"]]},
        pluck="name", order_by="creation asc",
    )


def integrator():
    s = settings()
    if s.integrator:
        return s.integrator
    return frappe.db.get_value("Accountability Seat", {"seat_kind": "Integrator"}, "person")


def visionary():
    s = settings()
    if s.visionary:
        return s.visionary
    return frappe.db.get_value("Accountability Seat", {"seat_kind": "Visionary"}, "person")


def is_approver(member=None) -> bool:
    """The Visionary, the Integrator or an Admin signs off EOS steps."""
    member = member or current_member(required=False)
    return bool(member) and (is_admin(member) or member in (integrator(), visionary()))


def require_leader():
    if not is_leader():
        frappe.throw(_("Only the leadership team can do this."), frappe.PermissionError)
    return current_member()


def require_admin():
    if not is_admin():
        frappe.throw(_("Only the Admin can do this."), frappe.PermissionError)
    return current_member()


def require_approver():
    if not is_approver():
        frappe.throw(_("Only the Visionary or the Integrator can do this."), frappe.PermissionError)
    return current_member()


def require_unlocked(tool: str):
    step = current_step()
    need = UNLOCK.get(tool, 0)
    if step < need:
        frappe.throw(
            _("{0} opens at step {1}: {2}. Gassit is on step {3}.").format(
                tool, need, STEPS[need]["title"], step),
            frappe.ValidationError,
        )


def require_rolled_out_or_leader():
    if not is_leader() and current_step() < 8:
        if not is_board():
            frappe.throw(_("You'll get access when your department starts, at roll-out."), frappe.PermissionError)
