"""Meetings held inside The Gassit Way: an audio call on Gassit's own LiveKit server.

Each meeting (a weekly meeting or a session) has one room. Leaders join from the app; the facilitator (or the
Visionary, Integrator or Admin) can mute people and start or stop the recording. While recording, every phone
records its own voice and sends it to Gassit's server, so the transcript knows who said what."""
import time

import frappe
import requests

from gassit_traction.eos.common import current_member, is_approver, is_leader, leaders, require_leader


def _cfg():
    s = frappe.get_single("Traction Settings")
    url, key = (s.livekit_url or "").strip(), (s.livekit_api_key or "").strip()
    secret = s.get_password("livekit_api_secret", raise_exception=False) if s.livekit_api_key else None
    if not (url and key and secret):
        frappe.throw("Meeting calls are not set up yet.")
    return url, key, secret, (s.livekit_api_url or "http://127.0.0.1:7880").rstrip("/")


def _room(target):
    from gassit_traction.api.voice import _check_target
    title = _check_target(target)
    return "gassit-" + target.replace(":", "-"), title


def _facilitator(target, me):
    kind, _, ref = target.partition(":")
    if is_approver(me) or kind in ("room", "meet"):  # in a problem meeting any leader can record or mute
        return True
    if kind == "l10":
        return frappe.db.get_single_value("Traction Settings", "l10_facilitator") == me
    if kind == "session":
        return frappe.db.get_value("EOS Session", ref, "facilitator") == me
    return False


def _jwt(key, secret, identity, name, grants, ttl=6 * 3600):
    import jwt
    now = int(time.time())
    return jwt.encode({"iss": key, "sub": identity, "name": name, "nbf": now - 10, "exp": now + ttl, "video": grants},
                      secret, algorithm="HS256")


def _active(target):
    r = frappe.get_all("Gassit Recording", filters={"kind": "Meeting", "mode": "Call", "target": target, "status": "Recording"},
                       fields=["name", "member", "started_at"], limit=1)
    return r[0] if r else None


def _allowed(target):
    """Leaders join any call; anyone else only the calls of meetings they were invited to."""
    me = current_member()
    if me and is_leader(me):
        return me
    if me and (target or "").startswith("meet:"):
        from gassit_traction.api.hub import invitees
        if me in invitees(target[5:]):
            return me
    frappe.throw("This call is for the leadership team and invited people.", frappe.PermissionError)


@frappe.whitelist()
def enabled():
    s = frappe.get_single("Traction Settings")
    return bool(s.livekit_url and s.livekit_api_key)


@frappe.whitelist(methods=["POST"])
def join(target):
    from gassit_traction.eos.common import resolve_target
    target = resolve_target(target)
    me = _allowed(target)
    url, key, secret, _ = _cfg()
    room, title = _room(target)
    fac = _facilitator(target, me)
    token = _jwt(key, secret, me, me, {"room": room, "roomJoin": True, "canPublish": True, "canSubscribe": True,
                                       "canPublishData": True, "canPublishSources": ["microphone", "screen_share", "screen_share_audio"]})
    _announce(target, room, title, me)
    return {"url": url, "token": token, "room": room, "title": title, "me": me, "facilitator": fac, "recording": _active(target)}


WHERE = {"l10": "#l10", "room": "#home", "session": "#team", "meet": "#home"}


def _announce(target, room, title, me):
    """First one in: a phone notification to the other leaders, which opens the meeting when tapped."""
    try:
        _, key, secret, api = _cfg()
        admin = _jwt(key, secret, me, me, {"room": room, "roomAdmin": True}, ttl=60)
        r = requests.post(f"{api}/twirp/livekit.RoomService/ListParticipants", json={"room": room},
                          headers={"Authorization": f"Bearer {admin}"}, timeout=5)
        if r.status_code < 300 and r.json().get("participants"):
            return  # others are already in
        if frappe.cache().get_value(f"gw-call-ann:{room}", expires=True):
            return  # announced in the last few minutes
        frappe.cache().set_value(f"gw-call-ann:{room}", 1, expires_in_sec=600)
        kind, _, ref = target.partition(":")
        where = "#vto" if kind == "session" and ref in ("v5", "v6") else "#quarter" if kind == "session" and ref.startswith("q") else WHERE.get(kind, "")
        from gassit_traction.eos.push import send_push
        for m in leaders():
            if m != me:
                send_push(m, f"{me} is in the {title}", "Tap to join the call.", url=f"/traction/{where}")
    except Exception:  # noqa: BLE001
        frappe.log_error(title="Gassit Way: call announcement failed")


@frappe.whitelist()
def status(target):
    """Who is in this meeting's call right now (empty when nobody is)."""
    from gassit_traction.eos.common import resolve_target
    target = resolve_target(target)
    _allowed(target)
    try:
        _, key, secret, api = _cfg()
    except Exception:  # noqa: BLE001
        return {"in": [], "recording": False}
    room, _ = _room(target)
    tok = _jwt(key, secret, "status", "status", {"room": room, "roomAdmin": True}, ttl=60)
    try:
        r = requests.post(f"{api}/twirp/livekit.RoomService/ListParticipants", json={"room": room},
                          headers={"Authorization": f"Bearer {tok}"}, timeout=5)
        people = [p.get("name") or p.get("identity") for p in (r.json().get("participants") or [])] if r.status_code < 300 else []
    except Exception:  # noqa: BLE001
        people = []
    return {"in": people, "recording": bool(_active(target))}


@frappe.whitelist(methods=["POST"])
def mute(target, identity, track_sid):
    me = require_leader()
    from gassit_traction.eos.common import resolve_target
    target = resolve_target(target)
    if not _facilitator(target, me):
        frappe.throw("Only the facilitator can mute others.")
    _, key, secret, api = _cfg()
    room, _ = _room(target)
    admin = _jwt(key, secret, me, me, {"room": room, "roomAdmin": True}, ttl=120)
    r = requests.post(f"{api}/twirp/livekit.RoomService/MutePublishedTrack", json={"room": room, "identity": identity, "track_sid": track_sid, "muted": True},
                      headers={"Authorization": f"Bearer {admin}"}, timeout=10)
    if r.status_code >= 300:
        frappe.throw("The call server did not accept that.")
    return True


# ---------------- Recording a call ----------------
@frappe.whitelist(methods=["POST"])
def record_start(target):
    me = require_leader()
    from gassit_traction.eos.common import resolve_target
    target = resolve_target(target)
    if not _facilitator(target, me):
        frappe.throw("Only the facilitator starts the recording.")
    _, title = _room(target)
    a = _active(target)
    if a:
        return {"name": a.name}
    rec = frappe.get_doc({"doctype": "Gassit Recording", "kind": "Meeting", "mode": "Call", "member": me, "target": target,
                          "title": title, "status": "Recording", "model": "small.en", "started_at": time.time()}).insert(ignore_permissions=True)
    return {"name": rec.name}


@frappe.whitelist(methods=["POST"])
def track_start(parent):
    """A phone in the call starts recording its own voice for this meeting."""
    p = frappe.db.get_value("Gassit Recording", parent, ["kind", "mode", "status", "target"], as_dict=True)
    me = _allowed(p.target if p else "")
    if not p or p.mode != "Call" or p.status != "Recording":
        frappe.throw("This meeting is not being recorded.")
    old = frappe.db.get_value("Gassit Recording", {"parent_recording": parent, "member": me, "kind": "Track", "status": "Recording"})
    if old:  # rejoined: finish the earlier part, start a new one
        frappe.db.set_value("Gassit Recording", old, "status", "Queued")
    rec = frappe.get_doc({"doctype": "Gassit Recording", "kind": "Track", "mode": "Call", "member": me, "target": p.target,
                          "parent_recording": parent, "title": f"{me}'s voice", "status": "Recording", "chunks": 0, "bytes": 0,
                          "started_at": time.time()}).insert(ignore_permissions=True)
    return {"name": rec.name}


@frappe.whitelist(methods=["POST"])
def track_stop(name):
    rec = frappe.get_doc("Gassit Recording", name)
    if rec.member != current_member() or rec.kind != "Track":
        frappe.throw("Not yours.", frappe.PermissionError)
    if rec.status == "Recording":
        rec.db_set("status", "Queued")
    return True


@frappe.whitelist(methods=["POST"])
def record_stop(name):
    me = require_leader()
    rec = frappe.get_doc("Gassit Recording", name)
    if rec.mode != "Call" or not _facilitator(rec.target, me):
        frappe.throw("Only the facilitator stops the recording.")
    if rec.status != "Recording":
        return {"status": rec.status}
    rec.db_set("status", "Queued")
    from gassit_traction.api.voice import _enqueue
    _enqueue(rec.name)
    return {"status": "Queued"}


# ---------------- Guests: someone outside the team joins one meeting's call from a link ----------------
@frappe.whitelist(methods=["POST"])
def guest_link(target):
    """A link anyone can open to join this meeting's call by name, until an hour after it ends."""
    import json
    from gassit_traction.eos.common import resolve_target
    target = resolve_target(target)
    me = _allowed(target)
    if not (is_leader(me)):
        frappe.throw("Only the leadership team invites guests.")
    until = frappe.utils.add_to_date(frappe.utils.now_datetime(), hours=6)
    if target.startswith("meet:"):
        end = frappe.db.get_value("Gassit Meeting", target[5:], "scheduled_end")
        if end:
            until = max(until, frappe.utils.add_to_date(end, hours=1))
    elif target.startswith("session:"):
        d, e = frappe.db.get_value("EOS Session", target[8:], ["session_date", "end_time"]) or (None, None)
        if d and e:
            until = max(until, frappe.utils.add_to_date(frappe.utils.get_datetime(f"{d} {e}"), hours=1))
    k = frappe.generate_hash(length=24)
    frappe.db.set_default(f"gw_guest_{k}", json.dumps({"target": target, "by": me, "until": str(until)}))
    from gassit_traction.eos.messaging import app_url
    base = app_url().split("/traction")[0]
    return {"url": f"{base}/traction/guest?k={k}", "until": str(until)[:16]}


@frappe.whitelist(allow_guest=True, methods=["POST"])
def guest_join(k, name):
    import json, re
    raw = frappe.db.get_default(f"gw_guest_{(k or '')[:40]}")
    if not raw:
        frappe.throw("This link is not valid.")
    d = json.loads(raw)
    if str(frappe.utils.now_datetime()) > d["until"]:
        frappe.throw("This link has expired. Ask for a new one.")
    name = re.sub(r"[^\w .'-]", "", (name or "")).strip()[:40]
    if len(name) < 2:
        frappe.throw("Type your name.")
    url, key, secret, _ = _cfg()
    room, title = _room(d["target"])
    ident = "guest-" + frappe.generate_hash(length=8)
    token = _jwt(key, secret, ident, f"{name} (guest)", {"room": room, "roomJoin": True, "canPublish": True, "canSubscribe": True,
                                                       "canPublishData": False, "canPublishSources": ["microphone"]}, ttl=4 * 3600)
    try:
        from gassit_traction.eos import activity
        activity.tell(f"{name} joined the {title} call as a guest.", url="/traction/#home", only=[d["by"]])
    except Exception:  # noqa: BLE001
        pass
    return {"url": url, "token": token, "title": title}
