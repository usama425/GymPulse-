# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.utils import add_months, date_diff, flt, getdate, nowdate


def execute(filters=None):
	filters = frappe._dict(filters or {})
	today = getdate(nowdate())
	start = getdate(filters.from_date or add_months(today, -3))
	end = getdate(filters.to_date or today)
	weeks = max(date_diff(end, start) / 7.0, 1)
	plans = frappe.get_all(
		"Gym Membership Plan",
		fields=["name", "plan_type", "price", "is_active", "is_trial"],
		order_by="sort_order asc, price asc",
	)
	sold = frappe.db.sql(
		"""select plan, source, count(*) as count from `tabGym Membership`
		where docstatus = 1 and start_date between %s and %s group by plan, source""",
		(start, end),
		as_dict=True,
	)
	revenue = dict(
		frappe.db.sql(
			"""select m.plan, sum(a.allocated_amount) from `tabGym Payment Allocation` a
			join `tabGym Payment` p on p.name = a.parent and a.parenttype = 'Gym Payment'
			join `tabGym Membership` m on m.name = a.reference_name and a.reference_doctype = 'Gym Membership'
			where p.docstatus = 1 and p.posting_date between %s and %s group by m.plan""",
			(start, end),
		)
	)
	active = dict(
		frappe.db.sql(
			"""select plan, count(*) from `tabGym Membership`
			where docstatus = 1 and status in ('Active', 'Frozen') group by plan"""
		)
	)
	visits = dict(
		frappe.db.sql(
			"""select plan, count(*) from `tabGym Check In`
			where result = 'Allowed' and check_in_time between %s and %s group by plan""",
			(f"{start} 00:00:00", f"{end} 23:59:59"),
		)
	)
	freezes = dict(
		frappe.db.sql(
			"""select plan, count(*) from `tabGym Membership Freeze`
			where docstatus = 1 and from_date between %s and %s group by plan""",
			(start, end),
		)
	)
	changed_out = dict(
		frappe.db.sql(
			"""select old.plan, count(*) from `tabGym Membership` new
			join `tabGym Membership` old on old.name = new.changed_from
			where new.docstatus = 1 and new.start_date between %s and %s group by old.plan""",
			(start, end),
		)
	)
	data = []
	for plan in plans:
		counts = {r.source: r.count for r in sold if r.plan == plan.name}
		members = active.get(plan.name, 0)
		data.append(
			{
				"plan": plan.name,
				"plan_type": _(plan.plan_type),
				"price": flt(plan.price),
				"active": members,
				"new": counts.get("Front Desk", 0) + counts.get("Online", 0),
				"renewals": counts.get("Renewal", 0) + counts.get("Auto Renewal", 0),
				"upgrades_in": counts.get("Plan Change", 0),
				"changed_out": changed_out.get(plan.name, 0),
				"freezes": freezes.get(plan.name, 0),
				"revenue": flt(revenue.get(plan.name)),
				"visits_per_week": round(visits.get(plan.name, 0) / weeks / members, 1) if members else 0,
			}
		)
	columns = [
		{
			"label": _("Plan"),
			"fieldname": "plan",
			"fieldtype": "Link",
			"options": "Gym Membership Plan",
			"width": 160,
		},
		{"label": _("Type"), "fieldname": "plan_type", "fieldtype": "Data", "width": 100},
		{"label": _("Price"), "fieldname": "price", "fieldtype": "Currency", "width": 100},
		{"label": _("Active Now"), "fieldname": "active", "fieldtype": "Int", "width": 90},
		{"label": _("New Sales"), "fieldname": "new", "fieldtype": "Int", "width": 90},
		{"label": _("Renewals"), "fieldname": "renewals", "fieldtype": "Int", "width": 90},
		{"label": _("Changed To"), "fieldname": "upgrades_in", "fieldtype": "Int", "width": 100},
		{"label": _("Changed Away"), "fieldname": "changed_out", "fieldtype": "Int", "width": 110},
		{"label": _("Freezes"), "fieldname": "freezes", "fieldtype": "Int", "width": 80},
		{"label": _("Revenue"), "fieldname": "revenue", "fieldtype": "Currency", "width": 120},
		{
			"label": _("Visits per Member per Week"),
			"fieldname": "visits_per_week",
			"fieldtype": "Float",
			"width": 170,
		},
	]
	chart = {
		"data": {
			"labels": [d["plan"] for d in data],
			"datasets": [{"name": _("Revenue"), "values": [round(d["revenue"], 2) for d in data]}],
		},
		"type": "bar",
		"colors": ["#7c3aed"],
		"fieldtype": "Currency",
	}
	return columns, data, None, chart
