# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

from collections import OrderedDict

import frappe
from frappe import _
from frappe.utils import add_days, add_months, flt, getdate, nowdate


def period_key(day, group_by):
	day = getdate(day)
	if group_by == "Day":
		return day.isoformat(), day.strftime("%d %b %Y")
	if group_by == "Week":
		monday = add_days(day, -day.weekday())
		return monday.isoformat(), _("Week of {0}").format(getdate(monday).strftime("%d %b"))
	return day.strftime("%Y-%m"), day.strftime("%b %Y")


def execute(filters=None):
	filters = frappe._dict(filters or {})
	today = getdate(nowdate())
	start = getdate(filters.from_date or add_months(today, -5).replace(day=1))
	end = getdate(filters.to_date or today)
	group_by = filters.group_by or "Month"
	rows = frappe.db.sql(
		"""select p.name, p.posting_date, p.payment_mode, a.reference_doctype, a.allocated_amount
		from `tabGym Payment` p join `tabGym Payment Allocation` a on a.parent = p.name and a.parenttype = 'Gym Payment'
		where p.docstatus = 1 and p.posting_date between %s and %s
		order by p.posting_date""",
		(start, end),
		as_dict=True,
	)
	modes = sorted({r.payment_mode for r in rows})
	periods = OrderedDict()
	for row in rows:
		key, label = period_key(row.posting_date, group_by)
		bucket = periods.setdefault(
			key,
			{
				"period": label,
				"memberships": 0.0,
				"training": 0.0,
				"total": 0.0,
				"payments": set(),
				**{"mode_" + frappe.scrub(m): 0.0 for m in modes},
			},
		)
		amount = flt(row.allocated_amount)
		bucket["memberships" if row.reference_doctype == "Gym Membership" else "training"] += amount
		bucket["total"] += amount
		bucket["mode_" + frappe.scrub(row.payment_mode)] += amount
		bucket["payments"].add(row.name)
	data = []
	for bucket in periods.values():
		bucket["payments"] = len(bucket["payments"])
		data.append(bucket)
	columns = [
		{"label": _("Period"), "fieldname": "period", "fieldtype": "Data", "width": 140},
		{"label": _("Memberships"), "fieldname": "memberships", "fieldtype": "Currency", "width": 130},
		{"label": _("Personal Training"), "fieldname": "training", "fieldtype": "Currency", "width": 140},
		{"label": _("Total"), "fieldname": "total", "fieldtype": "Currency", "width": 130},
		{"label": _("Payments"), "fieldname": "payments", "fieldtype": "Int", "width": 90},
	] + [
		{"label": _(mode), "fieldname": "mode_" + frappe.scrub(mode), "fieldtype": "Currency", "width": 120}
		for mode in modes
	]
	chart = {
		"data": {
			"labels": [d["period"] for d in data],
			"datasets": [
				{"name": _("Memberships"), "values": [round(d["memberships"], 2) for d in data]},
				{"name": _("Personal Training"), "values": [round(d["training"], 2) for d in data]},
			],
		},
		"type": "bar",
		"barOptions": {"stacked": 1},
		"colors": ["#2563eb", "#ea580c"],
		"fieldtype": "Currency",
	}
	total = sum(d["total"] for d in data)
	summary = [
		{"label": _("Received"), "value": round(total, 2), "datatype": "Currency", "indicator": "green"},
		{
			"label": _("Memberships"),
			"value": round(sum(d["memberships"] for d in data), 2),
			"datatype": "Currency",
			"indicator": "blue",
		},
		{
			"label": _("Personal Training"),
			"value": round(sum(d["training"] for d in data), 2),
			"datatype": "Currency",
			"indicator": "orange",
		},
	]
	return columns, data, None, chart, summary
