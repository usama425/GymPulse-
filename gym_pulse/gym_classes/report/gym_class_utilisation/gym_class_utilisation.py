# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

from collections import defaultdict

import frappe
from frappe import _
from frappe.utils import add_days, cint, getdate, nowdate

from gym_pulse.utils import calculations as calc

GROUPS = {
	"Class": "class_type",
	"Trainer": "trainer_name",
	"Time Slot": "slot",
	"Day of the Week": "weekday",
	"Studio": "studio",
}


def execute(filters=None):
	filters = frappe._dict(filters or {})
	today = getdate(nowdate())
	start = getdate(filters.from_date or add_days(today, -27))
	end = getdate(filters.to_date or today)
	session_filters = {"session_date": ("between", (start, end)), "status": ("!=", "Cancelled")}
	if filters.branch:
		session_filters["branch"] = filters.branch
	sessions = frappe.get_all(
		"Gym Class Session",
		filters=session_filters,
		fields=[
			"name",
			"class_type",
			"trainer_name",
			"studio",
			"session_date",
			"start_time",
			"capacity",
			"booked_count",
			"attended_count",
			"no_show_count",
			"waitlist_count",
			"status",
		],
	)
	late = dict(
		frappe.db.sql(
			"""select session, count(*) from `tabGym Class Booking`
			where status = 'Late Cancel' and session_date between %s and %s group by session""",
			(start, end),
		)
	)
	key = GROUPS.get(filters.group_by or "Class", "class_type")
	groups = defaultdict(
		lambda: {
			"sessions": 0,
			"capacity": 0,
			"booked": 0,
			"attended": 0,
			"no_shows": 0,
			"late": 0,
			"waitlisted": 0,
			"completed": 0,
		}
	)
	for s in sessions:
		s.slot = calc.short_time(s.start_time)
		s.weekday = _(calc.WEEKDAYS[getdate(s.session_date).weekday()])
		g = groups[s.get(key) or _("Not Set")]
		g["sessions"] += 1
		g["capacity"] += cint(s.capacity)
		g["booked"] += cint(s.booked_count)
		g["attended"] += cint(s.attended_count)
		g["no_shows"] += cint(s.no_show_count)
		g["late"] += cint(late.get(s.name))
		g["waitlisted"] += cint(s.waitlist_count)
		g["completed"] += 1 if s.status == "Completed" else 0
	data = []
	for name, g in groups.items():
		data.append(
			{
				"group": name,
				**g,
				"fill": calc.pct(g["booked"], g["capacity"]),
				"attendance": calc.pct(g["attended"], g["attended"] + g["no_shows"]),
				"no_show_rate": calc.pct(g["no_shows"], g["attended"] + g["no_shows"]),
				"avg_size": round(g["attended"] / g["completed"], 1) if g["completed"] else 0,
			}
		)
	data.sort(key=lambda d: -d["fill"])
	columns = [
		{"label": _(filters.group_by or "Class"), "fieldname": "group", "fieldtype": "Data", "width": 160},
		{"label": _("Sessions"), "fieldname": "sessions", "fieldtype": "Int", "width": 80},
		{"label": _("Places"), "fieldname": "capacity", "fieldtype": "Int", "width": 80},
		{"label": _("Booked"), "fieldname": "booked", "fieldtype": "Int", "width": 80},
		{"label": _("Fill (%)"), "fieldname": "fill", "fieldtype": "Percent", "width": 90},
		{"label": _("Attended"), "fieldname": "attended", "fieldtype": "Int", "width": 90},
		{"label": _("Average Class Size"), "fieldname": "avg_size", "fieldtype": "Float", "width": 130},
		{"label": _("No-Shows"), "fieldname": "no_shows", "fieldtype": "Int", "width": 90},
		{"label": _("No-Show Rate (%)"), "fieldname": "no_show_rate", "fieldtype": "Percent", "width": 120},
		{"label": _("Late Cancels"), "fieldname": "late", "fieldtype": "Int", "width": 100},
		{"label": _("Left on Waitlist"), "fieldname": "waitlisted", "fieldtype": "Int", "width": 120},
	]
	chart = {
		"data": {
			"labels": [d["group"] for d in data],
			"datasets": [
				{"name": _("Fill (%)"), "values": [d["fill"] for d in data]},
				{"name": _("No-Show Rate (%)"), "values": [d["no_show_rate"] for d in data]},
			],
		},
		"type": "bar",
		"colors": ["#16a34a", "#dc2626"],
	}
	places, booked = sum(d["capacity"] for d in data), sum(d["booked"] for d in data)
	shown = sum(d["attended"] + d["no_shows"] for d in data)
	summary = [
		{"label": _("Sessions"), "value": len(sessions), "indicator": "blue"},
		{"label": _("Average Fill"), "value": f"{calc.pct(booked, places)}%", "indicator": "green"},
		{
			"label": _("No-Show Rate"),
			"value": f"{calc.pct(sum(d['no_shows'] for d in data), shown)}%",
			"indicator": "red",
		},
	]
	return columns, data, None, chart, summary
