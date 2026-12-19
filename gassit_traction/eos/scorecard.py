"""Scorecard: week helpers, readiness, ERPNext auto-fill and entry validation.

Auto measurables name a function in `auto_method`, called as fn(week_start, week_end) -> float.
The functions below cover the Focus Day sample measurables; adjust the item group, customer
groups and warehouse names to match the Gassit ERPNext set-up during the data clean-up.
"""
import frappe
from frappe.utils import add_days, getdate, today

from gassit_traction.eos.common import current_step

LPG_ITEM_GROUP = "LPG"
B2B_CUSTOMER_GROUPS = ("Hotel", "Restaurant", "Lounge", "Bakery", "QSR", "Campus", "Industrial")
BOKKU_CUSTOMER = "Bokku"
PLANT_WAREHOUSE = "Epe Plant - G"
HUB_WAREHOUSES = ("Ojodu Hub - G", "Agege Hub - G", "Ipaja Hub - G")


def week_start(d=None):
    d = getdate(d or today())
    return add_days(d, -d.weekday())


def last_week():
    start = add_days(week_start(), -7)
    return start, add_days(start, 6)


def is_ready(measurable) -> bool:
    """A measurable is tracked only after the Scorecard step is signed off and every clean-up item it
    depends on is verified; auto measurables also need the proof check verified."""
    if current_step() < 5:
        return False
    m = frappe.get_doc("Scorecard Measurable", measurable) if isinstance(measurable, str) else measurable
    deps = [d.cleanup_item for d in m.depends_on]
    if m.source == "Auto":
        proof = frappe.db.get_value("Data Cleanup Item", {"is_proof_check": 1}, "name")
        if proof:
            deps.append(proof)
    return all(frappe.db.get_value("Data Cleanup Item", d, "status") == "Verified" for d in deps)


def validate_entry(doc, method=None):
    doc.week_start = week_start(doc.week_start)
    if doc.entry_source == "Override" and not (doc.override_reason or "").strip():
        frappe.throw("An override needs a reason.")


def fill_last_week():
    start, end = last_week()
    for m in frappe.get_all("Scorecard Measurable", filters={"active": 1, "source": "Auto"}, fields=["name", "auto_method"]):
        if not m.auto_method or not is_ready(m.name):
            continue
        try:
            val = frappe.get_attr(m.auto_method)(start, end)
        except Exception:  # noqa: BLE001
            frappe.log_error(f"Auto-fill failed for {m.name}", "Gassit Scorecard")
            continue
        name = f"{m.name}-{start}"
        if frappe.db.exists("Scorecard Entry", name):
            e = frappe.get_doc("Scorecard Entry", name)
            e.auto_value = val
            if e.entry_source != "Override":
                e.value, e.entry_source = val, "Auto"
            e.save(ignore_permissions=True)
        else:
            frappe.get_doc({"doctype": "Scorecard Entry", "measurable": m.name, "week_start": start,
                            "value": val, "auto_value": val, "entry_source": "Auto"}).insert(ignore_permissions=True)
    frappe.db.commit()


# ---------------- auto methods ----------------
def _tonnes(start, end, extra="", params=None):
    p = {"start": start, "end": end, "grp": LPG_ITEM_GROUP}
    p.update(params or {})
    r = frappe.db.sql(f"""
        SELECT COALESCE(SUM(sii.stock_qty), 0)
        FROM `tabSales Invoice Item` sii
        JOIN `tabSales Invoice` si ON si.name = sii.parent
        JOIN `tabCustomer` c ON c.name = si.customer
        WHERE si.docstatus = 1 AND si.posting_date BETWEEN %(start)s AND %(end)s
          AND sii.item_group = %(grp)s AND IFNULL(c.is_internal_customer, 0) = 0 {extra}
    """, p)
    return round((r[0][0] or 0) / 1000, 2)


def tonnes_sold(start, end):
    return _tonnes(start, end)


def b2b_share(start, end):
    total = tonnes_sold(start, end)
    if not total:
        return 0
    b2b = _tonnes(start, end, "AND c.customer_group IN %(groups)s", {"groups": B2B_CUSTOMER_GROUPS})
    return round(b2b / total * 100)


def tonnes_through_hubs(start, end):
    return _tonnes(start, end, "AND sii.warehouse IN %(wh)s", {"wh": HUB_WAREHOUSES})


def gross_margin_per_tonne(start, end):
    """Net sales less cost of goods (from the stock ledger of the same invoices), per tonne, in ₦ thousand."""
    r = frappe.db.sql("""
        SELECT COALESCE(SUM(sii.base_net_amount), 0), COALESCE(SUM(sii.incoming_rate * sii.stock_qty), 0), COALESCE(SUM(sii.stock_qty), 0)
        FROM `tabSales Invoice Item` sii
        JOIN `tabSales Invoice` si ON si.name = sii.parent
        JOIN `tabCustomer` c ON c.name = si.customer
        WHERE si.docstatus = 1 AND si.posting_date BETWEEN %(start)s AND %(end)s
          AND sii.item_group = %(grp)s AND IFNULL(c.is_internal_customer, 0) = 0
    """, {"start": start, "end": end, "grp": LPG_ITEM_GROUP})
    sales, cogs, kg = r[0]
    return round((sales - cogs) / (kg / 1000) / 1000) if kg else 0


def new_b2b_accounts(start, end):
    r = frappe.db.sql("""
        SELECT COUNT(*) FROM (
          SELECT si.customer, MIN(si.posting_date) first_date
          FROM `tabSales Invoice` si JOIN `tabCustomer` c ON c.name = si.customer
          WHERE si.docstatus = 1 AND c.customer_group IN %(groups)s
          GROUP BY si.customer) f
        WHERE f.first_date BETWEEN %(start)s AND %(end)s
    """, {"start": start, "end": end, "groups": B2B_CUSTOMER_GROUPS})
    return r[0][0]


def bokku_stores_supplied(start, end):
    r = frappe.db.sql("""
        SELECT COUNT(DISTINCT si.shipping_address_name) FROM `tabSales Invoice` si
        WHERE si.docstatus = 1 AND si.customer = %(c)s AND si.posting_date BETWEEN %(start)s AND %(end)s
    """, {"c": BOKKU_CUSTOMER, "start": start, "end": end})
    return r[0][0]


def plant_stock(start, end):
    r = frappe.db.sql("SELECT COALESCE(SUM(actual_qty), 0) FROM `tabBin` WHERE warehouse = %s", PLANT_WAREHOUSE)
    return round((r[0][0] or 0) / 1000, 2)


def deliveries_within_24h(start, end):
    """Share of delivery notes delivered within 24 hours of the sales order.
    Needs the custom field `delivered_at` on Delivery Note (data clean-up item)."""
    if not frappe.db.has_column("Delivery Note", "delivered_at"):
        return 0
    r = frappe.db.sql("""
        SELECT COUNT(*), SUM(CASE WHEN TIMESTAMPDIFF(HOUR, so.creation, dn.delivered_at) <= 24 THEN 1 ELSE 0 END)
        FROM `tabDelivery Note` dn
        JOIN `tabDelivery Note Item` dni ON dni.parent = dn.name
        JOIN `tabSales Order` so ON so.name = dni.against_sales_order
        WHERE dn.docstatus = 1 AND DATE(dn.delivered_at) BETWEEN %(start)s AND %(end)s
        GROUP BY NULL
    """, {"start": start, "end": end})
    if not r or not r[0][0]:
        return 0
    return round((r[0][1] or 0) / r[0][0] * 100)


def fill_catch_up():
    """Monday 06:00 catch-up run (its own name: Frappe v14 keys scheduled jobs by method)."""
    return fill_last_week()
