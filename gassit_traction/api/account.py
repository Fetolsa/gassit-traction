"""Passwords inside The Gassit Way: set (from an invite or reset link), forgot, change.

Every link points at the app's own address (Traction Settings > App address, e.g. https://ourway.gassit.io),
never at Frappe's /update-password page, so people only ever see one app."""
import frappe
from frappe.rate_limiter import rate_limit

from gassit_traction.eos import messaging


def set_password_link(user):
    """A one-time link to The Gassit Way's own set-password screen.
    Same key scheme as Frappe's reset link (sha256 of the key stored on the User), so Frappe's
    update_password accepts it on v14 and v15 alike."""
    import hashlib
    from frappe.utils import now_datetime
    key = frappe.generate_hash()
    frappe.db.set_value("User", user, {"reset_password_key": hashlib.sha256(key.encode()).hexdigest(),
                                      "last_reset_password_key_generated_on": now_datetime()}, update_modified=False)
    return f"{messaging.app_url()}/set-password?key={key}"


def _update(new_password, key=None, old_password=None):
    from frappe.core.doctype.user.user import update_password
    res = update_password(new_password=new_password, key=key, old_password=old_password)
    # Frappe returns a message string (with HTTP 410) when the key is used or expired
    if frappe.local.response.get("http_status_code") == 410:
        frappe.local.response.http_status_code = 200
        frappe.throw("This link has expired or has already been used. Use 'Forgot your password?' to get a new one.")
    return res


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=10, seconds=60 * 60)
def set_password(key, new_password):
    """From the invite or reset link. Signs the person in when it works."""
    if not key or not isinstance(key, str):
        frappe.throw("This link is not valid.")
    _update(new_password, key=key)
    return {"user": frappe.session.user}


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=5, seconds=60 * 60)
def forgot_password(email):
    """Send a Gassit Way reset email. Always answers the same way, so it never reveals who has an account."""
    email = (email or "").strip().lower()
    reply = {"message": "If that email belongs to someone on The Gassit Way, a link to set a new password is on its way."}
    if not email:
        return reply
    user = frappe.db.get_value("User", {"name": email, "enabled": 1}) or frappe.db.get_value("User", {"email": email, "enabled": 1})
    mem = frappe.db.get_value("Traction Member", {"user": user}, ["name", "member_name"], as_dict=True) if user else None
    if not (user and mem):
        return reply
    try:
        link = set_password_link(user)
        s = frappe.get_single("Traction Settings")
        text = "\n".join([
            f"Hi {mem.member_name},", "",
            "Someone asked to reset your password for The Gassit Way. If it was you, set a new password here:", "",
            link, "",
            "The link works once. If you didn't ask for this, you can ignore this email: your password stays the same.", "",
            "The Gassit Way",
        ])
        messaging.send_email(s, email, "Set a new password for The Gassit Way", text)
    except Exception:  # noqa: BLE001 - never leak details to a guest
        frappe.log_error(title="Gassit Way: forgot password email failed")
    return reply


@frappe.whitelist(methods=["POST"])
def change_password(old_password, new_password):
    if frappe.session.user in ("Guest", "Administrator"):
        frappe.throw("Sign in with your own account to change your password.")
    if old_password == new_password:
        frappe.throw("Choose a password different from your current one.")
    _update(new_password, old_password=old_password)
    return True
