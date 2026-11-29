# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.utils import add_days, date_diff, getdate, nowdate


def execute(filters=None):
	filters = frappe._dict(filters or {})
	today = getdate(nowdate())
	start = getdate(filters.from_date or today)
	end = getdate(filters.to_date or add_days(today, 30))
	conditions = [
		"m.docstatus = 1",
		"m.status in ('Active', 'Frozen')",
		"m.end_date between %(start)s and %(end)s",
	]
	values = {"start": start, "end": end}
	for field in ("branch", "plan"):
		if filters.get(field):
			conditions.append(f"m.{field} = %({field})s")
			values[field] = filters.get(field)
	rows = frappe.db.sql(
		f"""select m.name, m.member, m.member_name, g.mobile, g.email, m.plan, m.end_date, m.auto_renew,
			m.renewal, m.outstanding_amount, g.last_visit, g.churn_risk
		from `tabGym Membership` m join `tabGym Member` g on g.name = m.member
		where {" and ".join(conditions)}
		order by m.end_date asc""",
		values,
		as_dict=True,
	)
	renewed = {
		r.renewed_from: r.name
		for r in frappe.get_all(
			"Gym Membership",
			filters={"renewed_from": ("in", [r.name for r in rows] or [""]), "docstatus": ("<", 2)},
			fields=["name", "renewed_from"],
		)
	}
	data = []
	for row in rows:
		row.renewal = row.renewal or renewed.get(row.name)
		if filters.only_not_renewed and (row.renewal or row.auto_renew):
			continue
		row.days_left = date_diff(row.end_date, today)
		row.days_since_visit = date_diff(today, row.last_visit) if row.last_visit else None
		data.append(row)
	columns = [
		{
			"label": _("Membership"),
			"fieldname": "name",
			"fieldtype": "Link",
			"options": "Gym Membership",
			"width": 150,
		},
		{
			"label": _("Member"),
			"fieldname": "member",
			"fieldtype": "Link",
			"options": "Gym Member",
			"width": 110,
		},
		{"label": _("Name"), "fieldname": "member_name", "fieldtype": "Data", "width": 160},
		{"label": _("Mobile"), "fieldname": "mobile", "fieldtype": "Data", "width": 120},
		{
			"label": _("Plan"),
			"fieldname": "plan",
			"fieldtype": "Link",
			"options": "Gym Membership Plan",
			"width": 140,
		},
		{"label": _("Ends On"), "fieldname": "end_date", "fieldtype": "Date", "width": 100},
		{"label": _("Days Left"), "fieldname": "days_left", "fieldtype": "Int", "width": 80},
		{"label": _("Auto Renew"), "fieldname": "auto_renew", "fieldtype": "Check", "width": 90},
		{
			"label": _("Renewed By"),
			"fieldname": "renewal",
			"fieldtype": "Link",
			"options": "Gym Membership",
			"width": 150,
		},
		{"label": _("Outstanding"), "fieldname": "outstanding_amount", "fieldtype": "Currency", "width": 110},
		{"label": _("Days Since Visit"), "fieldname": "days_since_visit", "fieldtype": "Int", "width": 110},
		{"label": _("Churn Risk"), "fieldname": "churn_risk", "fieldtype": "Data", "width": 90},
		{"label": _("Email"), "fieldname": "email", "fieldtype": "Data", "width": 180},
	]
	not_renewed = len([r for r in data if not r.renewal and not r.auto_renew])
	summary = [
		{"label": _("Ending"), "value": len(data), "indicator": "blue"},
		{
			"label": _("Not Renewed Yet"),
			"value": not_renewed,
			"indicator": "orange" if not_renewed else "green",
		},
		{
			"label": _("High Risk"),
			"value": len([r for r in data if r.churn_risk == "High"]),
			"indicator": "red",
		},
	]
	return columns, data, None, None, summary
