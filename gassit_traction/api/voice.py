"""Voice answers and meeting recordings, transcribed on Gassit's own server (no third-party service).

- Audio is stored in the site's private folder (sites/<site>/private/gassit_audio), outside the file area the web
  server publishes, and only reachable through these methods.
- Transcription runs Whisper in its own Python environment (~/gw-whisper) under `nice`, on 2 CPU threads, one job at a
  time, so the live sites keep priority.
- Claude then turns a spoken answer into a written one, or drafts the 7-day actions, problems and headlines from a
  meeting. Nothing is added to the app until a person accepts it.
- Answer audio is deleted once transcribed; meeting audio is deleted after 30 days. Transcripts stay."""
import base64
import fcntl
import json
import os
import re
import subprocess

import frappe
from frappe.utils import add_days, now_datetime

from gassit_traction.eos.common import current_member, is_admin, is_leader, leaders, require_leader, session_label

ANSWER_MODEL, MEETING_MODEL = "medium.en", "small.en"
MAX_ANSWER_BYTES = 20 * 1024 * 1024
MAX_MEETING_BYTES = 500 * 1024 * 1024
MAX_CHUNK_BYTES = 8 * 1024 * 1024
KEEP_MEETING_AUDIO_DAYS = 30


def _dir():
    d = frappe.get_site_path("private", "gassit_audio")
    os.makedirs(d, exist_ok=True)
    return d


def _ext(mime):
    m = (mime or "").lower()
    return ".webm" if "webm" in m else ".ogg" if "ogg" in m else ".m4a" if ("mp4" in m or "aac" in m or "m4a" in m) else ".wav" if "wav" in m else ".audio"


def _decode(audio):
    try:
        return base64.b64decode((audio or "").split(",")[-1])
    except Exception:  # noqa: BLE001
        frappe.throw("The recording could not be read. Try again.")


def _whisper():
    py = frappe.conf.get("gassit_whisper_python") or "/home/frappe/gw-whisper/bin/python"
    script = frappe.conf.get("gassit_whisper_script") or os.path.join(os.path.dirname(py), "..", "transcribe.py")
    return py, os.path.abspath(script)


def participants(target, rec_name=None):
    """Who may see a meeting's notes and transcript. Team meetings: every leader (None). Meetings for named people
    ("meet:"): those invited, whoever started it, and anyone whose voice is in the recording."""
    if not (target or "").startswith("meet:"):
        return None
    ref = target[5:]
    from gassit_traction.api.hub import invitees
    who = set(invitees(ref)) | {frappe.db.get_value("Gassit Meeting", ref, "started_by")}
    if rec_name:
        who |= set(frappe.get_all("Gassit Recording", filters={"parent_recording": rec_name}, pluck="member"))
        who.add(frappe.db.get_value("Gassit Recording", rec_name, "member"))
    return {w for w in who if w}


def can_see(rec_target, rec_name, me):
    if is_admin(me):
        return True
    p = participants(rec_target, rec_name)
    return is_leader(me) if p is None else me in p


def _own(rec, allow_leaders_for_meetings=False):
    me = current_member()
    if rec.member == me or is_admin(me) or (allow_leaders_for_meetings and rec.kind == "Meeting" and can_see(rec.target, rec.name, me)):
        return me
    frappe.throw("Not yours.", frappe.PermissionError)


# ---------------- Answers by voice ----------------
@frappe.whitelist(methods=["POST"])
def answer_upload(session, question, audio, mime=None):
    me = require_leader()
    from gassit_traction.api.sessions import _require_session_step
    from gassit_traction.eos.claude import QUESTIONS
    _require_session_step(session)
    labels = dict(QUESTIONS.get(session, []))
    if question not in labels:
        frappe.throw("Unknown question.")
    s = frappe.db.get_value("EOS Session", session, ["session_date", "status", "session_type"], as_dict=True)
    if not s or not s.session_date or s.status != "Input":
        frappe.throw("Preparation for this session is not open.")
    if frappe.db.get_value("EOS Session Input", {"session": session, "member": me}, "submitted"):
        frappe.throw("Your preparation is already submitted.")
    data = _decode(audio)
    if not data or len(data) > MAX_ANSWER_BYTES:
        frappe.throw("The recording is empty or too long. Keep each answer under about 10 minutes.")
    rec = frappe.get_doc({"doctype": "Gassit Recording", "kind": "Answer", "member": me, "target": f"session:{session}",
                          "question_key": question, "title": labels[question][:140], "status": "Queued", "mime": (mime or "")[:60],
                          "model": ANSWER_MODEL, "bytes": len(data)}).insert(ignore_permissions=True)
    path = os.path.join(_dir(), rec.name + _ext(mime))
    with open(path, "wb") as f:
        f.write(data)
    rec.db_set("audio_path", path)
    _enqueue(rec.name)
    return {"name": rec.name}


@frappe.whitelist()
def answer_status(name):
    rec = frappe.get_doc("Gassit Recording", name)
    _own(rec)
    return {"name": rec.name, "status": rec.status, "question": rec.question_key, "text": rec.tidy or "", "error": rec.error or ""}


@frappe.whitelist()
def my_answers(session):
    me = current_member()
    return frappe.get_all("Gassit Recording", filters={"kind": "Answer", "member": me, "target": f"session:{session}",
                                                       "creation": [">", add_days(now_datetime(), -2)]},
                          fields=["name", "status", "question_key as question", "tidy as text", "error"], order_by="creation asc")


# ---------------- Meetings ----------------
def _check_target(target):
    kind, _, ref = (target or "").partition(":")
    if target == "l10:weekly":
        return "Weekly meeting"
    if kind == "l10" and frappe.db.exists("L10 Meeting", ref):
        return f"Weekly meeting of {frappe.utils.formatdate(frappe.db.get_value('L10 Meeting', ref, 'meeting_date') or now_datetime(), 'd MMM yyyy')}"
    if kind == "meet" and frappe.db.exists("Gassit Meeting", ref):
        g = frappe.db.get_value("Gassit Meeting", ref, ["title", "status"], as_dict=True)
        return g.title if g.status == "Scheduled" else "Problem: " + g.title
    if kind == "room" and ref == "leadership":
        return "Leadership room"
    if kind == "session" and frappe.db.exists("EOS Session", ref):
        return session_label(frappe.db.get_value("EOS Session", ref, "session_type"))
    frappe.throw("Unknown meeting.")


@frappe.whitelist(methods=["POST"])
def meeting_start(target):
    me = require_leader()
    from gassit_traction.eos.common import resolve_target
    target = resolve_target(target)
    title = _check_target(target)
    live = frappe.get_all("Gassit Recording", filters={"kind": "Meeting", "target": target, "status": "Recording"}, fields=["name", "member"])
    if live:
        frappe.throw(f"{live[0].member} is already recording this meeting. One device records for everyone.")
    rec = frappe.get_doc({"doctype": "Gassit Recording", "kind": "Meeting", "member": me, "target": target, "title": title,
                          "status": "Recording", "model": MEETING_MODEL, "chunks": 0, "bytes": 0}).insert(ignore_permissions=True)
    return {"name": rec.name}


@frappe.whitelist(methods=["POST"])
def meeting_chunk(name, seq, audio, mime=None):
    rec = frappe.get_doc("Gassit Recording", name)
    _own(rec)
    if rec.status != "Recording":
        frappe.throw("This recording has stopped.")
    seq = int(seq)
    if seq < (rec.chunks or 0):
        return {"chunks": rec.chunks}  # already have it (a retry after a dropped connection)
    if seq > (rec.chunks or 0):
        frappe.throw(f"Missing part {rec.chunks}. Send it first.")
    data = _decode(audio)
    if not data or len(data) > MAX_CHUNK_BYTES or (rec.bytes or 0) + len(data) > MAX_MEETING_BYTES:
        frappe.throw("This part is empty or the recording is too long.")
    path = rec.audio_path or os.path.join(_dir(), rec.name + _ext(mime))
    with open(path, "ab") as f:  # MediaRecorder parts of one recording join into one valid file
        f.write(data)
    frappe.db.set_value("Gassit Recording", name, {"audio_path": path, "mime": (mime or rec.mime or "")[:60],
                                                    "chunks": seq + 1, "bytes": (rec.bytes or 0) + len(data)}, update_modified=False)
    return {"chunks": seq + 1}


@frappe.whitelist(methods=["POST"])
def meeting_stop(name, model=None):
    rec = frappe.get_doc("Gassit Recording", name)
    _own(rec)
    if rec.status != "Recording":
        return {"status": rec.status}
    if not rec.bytes:
        rec.db_set({"status": "Failed", "error": "Nothing was recorded."})
        return {"status": "Failed"}
    rec.db_set({"status": "Queued", "model": "medium.en" if model == "medium" else MEETING_MODEL})
    _enqueue(rec.name)
    return {"status": "Queued"}


@frappe.whitelist()
def meetings(target):
    me = require_leader()
    rows = [r for r in frappe.get_all("Gassit Recording", filters={"kind": "Meeting", "target": target},
                                      fields=["name", "member", "title", "status", "duration", "creation", "notes", "accepted", "error", "bytes", "model"],
                                      order_by="creation desc", limit=10) if can_see(target, r.name, me)]
    for r in rows:
        r.notes = json.loads(r.notes) if r.notes else None
        r.accepted = json.loads(r.accepted) if r.accepted else []
    return rows


@frappe.whitelist()
def transcript(name):
    rec = frappe.get_doc("Gassit Recording", name)
    _own(rec, allow_leaders_for_meetings=True)
    return {"title": rec.title, "text": rec.transcript or ""}


@frappe.whitelist(methods=["POST"])
def meeting_dismiss(name):
    """The rest of the drafted items are not needed: clear them from the review."""
    require_leader()
    rec = frappe.get_doc("Gassit Recording", name)
    _own(rec, allow_leaders_for_meetings=True)
    n = json.loads(rec.notes or "{}")
    rec.db_set("accepted", json.dumps([i["id"] for k in ("todos", "issues", "headlines") for i in (n.get(k) or [])]))
    return True


@frappe.whitelist(methods=["POST"])
def meeting_accept(name, items):
    """Add the chosen draft items to the app: 7-day actions, problems to solve, headlines."""
    me = require_leader()
    rec = frappe.get_doc("Gassit Recording", name)
    _own(rec, allow_leaders_for_meetings=True)
    if rec.kind != "Meeting" or rec.status != "Done":
        frappe.throw("These notes are not ready.")
    from gassit_traction.eos.common import resolve_target
    kind, _, ref = resolve_target(rec.target).partition(":")
    L = leaders()
    done = json.loads(rec.accepted or "[]")
    new = []
    added = 0
    for it in frappe.parse_json(items) or []:
        t, text = it.get("type"), (it.get("text") or "").strip()
        if not text or it.get("id") in done:
            continue
        owner = it.get("owner") if it.get("owner") in L else me
        if t == "todo":
            frappe.get_doc({"doctype": "EOS Todo", "title": text[:140], "owner_member": owner, "status": "Open",
                            "due_date": it.get("due") or add_days(now_datetime().date(), 7),
                            "from_meeting": ref if kind == "l10" else None}).insert(ignore_permissions=True)
        elif t == "issue":
            frappe.get_doc({"doctype": "EOS Issue", "title": text[:140], "owner_member": owner, "raised_by": me,
                            "source": "Meeting recording", "list_type": "Leadership", "details": it.get("details")}).insert(ignore_permissions=True)
        elif t == "headline" and kind == "l10":
            m = frappe.get_doc("L10 Meeting", ref)
            m.append("headlines", {"kind": it.get("kind") if it.get("kind") in ("Good news", "Customer", "Employee") else "Good news",
                                   "text": text[:240], "by_member": owner})
            m.save(ignore_permissions=True)
        else:
            continue
        done.append(it.get("id"))
        added += 1
        new.append({"todo": "7-day action", "issue": "Problem", "headline": "Headline"}[t] + f": {text[:120]}" + (f" ({owner})" if t != "headline" else ""))
    rec.db_set("accepted", json.dumps(done))
    if new:
        from gassit_traction.eos import activity
        p = participants(rec.target, rec.name)
        activity.tell(f"{me} added from the {rec.title} recording:\n" + "\n".join(f"- {x}" for x in new), actor=me, url="/traction/#todos",
                      only=sorted(p) if p is not None else None)
    return {"added": added}


# ---------------- The job ----------------
def _enqueue(name):
    frappe.enqueue("gassit_traction.api.voice.process", queue="long", timeout=5 * 3600, enqueue_after_commit=True, name=name,
                   job_id=f"gassit-voice-{name}")


def _run_whisper(path, model, nbytes):
    """Transcribe one audio file with the server's own Whisper. The caller holds the transcription lock."""
    py, script = _whisper()
    out = path + ".json"
    hours = max(1, int((nbytes or 0) / (12 * 1024 * 1024)) + 1)  # ~12 MB of Opus per hour of audio
    subprocess.run(["nice", "-n", "19", py, script, path, out, model or MEETING_MODEL],
                   check=True, timeout=hours * 3 * 3600, capture_output=True)
    res = json.load(open(out))
    os.remove(out)
    return res


def _lock():
    lock = open(os.path.join(_dir(), ".transcribe.lock"), "w")
    fcntl.flock(lock, fcntl.LOCK_EX)  # one transcription at a time on this server
    return lock


def _fail(name, e):
    frappe.db.rollback()
    err = getattr(e, "stderr", b"") or b""
    msg = (err.decode(errors="ignore")[-400:] if isinstance(err, bytes) else str(err)[-400:]) or str(e)[:400]
    frappe.db.set_value("Gassit Recording", name, {"status": "Failed", "error": msg}); frappe.db.commit()
    frappe.log_error(title=f"Gassit Way: transcription of {name} failed", message=msg)


def process(name):
    rec = frappe.get_doc("Gassit Recording", name)
    if rec.status not in ("Queued", "Failed"):
        return
    if rec.kind == "Meeting" and rec.mode == "Call":
        return process_call(name)
    lock = _lock()
    try:
        rec.db_set("status", "Transcribing"); frappe.db.commit()
        res = _run_whisper(rec.audio_path, rec.model, rec.bytes)
        rec.db_set({"transcript": res.get("text", ""), "duration": res.get("duration"), "took": res.get("seconds"),
                    "status": "Tidying"}); frappe.db.commit()
        if rec.kind == "Answer":
            rec.db_set("tidy", _tidy(rec, res.get("text", "")))
            try:
                os.remove(rec.audio_path)  # the spoken answer is not kept once it is written down
                rec.db_set("audio_path", "")
            except OSError:
                pass
        else:
            rec.db_set("notes", json.dumps(_notes(rec, res.get("segments", []))))
        rec.db_set({"status": "Done", "error": ""}); frappe.db.commit()
        _tell(rec)
    except Exception as e:  # noqa: BLE001
        _fail(name, e)
    finally:
        fcntl.flock(lock, fcntl.LOCK_UN)
        lock.close()


def process_call(name):
    """A meeting held in the app: every phone recorded its own voice. Transcribe each, then merge by time with names."""
    import time
    rec = frappe.get_doc("Gassit Recording", name)
    # Give phones up to 10 minutes to finish sending their last parts
    for _ in range(60):
        if not frappe.db.count("Gassit Recording", {"parent_recording": name, "kind": "Track", "status": "Recording"}):
            break
        time.sleep(10)
        frappe.db.rollback()  # see fresh rows
    tracks = frappe.get_all("Gassit Recording", filters={"parent_recording": name, "kind": "Track", "bytes": [">", 0]},
                            fields=["name", "member", "audio_path", "bytes", "started_at"], order_by="started_at asc")
    lock = _lock()
    try:
        rec.db_set("status", "Transcribing"); frappe.db.commit()
        segs, took = [], 0
        t0 = min([t.started_at for t in tracks if t.started_at] or [rec.started_at or 0])
        for t in tracks:
            if not (t.audio_path and os.path.exists(t.audio_path)):
                continue
            res = _run_whisper(t.audio_path, rec.model, t.bytes)
            took += res.get("seconds") or 0
            frappe.db.set_value("Gassit Recording", t.name, {"transcript": res.get("text", ""), "duration": res.get("duration"),
                                                              "status": "Done"}, update_modified=False)
            off = (t.started_at or t0) - t0
            for p in res.get("segments", []):
                segs.append({"start": p["start"] + off, "end": p["end"] + off, "text": p["text"], "who": t.member})
        segs.sort(key=lambda p: p["start"])
        text = "\n".join(f"{p['who']}: {p['text']}" for p in segs)
        rec.db_set({"transcript": text, "duration": max([p["end"] for p in segs] or [0]), "took": took, "status": "Tidying"})
        frappe.db.commit()
        rec.db_set("notes", json.dumps(_notes(rec, segs)))
        rec.db_set({"status": "Done", "error": ""}); frappe.db.commit()
        _tell(rec)
    except Exception as e:  # noqa: BLE001
        _fail(name, e)
    finally:
        fcntl.flock(lock, fcntl.LOCK_UN)
        lock.close()


def _tidy(rec, text):
    if not text.strip():
        return ""
    from gassit_traction.eos.claude import ask
    out = ask("A leader at Gassit, a Lagos LPG distributor, answered this preparation question by voice note:\n"
              f"Question: {rec.title}\n\nTranscript (automatic, may have mistakes):\n{text}\n\n"
              "Write it as their written answer. Keep their meaning, their points and their own words where you can. "
              "Remove filler and repetition, fix obvious transcription mistakes, and add nothing they did not say. "
              "First person, British spelling, plain words. Return only the answer.", max_tokens=1500)
    return out or text


def _notes(rec, segments):
    from gassit_traction.eos.claude import ask
    stamped = "\n".join(f"[{int(p['start'] // 60):02d}:{int(p['start'] % 60):02d}] " + (f"{p['who']}: " if p.get("who") else "") + p["text"]
                         for p in segments)
    L = leaders()
    prompt = ("This is the automatic transcript of a Gassit leadership meeting (Gassit is a Lagos LPG distributor running EOS). "
              f"Meeting: {rec.title}. Leaders: {', '.join(L)}.\n\nTranscript:\n{stamped[:180000]}\n\n"
              "Draft notes for the team to check. Include only what was actually said; never invent owners, dates or numbers. "
              "Where lines start with a name, that person was speaking. "
              "7-day actions: specific things someone agreed to do, with the owner if named or if the speaker took it on (use a leader's name exactly as listed). "
              "Problems to solve: issues raised that were not resolved. Headlines: good news, customer or employee news shared. "
              "British spelling, short lines.\n"
              'Return only JSON: {"summary":"3 to 5 sentences","todos":[{"text":"","owner":"","when":"mm:ss"}],'
              '"issues":[{"text":"","owner":"","details":"","when":"mm:ss"}],"headlines":[{"text":"","kind":"Good news|Customer|Employee","owner":"","when":"mm:ss"}]}')
    text = ask(prompt, max_tokens=4000, timeout=300) or ""
    m = re.search(r"\{.*\}", text, re.S)
    try:
        out = json.loads(m.group(0)) if m else {}
    except ValueError:
        out = {}
    clean = {"summary": str(out.get("summary") or "")[:2000]}
    n = 0
    for key, typ in (("todos", "todo"), ("issues", "issue"), ("headlines", "headline")):
        clean[key] = []
        for it in (out.get(key) or [])[:30]:
            n += 1
            clean[key].append({"id": f"{typ}-{n}", "type": typ, "text": str(it.get("text") or "")[:240],
                               "owner": it.get("owner") if it.get("owner") in L else "", "details": str(it.get("details") or "")[:500],
                               "kind": it.get("kind"), "when": str(it.get("when") or "")[:8]})
    if not text:
        clean["summary"] = "The transcript is ready. Claude could not draft the notes, so read the transcript and add actions by hand."
    return clean


def _tell(rec):
    try:
        from gassit_traction.eos.push import send_push
        if rec.kind == "Answer":
            send_push(rec.member, "Your voice answer is ready", f"Check it and edit if needed: {rec.title[:80]}", url="/traction/#team")
        else:
            send_push(rec.member, "Meeting notes are ready", f"{rec.title}: check the actions and problems before adding them.", url="/traction/")
    except Exception:  # noqa: BLE001
        pass


def purge_old_audio():
    """Daily: meeting audio older than 30 days is deleted; transcripts and notes stay."""
    for r in frappe.get_all("Gassit Recording", filters={"kind": "Meeting", "audio_path": ["is", "set"],
                                                         "creation": ["<", add_days(now_datetime(), -KEEP_MEETING_AUDIO_DAYS)]},
                            fields=["name", "audio_path"]):
        try:
            if r.audio_path and os.path.exists(r.audio_path):
                os.remove(r.audio_path)
        except OSError:
            continue
        frappe.db.set_value("Gassit Recording", r.name, "audio_path", "", update_modified=False)
