"""WhatsApp (Gassit's WABA, Cloud API) and email, plus web push.

WhatsApp messages that Gassit starts must use templates Meta has approved.
Each template below has one body variable, {{1}}, the person's first name.
Create them in WhatsApp Manager with exactly these names before go-live.
Free text on WhatsApp is only allowed within 24 hours of the person's last
message to Gassit; outside that window the send falls back to email.
"""
import json

import frappe
import requests
from frappe.utils import get_datetime, now_datetime, get_url

GRAPH = "https://graph.facebook.com/v21.0"

TEMPLATES = {
    # key: (Meta template name, text used for email and the in-app log)
    "invite": ("gassit_invite", "Hi {name}, you have been added to the Gassit Way app. Open {url} to sign in and install it on your phone."),
    "session": ("gassit_session_booked", "Hi {name}, an EOS session is booked. Your private input is due 5 days before. Details are in the Gassit Way app: {url}"),
    "input_due": ("gassit_input_due", "Hi {name}, your input for the next EOS session is due soon. Add it privately in the Gassit Way app: {url}"),
    "preread": ("gassit_preread_ready", "Hi {name}, the pre-read for the next EOS session is ready in the Gassit Way app: {url}"),
    "numbers_due": ("gassit_numbers_due", "Hi {name}, your Gassit numbers for the week are due by Friday 16:00 WAT. Enter them in the Gassit Way app: {url}"),
    "todo_due": ("gassit_todo_due", "Hi {name}, you have to-dos due this week. Tick them off in the Gassit Way app: {url}"),
    "l10_reminder": ("gassit_l10_reminder", "Hi {name}, the L10 starts soon. Open the Gassit Way app to join: {url}"),
    "l10_summary": ("gassit_l10_summary", "Hi {name}, the L10 summary is ready, with your new to-dos. Read it in the Gassit Way app: {url}"),
    "eos_step": ("gassit_eos_step", "Hi {name}, Gassit has completed an EOS step. The next step is now open in the Gassit Way app: {url}"),
    "verify": ("gassit_verify_request", "Hi {name}, a data clean-up item is waiting for you to verify. Open the Gassit Way app: {url}"),
    "cleanup": ("gassit_cleanup_due", "Hi {name}, a data clean-up item you own is due. Open the Gassit Way app: {url}"),
}

CHANNELS = ("WhatsApp", "Email", "WhatsApp and email")


def app_url():
    return get_url("/traction")


def _wa_number(raw):
    digits = "".join(ch for ch in (raw or "") if ch.isdigit())
    return digits or None


def _in_window(member_doc):
    until = member_doc.whatsapp_window_until
    return bool(until) and get_datetime(until) > now_datetime()


def send(members, channel, template="custom", body=None, sent_by=None, extra_email_body=None):
    """Log the message and enqueue delivery. Returns the Traction Message name."""
    members = [m for m in dict.fromkeys(members or []) if m]
    if not members:
        return None
    if channel not in CHANNELS:
        frappe.throw("Unknown channel")
    if template != "custom" and template not in TEMPLATES:
        frappe.throw("Unknown template")
    text = body if template == "custom" else TEMPLATES[template][1]
    msg = frappe.get_doc({
        "doctype": "Traction Message", "recipients": ", ".join(members), "channel": channel,
        "template": template, "body": text, "sent_by": sent_by,
    }).insert(ignore_permissions=True)
    frappe.enqueue("gassit_traction.eos.messaging._deliver", queue="short", message=msg.name,
                   members=members, channel=channel, template=template, body=text,
                   extra_email_body=extra_email_body, enqueue_after_commit=True)
    return msg.name


def _deliver(message, members, channel, template, body, extra_email_body=None):
    s = frappe.get_single("Traction Settings")
    msg = frappe.get_doc("Traction Message", message)
    ids, sent, failed, errors = {}, 0, 0, []
    url = app_url()
    for m in members:
        mem = frappe.get_doc("Traction Member", m)
        text = (body or "").replace("{name}", m).replace("{url}", url)
        want_wa = channel in ("WhatsApp", "WhatsApp and email")
        want_em = channel in ("Email", "WhatsApp and email")
        if want_wa:
            num = _wa_number(mem.whatsapp)
            if not (s.whatsapp_enabled and num):
                want_em = want_em or bool(mem.email)
                errors.append(f"{m}: WhatsApp not set up")
            elif template == "custom" and not _in_window(mem):
                want_em = want_em or bool(mem.email)
                errors.append(f"{m}: outside the 24-hour window, sent by email")
            else:
                try:
                    wid = _send_whatsapp(s, num, template, m, text)
                    ids[wid] = m
                    sent += 1
                except Exception as e:  # noqa: BLE001
                    failed += 1
                    errors.append(f"{m}: {e}")
                    want_em = want_em or bool(mem.email)
        if want_em and mem.email:
            try:
                frappe.sendmail(recipients=[mem.email], subject="The Gassit Way",
                                message=(text + ("<br><br>" + extra_email_body if extra_email_body else "")).replace("\n", "<br>"),
                                now=True)
                sent += 1
            except Exception as e:  # noqa: BLE001
                failed += 1
                errors.append(f"{m} email: {e}")
        _push(m, "Gassit", text)
    msg.db_set({"sent_count": sent, "failed_count": failed, "wa_message_ids": json.dumps(ids), "error": "\n".join(errors)[:2000]})


def _send_whatsapp(s, number, template, name, text):
    token = s.get_password("whatsapp_token")
    if template == "custom":
        payload = {"messaging_product": "whatsapp", "to": number, "type": "text", "text": {"body": text[:4096]}}
    else:
        payload = {
            "messaging_product": "whatsapp", "to": number, "type": "template",
            "template": {"name": TEMPLATES[template][0], "language": {"code": s.whatsapp_template_language or "en"},
                         "components": [{"type": "body", "parameters": [{"type": "text", "text": name}]}]},
        }
    r = requests.post(f"{GRAPH}/{s.whatsapp_phone_number_id}/messages", json=payload,
                      headers={"Authorization": f"Bearer {token}"}, timeout=20)
    if r.status_code >= 300:
        raise Exception(r.text[:300])
    return r.json()["messages"][0]["id"]


def _push(member, title, body):
    try:
        from gassit_traction.eos.push import send_push
        send_push(member, title, body)
    except Exception:  # noqa: BLE001
        frappe.log_error("Gassit push failed")


# ---------------- WhatsApp webhook ----------------
@frappe.whitelist(allow_guest=True, methods=["GET", "POST"])
def whatsapp_webhook():
    """Meta calls this for the verify handshake (GET) and for statuses and incoming messages (POST).
    Set the callback URL to /api/method/gassit_traction.eos.messaging.whatsapp_webhook"""
    s = frappe.get_single("Traction Settings")
    if frappe.request.method == "GET":
        args = frappe.request.args
        if args.get("hub.verify_token") and args.get("hub.verify_token") == s.whatsapp_verify_token:
            frappe.response["type"] = "txt"  # plain text challenge
            frappe.response["message"] = args.get("hub.challenge")
            return args.get("hub.challenge")
        frappe.throw("Verification failed", frappe.PermissionError)

    data = frappe.request.get_json(silent=True) or {}
    for entry in data.get("entry", []):
        for change in entry.get("changes", []):
            val = change.get("value", {})
            for st in val.get("statuses", []):
                _status(st.get("id"), st.get("status"))
            for m in val.get("messages", []):
                _incoming(m.get("from"))
    frappe.db.commit()
    return "ok"


def _status(wa_id, status):
    if not wa_id:
        return
    name = frappe.db.get_value("Traction Message", {"wa_message_ids": ["like", f"%{wa_id}%"]})
    if not name:
        return
    field = {"delivered": "delivered_count", "read": "read_count", "failed": "failed_count"}.get(status)
    if field:
        cur = frappe.db.get_value("Traction Message", name, field) or 0
        frappe.db.set_value("Traction Message", name, field, cur + 1, update_modified=False)


def _incoming(number):
    """A message from a member opens their 24-hour window for free text."""
    if not number:
        return
    for m in frappe.get_all("Traction Member", fields=["name", "whatsapp"]):
        if _wa_number(m.whatsapp) == number:
            frappe.db.set_value("Traction Member", m.name, "whatsapp_window_until",
                                frappe.utils.add_to_date(now_datetime(), hours=24))
