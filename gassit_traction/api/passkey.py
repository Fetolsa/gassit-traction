"""Sign in with fingerprint or face (passkeys / WebAuthn).

The fingerprint or face never leaves the phone: the phone keeps a private key and unlocks it with the
person's biometrics; the server stores only the matching public key. Tied to the app's own address
(Settings > App address), so a passkey made for ourway.gassit.io only works there."""
import json
from urllib.parse import urlparse

import frappe
from frappe.rate_limiter import rate_limit
from frappe.utils import now_datetime

CACHE_TTL = 300  # seconds a challenge stays valid


def _rp():
    """(rp_id, origin) from the app address, falling back to the request host."""
    from gassit_traction.eos import messaging
    host = urlparse(messaging.app_url()).hostname or frappe.local.request.host.split(":")[0]
    return host, f"https://{host}"


def _lib():
    try:
        import webauthn  # noqa: F401
        return True
    except ImportError:
        return False


def _b64(b):
    from webauthn.helpers import bytes_to_base64url
    return bytes_to_base64url(b)


@frappe.whitelist(allow_guest=True)
def config():
    """What the sign-in screen needs to decide whether to offer the button."""
    rp_id, _ = _rp()
    return {"rp_id": rp_id, "enabled": _lib()}


def _me():
    u = frappe.session.user
    if u in ("Guest", "Administrator"):
        frappe.throw("Sign in with your own account first.")
    return u


@frappe.whitelist(methods=["POST"])
def register_options():
    from webauthn import generate_registration_options, options_to_json
    from webauthn.helpers.structs import (AuthenticatorAttachment, AuthenticatorSelectionCriteria, PublicKeyCredentialDescriptor,
                                          ResidentKeyRequirement, UserVerificationRequirement)
    from webauthn.helpers import base64url_to_bytes
    user = _me()
    rp_id, _ = _rp()
    full = frappe.db.get_value("User", user, "full_name") or user
    existing = [PublicKeyCredentialDescriptor(id=base64url_to_bytes(c))
                for c in frappe.get_all("Gassit Passkey", filters={"user": user}, pluck="credential_id")]
    opts = generate_registration_options(
        rp_id=rp_id, rp_name="The Gassit Way", user_id=user.encode(), user_name=user, user_display_name=full,
        exclude_credentials=existing,
        authenticator_selection=AuthenticatorSelectionCriteria(
            authenticator_attachment=AuthenticatorAttachment.PLATFORM,
            resident_key=ResidentKeyRequirement.REQUIRED,
            user_verification=UserVerificationRequirement.REQUIRED),
    )
    frappe.cache().set_value(f"gw_pk_reg:{user}", _b64(opts.challenge), expires_in_sec=CACHE_TTL)
    return json.loads(options_to_json(opts))


@frappe.whitelist(methods=["POST"])
def register_verify(credential, device_name=None):
    from webauthn import verify_registration_response
    from webauthn.helpers import base64url_to_bytes
    user = _me()
    rp_id, origin = _rp()
    ch = frappe.cache().get_value(f"gw_pk_reg:{user}")
    if not ch:
        frappe.throw("That took too long. Try again.")
    frappe.cache().delete_value(f"gw_pk_reg:{user}")
    cred = frappe.parse_json(credential)
    try:
        v = verify_registration_response(credential=cred, expected_challenge=base64url_to_bytes(ch),
                                         expected_rp_id=rp_id, expected_origin=origin, require_user_verification=True)
    except Exception as e:  # noqa: BLE001
        frappe.log_error(title="Gassit Way: passkey registration failed", message=str(e))
        frappe.throw("Your phone's fingerprint or face check did not go through. Try again.")
    member = frappe.db.get_value("Traction Member", {"user": user})
    transports = ",".join((cred.get("response") or {}).get("transports") or [])
    frappe.get_doc({"doctype": "Gassit Passkey", "user": user, "member": member, "credential_id": _b64(v.credential_id),
                    "public_key": _b64(v.credential_public_key), "sign_count": v.sign_count, "transports": transports,
                    "device_name": (device_name or "This phone")[:80]}).insert(ignore_permissions=True)
    return True


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=30, seconds=60 * 10)
def login_options():
    from webauthn import generate_authentication_options, options_to_json
    from webauthn.helpers.structs import UserVerificationRequirement
    rp_id, _ = _rp()
    opts = generate_authentication_options(rp_id=rp_id, user_verification=UserVerificationRequirement.REQUIRED)
    token = frappe.generate_hash(length=32)
    frappe.cache().set_value(f"gw_pk_auth:{token}", _b64(opts.challenge), expires_in_sec=CACHE_TTL)
    return {"token": token, "options": json.loads(options_to_json(opts))}


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=20, seconds=60 * 10)
def login_verify(token, credential):
    from webauthn import verify_authentication_response
    from webauthn.helpers import base64url_to_bytes
    rp_id, origin = _rp()
    ch = frappe.cache().get_value(f"gw_pk_auth:{token}") if token else None
    if not ch:
        frappe.throw("That took too long. Try again.")
    frappe.cache().delete_value(f"gw_pk_auth:{token}")
    cred = frappe.parse_json(credential)
    pk = frappe.db.get_value("Gassit Passkey", {"credential_id": cred.get("rawId") or cred.get("id")},
                             ["name", "user", "public_key", "sign_count"], as_dict=True)
    if not pk:
        frappe.throw("This phone's sign-in is not recognised. Sign in with your password, then set it up again.")
    try:
        v = verify_authentication_response(credential=cred, expected_challenge=base64url_to_bytes(ch), expected_rp_id=rp_id,
                                           expected_origin=origin, credential_public_key=base64url_to_bytes(pk.public_key),
                                           credential_current_sign_count=pk.sign_count or 0, require_user_verification=True)
    except Exception as e:  # noqa: BLE001
        frappe.log_error(title="Gassit Way: passkey sign-in failed", message=str(e))
        frappe.throw("The fingerprint or face check did not go through. Try again, or use your password.")
    enabled = frappe.db.get_value("User", pk.user, "enabled")
    status = frappe.db.get_value("Traction Member", {"user": pk.user}, "status")
    if not enabled or status == "Deactivated":
        frappe.throw("This account is not active.")
    frappe.db.set_value("Gassit Passkey", pk.name, {"sign_count": v.new_sign_count, "last_used": now_datetime()}, update_modified=False)
    frappe.local.login_manager.login_as(pk.user)
    return {"user": pk.user}


@frappe.whitelist()
def my_passkeys():
    user = _me()
    return frappe.get_all("Gassit Passkey", filters={"user": user}, fields=["name", "device_name", "creation", "last_used"],
                          order_by="creation desc")


@frappe.whitelist(methods=["POST"])
def remove_passkey(name):
    user = _me()
    if frappe.db.get_value("Gassit Passkey", name, "user") != user:
        frappe.throw("Not yours to remove.")
    frappe.delete_doc("Gassit Passkey", name, ignore_permissions=True)
    return True
