# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

from collections import defaultdict

import frappe
from frappe import _
from frappe.utils import add_days, cint, flt, get_first_day, getdate, nowdate

from gym_pulse.utils import calculations as calc


def execute(filters=None):
	filters = frappe._dict(filters or {})
	today = getdate(nowdate())
	start = getdate(filters.from_date or get_first_day(today))
	end = getdate(filters.to_date or today)
	trainers = frappe.get_all(
		"Gym Trainer",
		filters={"status": ("!=", "Left")} if not filters.include_left else {},
		fields=["name", "trainer_name", "class_rate", "pt_pay_type", "pt_pay_value"],
	)
	classes = defaultdict(lambda: {"classes": 0, "attended": 0, "capacity": 0, "booked": 0})
	for s in frappe.get_all(
		"Gym Class Session",
		filters={"session_date": ("between", (start, end)), "status": "Completed"},
		fields=["trainer", "attended_count", "capacity", "booked_count"],
	):
		c = classes[s.trainer]
		c["classes"] += 1
		c["attended"] += cint(s.attended_count)
		c["capacity"] += cint(s.capacity)
		c["booked"] += cint(s.booked_count)
	training = defaultdict(lambda: {"completed": 0, "no_show": 0, "value": 0.0})
	for p in frappe.db.sql(
		"""select s.trainer, s.status, coalesce(sub.session_value, 0) as session_value
		from `tabGym PT Session` s left join `tabGym PT Subscription` sub on sub.name = s.subscription
		where s.session_date between %s and %s and s.status in ('Completed', 'No Show')""",
		(start, end),
		as_dict=True,
	):
		t = training[p.trainer]
		if p.status == "Completed":
			t["completed"] += 1
			t["value"] += flt(p.session_value)
		else:
			t["no_show"] += 1
	data = []
	for trainer in trainers:
		c, t = classes[trainer.name], training[trainer.name]
		class_pay = calc.money(c["classes"] * flt(trainer.class_rate))
		if trainer.pt_pay_type == "Fixed per Session":
			pt_pay = calc.money(t["completed"] * flt(trainer.pt_pay_value))
		else:
			pt_pay = calc.money(t["value"] * flt(trainer.pt_pay_value) / 100)
		data.append(
			{
				"trainer": trainer.name,
				"trainer_name": trainer.trainer_name,
				"classes": c["classes"],
				"avg_attendance": round(c["attended"] / c["classes"], 1) if c["classes"] else 0,
				"fill": calc.pct(c["booked"], c["capacity"]),
				"pt_completed": t["completed"],
				"pt_no_show": t["no_show"],
				"class_pay": class_pay,
				"pt_pay": pt_pay,
				"total_pay": calc.money(class_pay + pt_pay),
			}
		)
	data.sort(key=lambda d: -d["total_pay"])
	columns = [
		{
			"label": _("Trainer"),
			"fieldname": "trainer",
			"fieldtype": "Link",
			"options": "Gym Trainer",
			"width": 100,
		},
		{"label": _("Name"), "fieldname": "trainer_name", "fieldtype": "Data", "width": 150},
		{"label": _("Classes Taught"), "fieldname": "classes", "fieldtype": "Int", "width": 110},
		{"label": _("Average Attendance"), "fieldname": "avg_attendance", "fieldtype": "Float", "width": 140},
		{"label": _("Average Fill (%)"), "fieldname": "fill", "fieldtype": "Percent", "width": 120},
		{"label": _("PT Sessions"), "fieldname": "pt_completed", "fieldtype": "Int", "width": 100},
		{"label": _("PT No-Shows"), "fieldname": "pt_no_show", "fieldtype": "Int", "width": 100},
		{"label": _("Class Pay"), "fieldname": "class_pay", "fieldtype": "Currency", "width": 110},
		{"label": _("PT Pay"), "fieldname": "pt_pay", "fieldtype": "Currency", "width": 110},
		{"label": _("Total Pay"), "fieldname": "total_pay", "fieldtype": "Currency", "width": 120},
	]
	chart = {
		"data": {
			"labels": [d["trainer_name"] for d in data],
			"datasets": [
				{"name": _("Classes Taught"), "values": [d["classes"] for d in data]},
				{"name": _("PT Sessions"), "values": [d["pt_completed"] for d in data]},
			],
		},
		"type": "bar",
		"colors": ["#2563eb", "#ea580c"],
	}
	message = _(
		"Pay uses each trainer's class rate and personal training rate; personal training is valued at the package price per session."
	)
	return columns, data, message, chart
