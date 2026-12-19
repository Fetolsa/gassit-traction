"""Team page: add members, invite them, track app and notification status."""
import re

import frappe

from gassit_traction.eos import messaging
from gassit_traction.eos.common import current_member, current_step, require_admin

ROLE_MAP = {"Admin": "Traction Admin", "Leader": "Traction Leader", "Member": "Traction Member", "Board": "Traction Member"}


def _ensure_user(member):
    """Create or update the Frappe user for a member and give it the right Traction role."""
    m = frappe.get_doc("Traction Member", member)
    if not m.email:
        return None
    user = m.user or frappe.db.get_value("User", {"email": m.email})
    if not user:
        u = frappe.get_doc({"doctype": "User", "email": m.email, "first_name": m.member_name, "send_welcome_email": 0,
                            "user_type": "Website User", "mobile_no": m.whatsapp})
        u.insert(ignore_permissions=True)
        user = u.name
    u = frappe.get_doc("User", user)
    wanted = ROLE_MAP[m.member_role]
    ours = set(ROLE_MAP.values())
    have = {r.role for r in u.roles}
    if have & ours != {wanted}:
        # Change only The Gassit Way's roles; anything else the person has (e.g. ERPNext roles) stays.
        # Saved with ignore_permissions: the app's Admin is not a Frappe System Manager.
        u.set("roles", [r for r in u.roles if r.role not in ours or r.role == wanted])
        if wanted not in have:
            u.append("roles", {"role": wanted})
        u.save(ignore_permissions=True)
    if m.user != user:
        m.db_set("user", user)
    return user


@frappe.whitelist(methods=["POST"])
def save_member(member_name, seat, member_role, entity, reports_to, email, whatsapp, existing=None, send_invite=1):
    me = require_admin()
    member_name = (member_name or "").strip()
    if not member_name:
        frappe.throw("Enter a name.")
    if email and not re.match(r"^\S+@\S+\.\S+$", email):
        frappe.throw("Check the email address.")
    if not re.match(r"^\+\d[\d\s]{7,}$", whatsapp or ""):
        frappe.throw("Enter the WhatsApp number with the country code, e.g. +234 801 234 5678.")
    fields = {"seat": seat, "member_role": member_role, "entity": entity, "reports_to": reports_to or None,
              "email": email, "whatsapp": whatsapp}
    if existing:
        d = frappe.get_doc("Traction Member", existing)
        d.update(fields)
        d.save(ignore_permissions=True)
        if d.user:
            _ensure_user(d.name)
        return d.name
    if frappe.db.exists("Traction Member", member_name):
        frappe.throw("Someone with that name is already on the team.")
    held = current_step() < 8 and member_role == "Member"
    d = frappe.get_doc({"doctype": "Traction Member", "member_name": member_name, **fields,
                        "status": "Held until roll-out" if held else "Invited"}).insert(ignore_permissions=True)
    if not held:
        _ensure_user(d.name)
        if int(send_invite):
            messaging.send([d.name], "WhatsApp and email" if email else "WhatsApp", "invite", sent_by=me)
    return d.name


@frappe.whitelist(methods=["POST"])
def invite(member):
    me = require_admin()
    m = frappe.get_doc("Traction Member", member)
    if not (m.whatsapp or m.email):
        frappe.throw(f"Add {member}'s WhatsApp number or email first.")
    _ensure_user(member)
    messaging.send([member], "WhatsApp and email" if m.email else "WhatsApp", "invite", sent_by=me)
    return True


@frappe.whitelist(methods=["POST"])
def test_push():
    """Send a test notification to every device the signed-in person has turned notifications on."""
    from gassit_traction.eos.push import send_push
    me = current_member()
    n = frappe.db.count("Push Subscription", {"member": me})
    if not n:
        frappe.throw("No devices yet. Tap 'Turn on notifications on this device' first.")
    r = send_push(me, "The Gassit Way", "Test: notifications are working on this device.")
    frappe.db.commit()
    return {"devices": n, **r}


@frappe.whitelist()
def preview_welcome(member):
    """The welcome email this member would get, without creating a password link."""
    require_admin()
    subject, text = messaging.welcome(frappe.get_doc("Traction Member", member), with_link=False)
    return {"subject": subject, "text": text}


@frappe.whitelist(methods=["POST"])
def set_active(member, active):
    require_admin()
    status = "Signed in" if int(active) else "Deactivated"
    frappe.db.set_value("Traction Member", member, "status", status)
    user = frappe.db.get_value("Traction Member", member, "user")
    if user:
        frappe.db.set_value("User", user, "enabled", int(active))
    return True


@frappe.whitelist(methods=["POST"])
def app_status(installed=0, push=0):
    """Called by the PWA when it is installed or notifications are turned on."""
    me = current_member()
    st = "Notifications on" if int(push) else "App installed" if int(installed) else None
    if st:
        frappe.db.set_value("Traction Member", me, "status", st)
    return True


@frappe.whitelist(methods=["POST"])
def save_prefs(prefs):
    me = current_member()
    frappe.db.set_value("Traction Member", me, "notification_prefs", frappe.as_json(frappe.parse_json(prefs)))
    return True


@frappe.whitelist(methods=["POST"])
def tour_done(commit=0):
    """The welcome tour was read. Leaders end it with 'I'm in': their commitment to running Gassit on EOS."""
    from frappe.utils import now_datetime
    me = current_member()
    m = frappe.get_doc("Traction Member", me)
    from gassit_traction.eos import activity
    first_read = not m.tour_seen
    m.db_set("tour_seen", 1)
    if int(commit) and not m.committed:
        m.db_set({"committed": 1, "committed_on": now_datetime()})
        activity.tell(f"{me} said “I'm in”. They have read the welcome tour and committed to The Gassit Way.", actor=me)
    elif first_read:
        activity.tell(f"{me} read the welcome tour.", actor=me)
    return {"tour_seen": 1, "committed": int(m.committed or int(commit))}


@frappe.whitelist(methods=["POST"])
def set_time_zone(tz):
    """Each phone reports its time zone, so emails and reminders can show the person's own time."""
    from zoneinfo import ZoneInfo
    me = current_member()
    try:
        ZoneInfo(tz)
    except Exception:  # noqa: BLE001
        frappe.throw("Unknown time zone.")
    if frappe.db.get_value("Traction Member", me, "time_zone") != tz:
        frappe.db.set_value("Traction Member", me, "time_zone", tz[:60], update_modified=False)
    return True


@frappe.whitelist(methods=["POST"])
def push_subscribe(subscription, user_agent=None):
    me = current_member()
    sub = frappe.parse_json(subscription)
    endpoint = sub.get("endpoint")
    if not endpoint:
        frappe.throw("Missing endpoint")
    existing = frappe.db.get_value("Push Subscription", {"endpoint": endpoint})
    if existing:  # the same phone, perhaps now signed in as someone else
        frappe.db.set_value("Push Subscription", existing, "member", me)
    else:
        frappe.get_doc({"doctype": "Push Subscription", "member": me, "endpoint": endpoint,
                        "keys": frappe.as_json(sub.get("keys", {})), "user_agent": (user_agent or "")[:140]}).insert(ignore_permissions=True)
    frappe.db.set_value("Traction Member", me, "status", "Notifications on")
    return True
