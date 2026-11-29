# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.utils import date_diff, flt, getdate, nowdate

BUCKETS = (
	(0, "Not Due Yet"),
	(30, "0-30 Days"),
	(60, "31-60 Days"),
	(90, "61-90 Days"),
	(10**6, "Over 90 Days"),
)


def bucket(days_overdue: int) -> str:
	if days_overdue <= 0:
		return BUCKETS[0][1]
	for limit, label in BUCKETS[1:]:
		if days_overdue <= limit:
			return label
	return BUCKETS[-1][1]


def execute(filters=None):
	filters = frappe._dict(filters or {})
	as_on = getdate(filters.as_on or nowdate())
	data = []
	membership_filters = {"docstatus": 1, "outstanding_amount": (">", 0)}
	if filters.branch:
		membership_filters["branch"] = filters.branch
	for row in frappe.get_all(
		"Gym Membership",
		filters=membership_filters,
		fields=[
			"name",
			"member",
			"member_name",
			"plan",
			"start_date",
			"payment_due_date",
			"total_due",
			"paid_amount",
			"outstanding_amount",
			"status",
		],
	):
		due = row.payment_due_date or row.start_date
		data.append(
			{
				"reference_doctype": "Gym Membership",
				"reference_name": row.name,
				"member": row.member,
				"member_name": row.member_name,
				"description": f"{row.plan} ({_(row.status)})",
				"due_date": due,
				"total": flt(row.total_due),
				"paid": flt(row.paid_amount),
				"outstanding": flt(row.outstanding_amount),
			}
		)
	if not filters.branch:
		for row in frappe.get_all(
			"Gym PT Subscription",
			filters={"docstatus": 1, "outstanding_amount": (">", 0)},
			fields=[
				"name",
				"member",
				"member_name",
				"package",
				"start_date",
				"grand_total",
				"paid_amount",
				"outstanding_amount",
			],
		):
			data.append(
				{
					"reference_doctype": "Gym PT Subscription",
					"reference_name": row.name,
					"member": row.member,
					"member_name": row.member_name,
					"description": row.package,
					"due_date": row.start_date,
					"total": flt(row.grand_total),
					"paid": flt(row.paid_amount),
					"outstanding": flt(row.outstanding_amount),
				}
			)
	for row in data:
		row["days_overdue"] = max(date_diff(as_on, row["due_date"]), 0)
		row["aging"] = _(bucket(date_diff(as_on, row["due_date"])))
	data.sort(key=lambda r: (-r["days_overdue"], r["member_name"] or ""))
	columns = [
		{
			"label": _("Member"),
			"fieldname": "member",
			"fieldtype": "Link",
			"options": "Gym Member",
			"width": 110,
		},
		{"label": _("Name"), "fieldname": "member_name", "fieldtype": "Data", "width": 160},
		{"label": _("Type"), "fieldname": "reference_doctype", "fieldtype": "Data", "width": 140},
		{
			"label": _("Document"),
			"fieldname": "reference_name",
			"fieldtype": "Dynamic Link",
			"options": "reference_doctype",
			"width": 150,
		},
		{"label": _("For"), "fieldname": "description", "fieldtype": "Data", "width": 180},
		{"label": _("Due"), "fieldname": "due_date", "fieldtype": "Date", "width": 100},
		{"label": _("Days Overdue"), "fieldname": "days_overdue", "fieldtype": "Int", "width": 100},
		{"label": _("Aging"), "fieldname": "aging", "fieldtype": "Data", "width": 110},
		{"label": _("Total"), "fieldname": "total", "fieldtype": "Currency", "width": 110},
		{"label": _("Paid"), "fieldname": "paid", "fieldtype": "Currency", "width": 110},
		{"label": _("Outstanding"), "fieldname": "outstanding", "fieldtype": "Currency", "width": 120},
	]
	labels = [_(label) for _limit, label in BUCKETS]
	totals = {label: 0.0 for label in labels}
	for row in data:
		totals[row["aging"]] = totals.get(row["aging"], 0) + row["outstanding"]
	chart = {
		"data": {
			"labels": labels,
			"datasets": [{"name": _("Outstanding"), "values": [round(totals[label], 2) for label in labels]}],
		},
		"type": "bar",
		"colors": ["#ea580c"],
		"fieldtype": "Currency",
	}
	summary = [
		{
			"label": _("Outstanding"),
			"value": round(sum(r["outstanding"] for r in data), 2),
			"datatype": "Currency",
			"indicator": "orange",
		},
		{
			"label": _("Overdue"),
			"value": round(sum(r["outstanding"] for r in data if r["days_overdue"] > 0), 2),
			"datatype": "Currency",
			"indicator": "red",
		},
		{"label": _("Members Owing"), "value": len({r["member"] for r in data}), "indicator": "blue"},
	]
	return columns, data, None, chart, summary
