"""Stop ERPNext approval (workflow action) emails to chosen addresses, without changing their roles.

Frappe sends a "Workflow Action" email to every user whose role can act on a Purchase Receipt or Purchase
Invoice. For each such document we add an Email Unsubscribe row for the muted addresses, which Frappe's email
queue honours. Only emails about that document are affected; everything else (password resets etc.) still goes.

Muted addresses live in the site config:  bench --site <site> set-config gassit_muted_workflow_emails '["a@x", "b@y"]' --parse
"""
import frappe


def muted():
    v = frappe.conf.get("gassit_muted_workflow_emails") or []
    return [e.strip().lower() for e in v if isinstance(e, str) and e.strip()]


def mute_workflow_emails(doc, method=None):
    emails = muted()
    if not emails or not doc.name or doc.is_new() and not doc.name:
        return
    for e in emails:
        f = {"email": e, "reference_doctype": doc.doctype, "reference_name": doc.name}
        if not frappe.db.exists("Email Unsubscribe", f):
            frappe.get_doc({"doctype": "Email Unsubscribe", **f, "global_unsubscribe": 0}).insert(ignore_permissions=True)
