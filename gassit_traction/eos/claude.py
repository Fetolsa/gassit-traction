"""Bring the leaders' private answers together with Claude, server-side.
The API key stays in Traction Settings; the browser never sees it."""
import json
import re

import frappe
import requests

from gassit_traction.eos.common import leaders

API = "https://api.anthropic.com/v1/messages"

QUESTIONS = {
    "fd": [
        ("ceiling", "What is holding Gassit back right now? What stops us growing faster?"),
        ("issues", "Your top issues for the leadership team to solve (one per line)"),
        ("roles", "Lami's staff roles document: what is wrong, missing or unclear?"),
        ("value", "Where do you add the most value to Gassit today?"),
        ("numbers", "3 to 5 numbers you would look at every week to know Gassit is on track (one per line)"),
        ("q1", "What must get done in the first 90 days of 2027? (one per line)"),
    ],
    "v5": [
        ("clone", "Name 3 people at Gassit you would clone, and what makes them great"),
        ("cv", "Core values you propose (3 to 7, one per line)"),
        ("purpose", "Purpose, cause, passion"),
        ("niche", "Our niche"),
        ("t10", "10-year target"),
        ("tm", "Target market"),
        ("u3", "3 uniques (one per line)"),
        ("pp", "Proven process"),
        ("guar", "Guarantee"),
    ],
    "v6": [
        ("y3", "3-year picture: date, revenue, profit, numbers"),
        ("y3look", "What does Gassit look like in 3 years? (one per line)"),
        ("y1", "1-year plan: date, revenue, profit, numbers"),
        ("goals", "Goals for the year (3 to 7, one per line)"),
        ("lti", "Long-term issues (one per line)"),
    ],
}

SHAPES = {
    "fd": '{"ceiling":["themes in their words"],"issues":["one clear issue per line, duplicates merged"],"roles":["points on the roles document"],"numbers":["candidate weekly numbers, one per line"],"q1":["candidate priorities for Q1"]}',
    "v5": '{"cv":["3 to 7 short core values"],"purpose":"","niche":"","t10":"","tm":"","u3":["","",""],"pp":"","guar":""}',
    "v6": '{"y3":{"date":"","rev":"","profit":"","meas":"","look":["3 to 7 lines"]},"y1":{"date":"","rev":"","profit":"","meas":"","goals":["3 to 7 goals"]},"lti":["long-term issues"]}',
}


def build_prompt(session_key):
    answers = []
    for m in leaders():
        inp = frappe.db.get_value("EOS Session Input", {"session": session_key, "member": m}, "answers")
        a = frappe.parse_json(inp) if inp else {}
        seat = frappe.db.get_value("Traction Member", m, "seat")
        answers.append({"leader": m, "seat": seat, "answers": {label: a.get(k, "") for k, label in QUESTIONS[session_key]}})
    what = {"fd": "Set-up Day preparation questions (what holds Gassit back, top issues, the staff roles draft, where each adds value, weekly numbers, Q1 priorities)",
            "v5": "Vision Day 1 questions (core values, core focus, 10-year target, marketing strategy)",
            "v6": "Vision Day 2 questions (3-year picture, 1-year plan, long-term issues)"}[session_key]
    return (
        "You are helping the leadership team of Gassit, a Lagos LPG distributor, run EOS from the book Traction by Gino Wickman. "
        f"Each leader answered the {what} privately. Bring their answers together as a pre-read for their session. "
        "Do not decide for them: where they differ, state the question the team must settle and each person's view, and leave that draft field empty. "
        "Use their own words where you can, follow EOS rules (3 to 7 core values; core focus is purpose plus niche; exactly 3 uniques; 3 to 7 goals), "
        "and never invent numbers nobody gave. British spelling, plain words, short lines.\n\n"
        f"Answers (JSON):\n{json.dumps(answers, ensure_ascii=False)}\n\n"
        'Return only JSON in this shape: {"agree":[{"area":"","text":""}],"differ":[{"area":"","question":"","views":[{"who":"","view":""}]}],'
        f'"draft":{SHAPES[session_key]}}}'
    )


def synthesise(session_key):
    s = frappe.get_single("Traction Settings")
    key = s.get_password("anthropic_api_key", raise_exception=False)
    if not key:
        frappe.throw("Add the Anthropic API key in Traction Settings first.")
    r = requests.post(
        API,
        headers={"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
        json={"model": s.claude_model or "claude-sonnet-5-5", "max_tokens": 4000,
              "messages": [{"role": "user", "content": build_prompt(session_key)}]},
        timeout=120,
    )
    if r.status_code >= 300:
        frappe.log_error(r.text[:2000], "Gassit Claude synthesis failed")
        frappe.throw("Claude could not bring the answers together. Try again in a minute.")
    text = "".join(b.get("text", "") for b in r.json().get("content", []) if b.get("type") == "text")
    m = re.search(r"\{.*\}", text, re.S)
    out = json.loads(m.group(0)) if m else None
    if not (out and isinstance(out.get("agree"), list) and isinstance(out.get("differ"), list) and isinstance(out.get("draft"), dict)):
        frappe.throw("Claude's answer was not in the expected shape. Try again.")
    out["agree"], out["differ"] = out["agree"][:12], out["differ"][:12]
    return out


def ask(prompt, max_tokens=2000, timeout=180):
    """One plain Claude call. Returns the text, or None if no key is set or the call fails."""
    s = frappe.get_single("Traction Settings")
    key = s.get_password("anthropic_api_key", raise_exception=False)
    if not key:
        return None
    try:
        r = requests.post(API, headers={"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
                          json={"model": s.claude_model or "claude-sonnet-5-5", "max_tokens": max_tokens,
                                "messages": [{"role": "user", "content": prompt}]}, timeout=timeout)
        if r.status_code >= 300:
            frappe.log_error(r.text[:2000], "Gassit Claude call failed")
            return None
        return "".join(b.get("text", "") for b in r.json().get("content", []) if b.get("type") == "text").strip()
    except Exception:  # noqa: BLE001
        frappe.log_error(title="Gassit Claude call failed")
        return None
