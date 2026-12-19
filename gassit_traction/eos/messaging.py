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
    # key: (Meta template name, text). Submitted to Meta (Gassit Energies WABA) on 19 Dec 2026 as Utility, English,
    # with {{1}} = first name and the fixed URL https://ourway.gassit.io. Keep in step with WhatsApp Manager.
    "invite": ("gassit_invite", "Hi {name}, you have been added to The Gassit Way, the app the Gassit team uses to run the business. Sign in at {url}. Your welcome email has the details."),
    "session": ("gassit_session_booked", "Hi {name}, a Gassit Way session has been booked. Please see the date and what to prepare in the app: {url}"),
    "input_due": ("gassit_input_due", "Hi {name}, this is a reminder from your Gassit Way account: your private input for the next session is due soon. You can add it here: {url}"),
    "preread": ("gassit_preread_ready", "Hi {name}, this is an update from your Gassit Way account: the reading for the next session is ready. You can read it here: {url}"),
    "numbers_due": ("gassit_numbers_due", "Hi {name}, this is a reminder from your Gassit Way account: your weekly numbers are due. You can enter them here: {url}"),
    "todo_due": ("gassit_todo_due", "Hi {name}, this is a reminder from your Gassit Way account: you have actions due this week. You can update them here: {url}"),
    "l10_reminder": ("gassit_l10_reminder", "Hi {name}, this is a reminder from your Gassit Way account: the weekly meeting starts soon. You can join here: {url}"),
    "l10_summary": ("gassit_l10_summary", "Hi {name}, this is an update from your Gassit Way account: the summary of this week's meeting is ready, with your 7-day actions. You can read it here: {url}"),
    "eos_step": ("gassit_eos_step", "Hi {name}, this is an update from your Gassit Way account: the leadership team has completed a step, and the next step is now open. You can see it here: {url}"),
    "verify": ("gassit_verify_request", "Hi {name}, this is a reminder from your Gassit Way account: a data clean-up item is ready for you to verify. You can check it here: {url}"),
    "cleanup": ("gassit_cleanup_due", "Hi {name}, this is a reminder from your Gassit Way account: a data clean-up item you own is due. You can update it here: {url}"),
}

CHANNELS = ("WhatsApp", "Email", "WhatsApp and email")


def app_url():
    custom = (frappe.db.get_single_value("Traction Settings", "public_url") or "").strip().rstrip("/")
    return custom or get_url("/traction")


def app_path(path):
    """A deep link inside the app, e.g. /set-password. Works whether the app address is the bare domain
    (https://ourway.gassit.io, whose root opens the app) or ends in /traction."""
    base = app_url()
    if not base.endswith("/traction"):
        base += "/traction"
    return base + path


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
        invite_link = _set_password_link(mem) if template == "invite" else None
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
                    wid = _send_whatsapp(s, num, template, m, text, link=invite_link)
                    ids[wid] = m
                    sent += 1
                except Exception as e:  # noqa: BLE001
                    failed += 1
                    errors.append(f"{m}: {e}")
                    want_em = want_em or bool(mem.email)
        if want_em and mem.email:
            try:
                if template == "invite":
                    subj, etext = welcome(mem, link=invite_link)
                    email_id = send_email(s, mem.email, subj, etext, None)
                else:
                    email_id = send_email(s, mem.email, "The Gassit Way", text, extra_email_body)
                if email_id:
                    ids[email_id] = m
                sent += 1
            except Exception as e:  # noqa: BLE001
                failed += 1
                errors.append(f"{m} email: {e}")
        _push(m, "Gassit", text)
    msg.db_set({"sent_count": sent, "failed_count": failed, "wa_message_ids": json.dumps(ids), "error": "\n".join(errors)[:2000]})


RESEND = "https://api.resend.com/emails"


def _has_password(user):
    # __Auth is a plain table, not a DocType, so query it directly
    return bool(user and frappe.db.sql(
        "select 1 from `__Auth` where doctype='User' and name=%s and fieldname='password' limit 1", user))


def _set_password_link(mem):
    """A link to create a password, only for people who don't have one yet.
    Never resets an existing password (e.g. someone already using the Gassit ERP)."""
    if not mem.user or _has_password(mem.user):
        return None
    try:
        from gassit_traction.api.account import set_password_link
        return set_password_link(mem.user)  # The Gassit Way's own screen, never Frappe's
    except Exception:  # noqa: BLE001
        return None


# Seat-specific habits: matched on words in the member's seat or cadre.
SEAT_GUIDE = [
    (("visionary", "ceo"), ["Keep the vision clear and repeated: the vision and plan is yours to champion.",
                           "Bring new ideas to the list of problems, not straight to the team, so they are worked in order."]),
    (("integrator", "general manager"), ["Facilitate the Monday weekly meeting: start on time, keep to the agenda, end on time.",
                                        "Hold each role to its numbers and 90-day priorities; remove obstacles fast.",
                                        "Sign off each EOS step with the Visionary once its gate is met."]),
    (("sales", "marketing", "business development"), ["Log every business visit and new account the same day.",
                                                     "Tag each customer as a B2B type (hotel, restaurant, campus…) or reseller, so the B2B share is right."]),
    (("finance", "accounts", "cashier"), ["Post every payment on the day it is received, and reconcile against the bank.",
                                         "Cash collected and receivables are weekly numbers: they are only as good as the posting."]),
    (("logistics", "fleet", "driver", "dispatch"), ["Record every delivery in OyaSync with its order time and delivered time.",
                                                   "Report breakdowns and late deliveries as issues the same day."]),
    (("hub",), ["Put the hub on every sale and record every stock transfer, so tonnes by hub and stock balance."]),
    (("secretary", "compliance", "licens"), ["Own the licensing 90-day priorities and milestones, and flag any risk to them early."]),
    (("plant", "operations"), ["Keep plant stock right: count, post and report it every Sunday close."]),
]


def seat_habits(seat):
    seat = (seat or "").lower()
    out = []
    for words, habits in SEAT_GUIDE:
        if any(w in seat for w in words):
            out += habits
    return out


def welcome(mem, with_link=True, link=None):
    """The welcome email that goes with every invite: what The Gassit Way is, why, and a short
    operations guide tailored to the person's role (Leader, Board, Member) and role."""
    url = app_url()
    link = link or (_set_password_link(mem) if with_link else None)
    role, first, seat = mem.member_role, mem.member_name, mem.seat or ""

    if role in ("Leader", "Admin"):
        you = [f"You are on the leadership team{(' as ' + seat) if seat else ''}. We set the system up together first, step by step, then roll it out to everyone.",
               "Your input counts: before each session you give your views privately in the app; we bring them together and agree in the room.",
               "Once we agree them: own your weekly numbers each week and attend the weekly meeting: same day, same time, 90 minutes, on time.",
               "Every 90 days, once 90-day priorities are set: own yours, report each week on track or off track, and close each one done or not done.",
               "Always: raise problems openly, work them through together, and finish your 7-day actions within 7 days.",
               "What it asks of your time: one full day for each of three sessions in the next 3 months (Set-up Day, then two Vision Days about a month apart), "
               "a 90-minute meeting every week, and one day every quarter.",
               "Your role today stays as it is. On the Set-up Day we agree the structure first, then who sits in each role, together.",
               "When you sign in: take the 3-minute tour and say 'I'm in', vote for the Set-up Day date, vote for who facilitates it, "
               "read the documents on the session card, and give your private preparation before the day."]
    elif role == "Board":
        you = ["You are joining as a member of the Board. As the leadership team builds the vision, 90-day priorities and Weekly numbers, you will see it all.",
               "You will receive the weekly meeting summary and the quarterly review.",
               "You are not on the leadership team, so there are no votes, 90-day priorities or sign-offs for you. Raise anything you see as an issue."]
    else:
        you = [f"You are joining{(' as ' + seat) if seat else ''}. The leadership team has agreed our vision and how we run; now your department runs on The Gassit Way too.",
               "Weekly: enter your number by the weekly deadline, tick off your 7-day actions within 7 days, and join your team's weekly meeting.",
               "Always: if something is in the way, raise it as an issue in the app. That is how it gets fixed.",
               "Your manager will walk you through it in your first week."]
    habits = seat_habits(seat)

    lines = [
        f"Hi {first},", "",
        "Welcome to The Gassit Way: the app, and the habits, that run how Gassit works, now and for many years to come.", "",
        "WHY",
        "As Gassit grows, we need everyone to see the same plan, own a few clear numbers, and solve problems quickly and honestly. "
        "The Gassit Way is how we will do that. It is built on EOS, the Entrepreneurial Operating System from the book Traction.", "",
        "WHAT WE WILL BUILD TOGETHER",
        "Nothing is decided in advance. The leadership team will build each of these together, in the app and in our sessions, and agree it before we move on:",
        "- Our vision: core values, purpose, 10-year target and the plan to get there (the vision and plan).",
        "- The right structure, then the right people in each role (the Who does what chart).",
        "- 3 to 7 priorities every 90 days, each done or not done (90-day priorities).",
        "- A weekly pulse of numbers, so we spot problems early (the weekly numbers).",
        "- Meetings that solve real issues, and 7-day actions that get done.", "",
        "YOUR OPERATIONS GUIDE", *[f"- {x}" for x in you],
    ]
    if habits:
        lines += ["", "IN YOUR SEAT", *[f"- {x}" for x in habits]]
    lines += [
        "", "HOW WE ALL WORK",
        "- Be open and honest. Bad news early is good news: it gives us time to fix it.", "",
        "GET STARTED (10 minutes)",
        (f"1. Create your password: {link}" if link else
         f"1. You already have a password for {mem.email}: use it. If you have forgotten it, tap 'Forgot your password?' on the sign-in screen."),
        f"2. Sign in at {url} with {mem.email}",
        "3. Take the short welcome tour when you first sign in.",
        "4. On your phone: Android, open the link in Chrome and tap Install app. iPhone, open it in Safari, tap Share, then Add to Home Screen.",
        "5. In the app, tap your initials and turn on notifications, so reminders reach you with the Gassit name.",
        "6. Check your details on the Team page and tell us if anything is wrong.", "",
        "Questions? Reply to this email or message Lami or Tolu on WhatsApp.", "",
        "Welcome aboard,", "Tolu Akeredolu, for the Gassit leadership team",
    ]
    return "Welcome to The Gassit Way", "\n".join(lines)


def _email_html(text, extra=None):
    esc = frappe.utils.escape_html
    body = esc(text).replace("\n", "<br>")
    if extra:
        body += "<br><br><div style=\"background:#f3f6fa;border-radius:8px;padding:12px;font-size:14px\">" + esc(extra).replace("\n", "<br>") + "</div>"
    logo = get_url("/assets/gassit_traction/frontend/logo-mark.png")
    return (f'<div style="font-family:Arial,sans-serif;max-width:560px;margin:0 auto;color:#0a2540">'
            f'<img src="{logo}" alt="Gassit" width="72" style="display:block;margin:0 0 16px">'
            f'<p style="font-size:16px;line-height:1.5">{body}</p>'
            f'<p style="font-size:13px;color:#5b6b7c;margin-top:24px">The Gassit Way</p></div>')


def sender_address():
    """The bare email address the app sends from, e.g. way@mail.gassit.io."""
    import html
    import re as _re
    raw = html.unescape((frappe.db.get_single_value("Traction Settings", "email_from") or "").strip())
    m = _re.search(r"[^\s<>]+@[^\s<>]+", raw)
    return m.group(0) if m else "way@mail.gassit.io"


def send_email(s, to, subject, text, extra=None, attachments=None):
    """Send through Resend (API key in Traction Settings, or resend_api_key in the bench config).
    Falls back to Frappe's own email queue when no key is set. Returns the Resend email id."""
    key = s.get_password("resend_api_key", raise_exception=False) or frappe.conf.get("resend_api_key")
    if not key:
        frappe.sendmail(recipients=[to], subject=subject, message=_email_html(text, extra), now=True,
                        attachments=[{"fname": a["filename"], "fcontent": a["content"]} for a in (attachments or [])])
        return None
    import html
    sender = html.unescape((s.email_from or "").strip()) or "The Gassit Way <way@mail.gassit.io>"  # desk saves escape < >
    reply_to = html.unescape((s.email_reply_to or "").strip())
    payload = {"from": sender, "to": [to], "subject": subject,
               "html": _email_html(text, extra), "text": text + ("\n\n" + extra if extra else "")}
    if reply_to:
        payload["reply_to"] = reply_to
    if attachments:
        import base64
        payload["attachments"] = [{"filename": a["filename"], "content_type": a.get("content_type"),
                                   "content": base64.b64encode(a["content"].encode() if isinstance(a["content"], str) else a["content"]).decode()}
                                  for a in attachments]
    r = requests.post(RESEND, json=payload, headers={"Authorization": f"Bearer {key}"}, timeout=20)
    if r.status_code >= 300:
        raise Exception(r.text[:300])
    return r.json().get("id")


INVITE_V2 = "gassit_invite_v2"  # explains what The Gassit Way is; its button opens the create-password screen


def _send_whatsapp(s, number, template, name, text, link=None):
    token = s.get_password("whatsapp_token")
    first = (frappe.db.get_value("Traction Member", name, "member_name") or name).split(" ")[0]
    lang = {"code": s.whatsapp_template_language or "en"}
    if template == "custom":
        payload = {"messaging_product": "whatsapp", "to": number, "type": "text", "text": {"body": text[:4096]}}
    elif template == "invite" and link and "/traction/" in link:
        # New invite template; if Meta hasn't approved it (or it fails), fall back to the original one below
        payload = {"messaging_product": "whatsapp", "to": number, "type": "template",
                   "template": {"name": INVITE_V2, "language": lang, "components": [
                       {"type": "body", "parameters": [{"type": "text", "text": first}]},
                       {"type": "button", "sub_type": "url", "index": "0",
                        "parameters": [{"type": "text", "text": link.split("/traction/", 1)[-1]}]}]}}
        r = requests.post(f"{GRAPH}/{s.whatsapp_phone_number_id}/messages", json=payload,
                          headers={"Authorization": f"Bearer {token}"}, timeout=20)
        if r.status_code < 300:
            return r.json()["messages"][0]["id"]
        return _send_whatsapp(s, number, template, name, text)
    else:
        payload = {
            "messaging_product": "whatsapp", "to": number, "type": "template",
            "template": {"name": TEMPLATES[template][0], "language": lang,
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


@frappe.whitelist(allow_guest=True, methods=["POST"])
def resend_webhook():
    """Resend delivery events. Set the webhook URL to /api/method/gassit_traction.eos.messaging.resend_webhook"""
    data = frappe.request.get_json(silent=True) or {}
    status = {"email.delivered": "delivered", "email.opened": "read", "email.bounced": "failed"}.get(data.get("type", ""))
    _status((data.get("data") or {}).get("email_id"), status)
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
