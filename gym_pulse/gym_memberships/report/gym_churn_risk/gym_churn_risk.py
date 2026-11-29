# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.utils import add_days, date_diff, getdate, nowdate


def execute(filters=None):
	filters = frappe._dict(filters or {})
	today = getdate(nowdate())
	member_filters = {"status": ("in", ("Active", "Frozen"))}
	if filters.risk and filters.risk != "All":
		member_filters["churn_risk"] = (
			filters.risk if filters.risk != "Medium and High" else ("in", ("Medium", "High"))
		)
	if filters.branch:
		member_filters["home_branch"] = filters.branch
	if filters.plan:
		member_filters["current_plan"] = filters.plan
	members = frappe.get_all(
		"Gym Member",
		filters=member_filters,
		fields=[
			"name",
			"full_name",
			"mobile",
			"email",
			"current_plan",
			"valid_until",
			"last_visit",
			"churn_score",
			"churn_risk",
			"churn_reasons",
			"status",
		],
		order_by="churn_score desc",
	)
	visits = dict(
		frappe.db.sql(
			"""select member, count(*) from `tabGym Check In`
			where result = 'Allowed' and check_in_time >= %s group by member""",
			add_days(today, -30),
		)
	)
	for row in members:
		row.days_since_visit = date_diff(today, row.last_visit) if row.last_visit else None
		row.visits_30 = visits.get(row.name, 0)
		row.churn_reasons = (row.churn_reasons or "").replace("\n", " · ")
	columns = [
		{
			"label": _("Member"),
			"fieldname": "name",
			"fieldtype": "Link",
			"options": "Gym Member",
			"width": 110,
		},
		{"label": _("Name"), "fieldname": "full_name", "fieldtype": "Data", "width": 160},
		{"label": _("Risk"), "fieldname": "churn_risk", "fieldtype": "Data", "width": 80},
		{"label": _("Score"), "fieldname": "churn_score", "fieldtype": "Int", "width": 70},
		{"label": _("Why"), "fieldname": "churn_reasons", "fieldtype": "Data", "width": 380},
		{"label": _("Days Since Visit"), "fieldname": "days_since_visit", "fieldtype": "Int", "width": 110},
		{"label": _("Visits (30 Days)"), "fieldname": "visits_30", "fieldtype": "Int", "width": 110},
		{
			"label": _("Plan"),
			"fieldname": "current_plan",
			"fieldtype": "Link",
			"options": "Gym Membership Plan",
			"width": 140,
		},
		{"label": _("Valid Until"), "fieldname": "valid_until", "fieldtype": "Date", "width": 100},
		{"label": _("Status"), "fieldname": "status", "fieldtype": "Data", "width": 80},
		{"label": _("Mobile"), "fieldname": "mobile", "fieldtype": "Data", "width": 120},
		{"label": _("Email"), "fieldname": "email", "fieldtype": "Data", "width": 180},
	]
	counts = {
		level: len([m for m in members if m.churn_risk == level]) for level in ("High", "Medium", "Low")
	}
	chart = {
		"data": {
			"labels": [_("High"), _("Medium"), _("Low")],
			"datasets": [{"values": [counts["High"], counts["Medium"], counts["Low"]]}],
		},
		"type": "donut",
		"colors": ["#dc2626", "#f59e0b", "#16a34a"],
	}
	message = _(
		"Scores are recalculated every night from visits, renewals, payments, freezes and class no-shows."
	)
	return columns, members, message, chart
