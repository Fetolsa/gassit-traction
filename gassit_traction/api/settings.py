"""Settings inside The Gassit Way (Admin only). Keys and tokens can be set or replaced, never read back."""
import html
import re

import frappe
from frappe.utils import getdate

from gassit_traction.eos.common import current_member, require_admin

PLAIN = ["public_url", "whatsapp_enabled", "whatsapp_phone_number_id", "whatsapp_template_language",
         "email_from", "email_reply_to", "claude_model", "quarter", "quarter_start", "quarter_end"]
SECRETS = ["whatsapp_token", "resend_api_key", "anthropic_api_key"]


def _secret_set(s, field):
    try:
        return bool(s.get_password(field, raise_exception=False))
    except Exception:  # noqa: BLE001
        return False


@frappe.whitelist()
def get_settings():
    require_admin()
    s = frappe.get_single("Traction Settings")
    out = {f: s.get(f) for f in PLAIN}
    out["email_from"] = html.unescape(out["email_from"] or "")
    out["email_reply_to"] = html.unescape(out["email_reply_to"] or "")
    out["whatsapp_enabled"] = int(s.whatsapp_enabled or 0)
    out["nudges_enabled"] = int(s.nudges_enabled or 0)
    out["nudge_template_ready"] = int(s.nudge_template_ready or 0)
    for f in SECRETS:
        out[f + "_set"] = _secret_set(s, f)
    out["resend_from_server"] = bool(frappe.conf.get("resend_api_key"))
    out["push_ready"] = bool(s.vapid_public_key and _secret_set(s, "vapid_private_key"))
    out["is_production"] = int(s.is_production or 0)
    return out


@frappe.whitelist(methods=["POST"])
def save_settings(values):
    require_admin()
    v = frappe.parse_json(values) or {}
    s = frappe.get_single("Traction Settings")
    for f in PLAIN:
        if f in v:
            val = v[f]
            if isinstance(val, str):
                val = val.strip()
            s.set(f, val)
    s.whatsapp_enabled = 1 if v.get("whatsapp_enabled") in (1, True, "1", "true") else 0
    for f in ("nudges_enabled", "nudge_template_ready"):
        if f in v:
            s.set(f, 1 if v.get(f) in (1, True, "1", "true") else 0)
    if s.public_url and not re.match(r"^https://[^\s/]+(/\S*)?$", s.public_url):
        frappe.throw("The app address must start with https://")
    s.public_url = (s.public_url or "").rstrip("/")
    for f in ("email_from", "email_reply_to"):
        if s.get(f) and not re.search(r"[^\s<>]+@[^\s<>]+\.[^\s<>]+", s.get(f)):
            frappe.throw("Enter an email address, for example: The Gassit Way <way@mail.gassit.io>")
    if s.whatsapp_phone_number_id and not re.match(r"^\d{6,}$", s.whatsapp_phone_number_id):
        frappe.throw("The WhatsApp phone number ID is the long number from WhatsApp Manager, digits only.")
    if s.quarter_start and s.quarter_end and getdate(s.quarter_end) <= getdate(s.quarter_start):
        frappe.throw("The quarter must end after it starts.")
    for f in SECRETS:  # only replaced when something new is typed
        if (v.get(f) or "").strip():
            s.set(f, v[f].strip())
    s.save(ignore_permissions=True)
    # Frappe escapes < > in Data fields on save; keep "Name <email>" usable
    for f in ("email_from", "email_reply_to"):
        raw = (v.get(f) or "").strip() if f in v else None
        if raw:
            frappe.db.set_single_value("Traction Settings", f, raw)
    return get_settings()


@frappe.whitelist(methods=["POST"])
def send_test_email():
    require_admin()
    me = frappe.get_doc("Traction Member", current_member())
    to = me.email or frappe.db.get_value("User", frappe.session.user, "email")
    if not to or to == "admin@example.com":
        frappe.throw("Add your email on the Team page first.")
    from gassit_traction.eos import messaging
    messaging.send_email(frappe.get_single("Traction Settings"), to, "Test from The Gassit Way",
                         f"Hi {me.member_name},\n\nThis is a test email from The Gassit Way. If you can read it, email is working.")
    return to


@frappe.whitelist(methods=["POST"])
def send_test_whatsapp():
    require_admin()
    me = frappe.get_doc("Traction Member", current_member())
    if not me.whatsapp:
        frappe.throw("Add your WhatsApp number on the Team page first.")
    from gassit_traction.eos import messaging
    s = frappe.get_single("Traction Settings")
    if not (s.whatsapp_enabled and s.whatsapp_phone_number_id and _secret_set(s, "whatsapp_token")):
        frappe.throw("Turn WhatsApp on and save the phone number ID and token first.")
    # The approved invite template (one variable: first name) works outside the 24-hour window
    try:
        return messaging._send_whatsapp(s, messaging._wa_number(me.whatsapp), "invite", me.member_name, "")
    except Exception as e:  # noqa: BLE001
        frappe.throw(f"WhatsApp refused it: {str(e)[:200]}")
