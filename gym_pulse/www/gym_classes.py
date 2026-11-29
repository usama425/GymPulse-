import frappe
from frappe import _
from frappe.utils import add_days, cint, getdate, now_datetime, nowdate

from gym_pulse.utils import classes
from gym_pulse.utils.permissions import current_member
from gym_pulse.utils.settings import get_settings

no_cache = 1


def get_context(context):
	today = getdate(nowdate())
	settings = get_settings()
	try:
		start = getdate(frappe.form_dict.get("start") or today)
	except Exception:
		start = today
	start = min(max(start, today), add_days(today, 28))
	branches = frappe.get_all("Gym Branch", filters={"is_active": 1}, pluck="name", order_by="name")
	branch = frappe.form_dict.get("branch")
	branch = branch if branch in branches else None
	member = current_member()
	sessions = classes.timetable(start, 7, branch=branch, member=member, include_cancelled=True)
	days = []
	for offset in range(7):
		day = add_days(start, offset)
		days.append(
			{
				"date": day,
				"label": getdate(day).strftime("%a %d %b"),
				"sessions": [s for s in sessions if s.session_date == str(day)],
			}
		)
	context.title = _("Class Timetable")
	context.days = days
	context.start = start
	context.prev_start = add_days(start, -7) if start > today else None
	context.next_start = add_days(start, 7) if start < add_days(today, 21) else None
	context.branches = branches
	context.branch = branch
	context.member = member
	context.is_guest = frappe.session.user == "Guest"
	context.now = now_datetime().strftime("%Y-%m-%d %H:%M:%S")
	context.window_days = cint(settings.booking_window_days)
	context.closes_minutes = cint(settings.booking_closes_minutes)
	context.cutoff_hours = cint(settings.cancel_cutoff_hours)
	return context
