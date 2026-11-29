# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

from collections import defaultdict

import frappe
from frappe import _
from frappe.utils import add_days, flt, get_datetime, getdate, nowdate

from gym_pulse.utils import calculations as calc


def execute(filters=None):
	filters = frappe._dict(filters or {})
	today = getdate(nowdate())
	start = getdate(filters.from_date or add_days(today, -27))
	end = getdate(filters.to_date or today)
	conditions = ["check_in_time between %(start)s and %(end)s"]
	values = {"start": f"{start} 00:00:00", "end": f"{end} 23:59:59"}
	if filters.branch:
		conditions.append("branch = %(branch)s")
		values["branch"] = filters.branch
	rows = frappe.db.sql(
		f"""select member, check_in_time, result, duration_minutes from `tabGym Check In`
		where {" and ".join(conditions)}""",
		values,
		as_dict=True,
	)
	allowed = [r for r in rows if r.result == "Allowed"]
	if (filters.view or "Busiest Hours") == "Busiest Hours":
		return heatmap(allowed, start, end)
	return daily(rows, allowed, start, end)


def heatmap(allowed, start, end):
	grid = defaultdict(lambda: defaultdict(int))
	for row in allowed:
		at = get_datetime(row.check_in_time)
		grid[at.hour][at.weekday()] += 1
	weeks = max(((end - start).days + 1) / 7.0, 1)
	hours = sorted(grid) or list(range(6, 22))
	data = []
	for hour in range(min(hours), max(hours) + 1):
		row = {"hour": calc.hour_label(hour)}
		for index, day in enumerate(calc.WEEKDAY_FIELDS):
			row[day] = round(grid[hour][index] / weeks, 1)
		row["average"] = round(sum(grid[hour].values()) / weeks / 7, 1)
		data.append(row)
	columns = (
		[{"label": _("Hour"), "fieldname": "hour", "fieldtype": "Data", "width": 80}]
		+ [
			{"label": _(day), "fieldname": field, "fieldtype": "Float", "width": 95}
			for day, field in zip(calc.WEEKDAYS, calc.WEEKDAY_FIELDS, strict=True)
		]
		+ [{"label": _("Daily Average"), "fieldname": "average", "fieldtype": "Float", "width": 110}]
	)
	chart = {
		"data": {
			"labels": [d["hour"] for d in data],
			"datasets": [{"name": _("Average check-ins"), "values": [d["average"] for d in data]}],
		},
		"type": "bar",
		"colors": ["#2563eb"],
	}
	busiest = max(data, key=lambda d: d["average"]) if data else None
	message = _("Average check-ins per week day and hour over the period.")
	summary = [
		{"label": _("Check-ins"), "value": len(allowed), "indicator": "blue"},
		{"label": _("Different Members"), "value": len({r.member for r in allowed}), "indicator": "green"},
		{"label": _("Busiest Hour"), "value": busiest["hour"] if busiest else "-", "indicator": "orange"},
	]
	return columns, data, message, chart, summary


def daily(rows, allowed, start, end):
	by_day = defaultdict(lambda: {"check_ins": 0, "members": set(), "denied": 0, "minutes": []})
	for row in rows:
		day = getdate(row.check_in_time)
		if row.result == "Allowed":
			by_day[day]["check_ins"] += 1
			by_day[day]["members"].add(row.member)
			if row.duration_minutes:
				by_day[day]["minutes"].append(row.duration_minutes)
		else:
			by_day[day]["denied"] += 1
	data, day = [], start
	while day <= end:
		info = by_day.get(day) or {"check_ins": 0, "members": set(), "denied": 0, "minutes": []}
		data.append(
			{
				"date": day,
				"weekday": _(calc.WEEKDAYS[day.weekday()]),
				"check_ins": info["check_ins"],
				"members": len(info["members"]),
				"denied": info["denied"],
				"avg_minutes": round(sum(info["minutes"]) / len(info["minutes"])) if info["minutes"] else 0,
			}
		)
		day = add_days(day, 1)
	columns = [
		{"label": _("Date"), "fieldname": "date", "fieldtype": "Date", "width": 110},
		{"label": _("Day"), "fieldname": "weekday", "fieldtype": "Data", "width": 100},
		{"label": _("Check-ins"), "fieldname": "check_ins", "fieldtype": "Int", "width": 100},
		{"label": _("Members"), "fieldname": "members", "fieldtype": "Int", "width": 100},
		{"label": _("Refused"), "fieldname": "denied", "fieldtype": "Int", "width": 90},
		{"label": _("Average Stay (Min)"), "fieldname": "avg_minutes", "fieldtype": "Int", "width": 140},
	]
	chart = {
		"data": {
			"labels": [d["date"].strftime("%d %b") for d in data],
			"datasets": [{"name": _("Check-ins"), "values": [d["check_ins"] for d in data]}],
		},
		"type": "line",
		"colors": ["#2563eb"],
		"lineOptions": {"regionFill": 1},
	}
	days = len(data) or 1
	summary = [
		{"label": _("Check-ins"), "value": len(allowed), "indicator": "blue"},
		{"label": _("Average per Day"), "value": round(len(allowed) / days, 1), "indicator": "green"},
		{"label": _("Refused"), "value": len(rows) - len(allowed), "indicator": "red"},
	]
	return columns, data, None, chart, summary
