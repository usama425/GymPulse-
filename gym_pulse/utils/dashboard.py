"""Number cards that need a live calculation (type "Custom")."""

import frappe
from frappe.utils import add_days, get_first_day, nowdate

from gym_pulse.utils.access import inside_count


def _check():
	frappe.has_permission("Gym Check In", "read", throw=True)


@frappe.whitelist()
def check_ins_today(filters=None):
	_check()
	value = frappe.db.count(
		"Gym Check In", {"result": "Allowed", "check_in_time": (">=", f"{nowdate()} 00:00:00")}
	)
	return {"value": value, "fieldtype": "Int"}


@frappe.whitelist()
def members_inside(filters=None):
	_check()
	value = sum(
		inside_count(branch)
		for branch in frappe.get_all("Gym Branch", filters={"is_active": 1}, pluck="name")
	)
	return {"value": value, "fieldtype": "Int"}


@frappe.whitelist()
def new_members_this_month(filters=None):
	frappe.has_permission("Gym Member", "read", throw=True)
	value = frappe.db.count("Gym Member", {"member_since": (">=", get_first_day(nowdate()))})
	return {"value": value, "fieldtype": "Int"}


@frappe.whitelist()
def expiring_this_week(filters=None):
	frappe.has_permission("Gym Membership", "read", throw=True)
	rows = frappe.get_all(
		"Gym Membership",
		filters={
			"docstatus": 1,
			"status": ("in", ("Active", "Frozen")),
			"auto_renew": 0,
			"end_date": ("between", (nowdate(), add_days(nowdate(), 7))),
		},
		fields=["name", "renewal"],
	)
	return {"value": len([r for r in rows if not r.renewal]), "fieldtype": "Int"}


@frappe.whitelist()
def classes_today(filters=None):
	frappe.has_permission("Gym Class Session", "read", throw=True)
	value = frappe.db.count("Gym Class Session", {"session_date": nowdate(), "status": ("!=", "Cancelled")})
	return {"value": value, "fieldtype": "Int"}
