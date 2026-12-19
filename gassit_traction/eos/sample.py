"""Gassit sample data for staging and demos ONLY. Never run on production.

    bench --site gassit-staging.fetolsa.app execute gassit_traction.eos.sample.load

Fills the team with seats, the EOS default Accountability Chart, clean-up items, session date
options, core processes and the 11 December V/TO draft. Production starts empty: all of this is
agreed by the team in the app and in the sessions."""
import frappe

MEMBERS = [
    # name, seat, role, entity, reports_to, email, status
    ("Tolu", "Visionary and CEO", "Admin", "Gassit Corporate", None, "", "Invited"),
    ("Lami", "General Manager", "Leader", "Gassit Corporate", "Tolu", "", "Invited"),
    ("Austyne", "Director, Sales and Marketing", "Leader", "Gassit B2B", "Tolu", "", "Invited"),
    ("Deolu", "Finance and strategy", "Leader", "Gassit Corporate", "Tolu", "", "Invited"),
    ("Omar", "Company Secretary", "Leader", "Gassit Corporate", "Tolu", "", "Invited"),
    ("Femi", "Director", "Board", "Gassit Corporate", None, "", "Invited"),
    ("Ezekiel", "Hubs manager", "Member", "Gassit Logistics", "Lami", "", "Held until roll-out"),
    ("Makinde", "Logistics and fleet", "Member", "Gassit Logistics", "Lami", "", "Held until roll-out"),
    ("Josephine", "Business development and marketing", "Member", "Gassit B2B", "Austyne", "", "Held until roll-out"),
    ("Zainab", "Accounts", "Member", "Gassit Corporate", "Lami", "", "Held until roll-out"),
    ("Subomi", "Cashier", "Member", "Gassit Epe", "Zainab", "", "Held until roll-out"),
    ("Mirabelle", "Cashier", "Member", "Gassit Epe", "Zainab", "", "Held until roll-out"),
]

# EOS default structure from Traction. No names until the structure is agreed.
SEATS = [
    ("Visionary", "Visionary", ["20 ideas", "Creative problem solving", "Big relationships", "Culture", "Research and development"]),
    ("Integrator", "Integrator", ["Lead, manage, hold accountable (LMA)", "Profit and loss, business plan", "Remove obstacles and barriers", "Special projects", ""]),
    ("Sales and Marketing", "Function", ["LMA", "Sales and revenue goal", "Selling", "Marketing", "Sales and marketing process"]),
    ("Operations", "Function", ["LMA", "Customer service", "Process management", "Making the product", "Providing the service"]),
    ("Finance", "Function", ["LMA", "Accounting", "Reporting", "IT", "HR and admin"]),
]

CLEANUP = [
    # title, owner, done by, verifier, due, proof
    ("No back-dating into last week after Monday 06:00 without a note", "Lami", "Everyone who posts", "Tolu", "2026-12-30", 0),
    ("LPG items in one group, sold in kg, with cylinder-size conversions", "Tolu", "Tolu", "Lami", "2026-12-30", 0),
    ("Sales between Gassit entities flagged as internal", "Deolu", "Deolu", "Tolu", "2026-12-30", 0),
    ("Physical stock count at the plant; system adjusted to match", "Lami", "Makinde", "Tolu", "2027-01-04", 0),
    ("Each hub a warehouse; hub on every sale; transfers recorded", "Lami", "Ezekiel", "Tolu", "2027-01-11", 0),
    ("Supplier purchases recorded with haulage cost", "Lami", "Lami", "Tolu", "2027-01-11", 0),
    ("Customers tagged B2B type or reseller; Bokku stores as addresses", "Austyne", "Josephine", "Lami", "2027-01-11", 0),
    ("Every delivery recorded with order time and delivered time", "Lami", "Makinde", "Tolu", "2027-01-18", 0),
    ("Unposted payments posted and reconciled; same-day posting after", "Deolu", "Zainab, Subomi, Mirabelle", "Tolu", "2027-02-26", 0),
    ("Auto numbers match Lami's figures for 2 past weeks, within 1%", "Tolu", "Tolu and Lami", "Lami", "2027-01-18", 1),
]

SESSIONS = [
    ("fd", "Focus Day", ["2026-12-22", "2026-12-23", "2026-12-29", "2026-12-30"]),
    ("v5", "Vision Building Day 1", ["2027-01-28", "2027-01-29", "2027-02-02"]),
    ("v6", "Vision Building Day 2", ["2027-02-25", "2027-02-26", "2027-03-02"]),
]

PROCESSES = [("Source", "Lami"), ("Fill", "Lami"), ("Dispatch", "Lami"), ("Deliver", "Lami"), ("Reorder", "Austyne")]



def load(commit=True):
    if "production" in (frappe.local.site or "") or frappe.db.get_single_value("Traction Settings", "is_production"):
        frappe.throw("Sample data is for staging only.")
    for name, seat, role, entity, to, email, status in MEMBERS:
        if frappe.db.exists("Traction Member", name):
            frappe.db.set_value("Traction Member", name, {"seat": seat, "entity": entity})
        else:
            frappe.get_doc({"doctype": "Traction Member", "member_name": name, "seat": seat, "member_role": role,
                            "entity": entity, "email": email, "status": status}).insert(ignore_permissions=True)
    for name, seat, role, entity, to, email, status in MEMBERS:
        if to and not frappe.db.get_value("Traction Member", name, "reports_to"):
            frappe.db.set_value("Traction Member", name, "reports_to", to)

    if not frappe.db.count("Accountability Seat"):
        for i, (t, kind, roles) in enumerate(SEATS):
            d = {"doctype": "Accountability Seat", "seat_name": t, "seat_kind": kind, "level": 1, "sort_order": i}
            for j, r in enumerate(roles):
                d[f"role_{j + 1}"] = r
            frappe.get_doc(d).insert(ignore_permissions=True)
        vis = frappe.db.get_value("Accountability Seat", {"seat_kind": "Visionary"})
        integ = frappe.db.get_value("Accountability Seat", {"seat_kind": "Integrator"})
        frappe.db.set_value("Accountability Seat", integ, "parent_seat", vis)
        for f in frappe.get_all("Accountability Seat", filters={"seat_kind": "Function"}, pluck="name"):
            frappe.db.set_value("Accountability Seat", f, "parent_seat", integ)

    if not frappe.db.count("Data Cleanup Item"):
        for t, o, by, vb, due, proof in CLEANUP:
            frappe.get_doc({"doctype": "Data Cleanup Item", "title": t, "owner_member": o, "done_by": by,
                            "verifier": vb, "due_date": due, "is_proof_check": proof}).insert(ignore_permissions=True)

    for key, kind, opts in SESSIONS:
        s = frappe.get_doc("EOS Session", key)
        if not s.options:
            for d in opts:
                s.append("options", {"option_date": d})
            s.save(ignore_permissions=True)

    if not frappe.db.count("Core Process"):
        for i, (t, o) in enumerate(PROCESSES):
            frappe.get_doc({"doctype": "Core Process", "title": t, "owner_member": o, "sort_order": i}).insert(ignore_permissions=True)

    v = frappe.get_single("VTO")
    if not v.purpose:
        # The 11 December 2026 draft, kept as reference until Vision Building Day 1 replaces it.
        v.purpose = "Make clean cooking gas reliable and affordable for every kitchen and business we serve."
        v.niche = "Last-mile LPG distribution to businesses from our own anchor plants and hubs, with delivery run by our own and partner fleets on our platform."
        v.ten_year_target = "100,000 t a year by 2036 (about 8,300 t a month); West Africa's number 1 last-mile LPG distributor."
        v.unique_1 = "Our own plant: secure supply and price"
        v.unique_2 = "A hub network that delivers fast"
        v.unique_3 = "Our platform for ordering, tracking and payment"
        v.proven_process = "Source, Fill, Dispatch, Deliver, Reorder"
        v.save(ignore_permissions=True)

    if commit:
        frappe.db.commit()
