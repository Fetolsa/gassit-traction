"""Team activity alerts: a phone notification to the Admin (Tolu) when someone moves the journey forward,
for example signs in for the first time, says "I'm in", votes, or hands in their preparation.

Sent as push to the Admin's installed app. The person who did it is never told about their own action.
Each Admin can turn it off in their profile ("Team activity")."""
import frappe

PREF = "Team activity"


def _wanted(member):
    prefs = frappe.parse_json(frappe.db.get_value("Traction Member", member, "notification_prefs") or "{}") or {}
    return bool((prefs.get(PREF) or {}).get("p", True))


def recipients(actor=None, admins_only=False):
    """Everyone registered (signed in) hears about team activity, except whoever did it. Each can turn it off."""
    f = {"status": ["not in", ["Invited", "Deactivated", "Held until roll-out"]], "member_role": ["in", ["Admin", "Leader", "Board"]]}
    if admins_only:
        f["member_role"] = "Admin"
    return [m for m in frappe.get_all("Traction Member", filters=f, pluck="name") if m != actor and _wanted(m)]


def _deliver(members, title, body, url):
    from gassit_traction.eos.push import send_push
    for m in members:
        try:
            send_push(m, title, body, url)
        except Exception:  # noqa: BLE001
            frappe.log_error(title="Gassit Way: activity alert failed")


def tell(body, actor=None, url="/traction", title="The Gassit Way", only=None, approver_extra=None):
    """Queue the alert to go once the change is saved, so a failed push never slows or breaks the action.
    approver_extra is added only for the Visionary, Integrator and Admin (e.g. "you can lock the date")."""
    from gassit_traction.eos.common import is_approver
    to = (list(only) if isinstance(only, (list, tuple, set)) else [only]) if only else recipients(actor)
    if not to:
        return
    groups = {}
    for m in to:
        groups.setdefault(body + (approver_extra or "") if approver_extra and is_approver(m) else body, []).append(m)
    for text, members in groups.items():
        if frappe.flags.gw_activity_log is not None:  # smoke tests collect instead of sending
            frappe.flags.gw_activity_log.append(text)
            continue
        frappe.enqueue("gassit_traction.eos.activity._deliver", queue="short", enqueue_after_commit=True,
                       members=members, title=title, body=text, url=url)
