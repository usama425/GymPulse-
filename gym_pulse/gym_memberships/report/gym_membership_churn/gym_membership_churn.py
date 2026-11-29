# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.utils import add_months, cint, getdate, nowdate

from gym_pulse.utils import calculations as calc
from gym_pulse.utils.retention import membership_periods
from gym_pulse.utils.settings import setting


def execute(filters=None):
	filters = frappe._dict(filters or {})
	today = getdate(nowdate())
	end = calc.month_bounds(getdate(filters.to_date or today))[0]
	start = calc.month_bounds(getdate(filters.from_date or add_months(today, -11)))[0]
	months, month = [], start
	while month <= end and len(months) < 60:
		months.append(month)
		month = calc.add_months(month, 1)
	grace = cint(setting("churn_grace_days", 14))
	periods = membership_periods(bool(filters.include_trials), filters.branch, filters.plan)
	data = calc.churn_by_month(periods, months, grace, today)
	for row in data:
		row["month_label"] = row["month"].strftime("%b %Y")
	columns = [
		{"label": _("Month"), "fieldname": "month_label", "fieldtype": "Data", "width": 110},
		{"label": _("Members at Start"), "fieldname": "active_start", "fieldtype": "Int", "width": 130},
		{"label": _("New Members"), "fieldname": "new", "fieldtype": "Int", "width": 120},
		{"label": _("Lost"), "fieldname": "churned", "fieldtype": "Int", "width": 90},
		{"label": _("Members at End"), "fieldname": "active_end", "fieldtype": "Int", "width": 130},
		{"label": _("Churn Rate (%)"), "fieldname": "churn_rate", "fieldtype": "Percent", "width": 120},
		{"label": _("Retention (%)"), "fieldname": "retention_rate", "fieldtype": "Percent", "width": 120},
	]
	chart = {
		"data": {
			"labels": [r["month_label"] for r in data],
			"datasets": [
				{"name": _("New Members"), "chartType": "bar", "values": [r["new"] for r in data]},
				{"name": _("Lost"), "chartType": "bar", "values": [r["churned"] for r in data]},
				{"name": _("Churn Rate (%)"), "chartType": "line", "values": [r["churn_rate"] for r in data]},
			],
		},
		"type": "axis-mixed",
		"colors": ["#16a34a", "#dc2626", "#f59e0b"],
	}
	lost = sum(r["churned"] for r in data)
	joined = sum(r["new"] for r in data)
	decided = [r for r in data if r["active_start"] + r["new"]]
	average = round(sum(r["churn_rate"] for r in decided) / len(decided), 1) if decided else 0
	summary = [
		{"label": _("New Members"), "value": joined, "indicator": "green"},
		{"label": _("Lost"), "value": lost, "indicator": "red"},
		{"label": _("Net Growth"), "value": joined - lost, "indicator": "green" if joined >= lost else "red"},
		{"label": _("Average Monthly Churn"), "value": f"{average}%", "indicator": "orange"},
	]
	message = _(
		"A member counts as lost when their last membership ended more than {0} days ago without a new one."
	).format(grace)
	return columns, data, message, chart, summary
