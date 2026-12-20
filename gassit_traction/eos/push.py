"""Web push for the installed PWA. Needs VAPID keys in Traction Settings.
Generate a pair once with: `bench --site <site> execute gassit_traction.eos.push.make_vapid_keys`"""
import json

import frappe


def send_push(member, title, body, url="/traction"):
    s = frappe.get_single("Traction Settings")
    if not (s.vapid_public_key and s.get_password("vapid_private_key", raise_exception=False)):
        return {"sent": 0, "failed": ["Push is not set up on the server"]}
    from pywebpush import WebPushException, webpush

    sent, failed = 0, []
    for sub in frappe.get_all("Push Subscription", filters={"member": member}, fields=["name", "endpoint", "keys"]):
        try:
            webpush(
                subscription_info={"endpoint": sub.endpoint, "keys": frappe.parse_json(sub["keys"])},
                data=json.dumps({"title": title, "body": body[:240], "url": url}),
                vapid_private_key=s.get_password("vapid_private_key"),
                vapid_claims={"sub": s.vapid_subject or "mailto:tolu.akeredolu@gassit.io"},
                ttl=24 * 3600,                 # a sleeping or offline phone still gets it when it wakes
                headers={"Urgency": "high"},   # Android delivers at once instead of holding it in battery saving
            )
            sent += 1
        except WebPushException as e:
            code = getattr(getattr(e, "response", None), "status_code", None)
            if code in (404, 410):
                frappe.delete_doc("Push Subscription", sub.name, ignore_permissions=True)
                failed.append("A device that had turned notifications off was removed")
            else:
                failed.append(f"Push service refused ({code or str(e)[:80]})")
    return {"sent": sent, "failed": failed}


def make_vapid_keys():
    """Create VAPID keys and store them in Traction Settings."""
    import base64

    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    key = ec.generate_private_key(ec.SECP256R1())
    priv = key.private_numbers().private_value.to_bytes(32, "big")
    pub = key.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    b64 = lambda b: base64.urlsafe_b64encode(b).decode().rstrip("=")  # noqa: E731
    s = frappe.get_single("Traction Settings")
    s.vapid_public_key, s.vapid_private_key = b64(pub), b64(priv)
    s.save(ignore_permissions=True)
    frappe.db.commit()
    return s.vapid_public_key
