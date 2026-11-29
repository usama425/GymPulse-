"""Retention: daily churn risk scores, 'we miss you' and birthday emails, trainer certificate reminders, and
the membership periods behind the churn report."""

from collections import defaultdict

import frappe
from frappe import _
from frappe.utils import add_days, cint, date_diff, flt, get_link_to_form, getdate, nowdate

from gym_pulse.utils import calculations as calc
from gym_pulse.utils.messages import render
from gym_pulse.utils.notify import notify_managers
from gym_pulse.utils.settings import get_settings


def update_churn_scores(today=None) -> int:
	today = getdate(today or nowdate())
	settings = get_settings()
	members = frappe.get_all(
		"Gym Member",
		filters={"status": ("in", ("Active", "Frozen"))},
		fields=["name", "status", "member_since", "last_visit", "current_membership", "creation"],
	)
	recent_start, before_start = add_days(today, -28), add_days(today, -56)
	visits = {
		row.member: row
		for row in frappe.db.sql(
			"""select member,
				sum(case when check_in_time >= %(recent)s then 1 else 0 end) as recent,
				sum(case when check_in_time < %(recent)s then 1 else 0 end) as earlier
			from `tabGym Check In`
			where result = 'Allowed' and check_in_time >= %(before)s and check_in_time < %(tomorrow)s
			group by member""",
			{"recent": recent_start, "before": before_start, "tomorrow": add_days(today, 1)},
			as_dict=True,
		)
	}
	no_shows = dict(
		frappe.db.sql(
			"""select member, count(*) from `tabGym Class Booking`
			where status = 'No Show' and session_date >= %s group by member""",
			add_days(today, -30),
		)
	)
	memberships = {
		row.name: row
		for row in frappe.get_all(
			"Gym Membership",
			filters={"name": ("in", [m.current_membership for m in members if m.current_membership] or [""])},
			fields=["name", "end_date", "renewal", "auto_renew", "outstanding_amount", "payment_due_date"],
		)
	}
	for member in members:
		current = memberships.get(member.current_membership)
		seen = visits.get(member.name)
		renewed = bool(current and current.renewal) or bool(
			current and frappe.db.exists("Gym Membership", {"renewed_from": current.name, "docstatus": 1})
		)
		score, level, reasons = calc.churn_risk(
			days_since_visit=date_diff(today, member.last_visit) if member.last_visit else None,
			member_days=date_diff(today, member.member_since or member.creation),
			visits_recent=cint(seen.recent) if seen else 0,
			visits_before=cint(seen.earlier) if seen else 0,
			days_left=date_diff(current.end_date, today) if current else None,
			renewed=renewed,
			auto_renew=bool(current and current.auto_renew),
			frozen=member.status == "Frozen",
			overdue=bool(
				current
				and flt(current.outstanding_amount) > 0
				and current.payment_due_date
				and getdate(current.payment_due_date) < today
			),
			no_shows=cint(no_shows.get(member.name)),
			medium_days=cint(settings.risk_days_absent_medium) or 10,
			high_days=cint(settings.risk_days_absent_high) or 21,
			expiry_days=cint(settings.expiry_risk_days) or 14,
		)
		frappe.db.set_value(
			"Gym Member",
			member.name,
			{
				"churn_score": score,
				"churn_risk": level,
				"churn_reasons": "\n".join(render(message, args) for _code, message, args in reasons) or None,
			},
			update_modified=False,
		)
	frappe.db.sql(
		"""update `tabGym Member` set churn_risk = null, churn_score = 0, churn_reasons = null
		where status not in ('Active', 'Frozen') and churn_risk is not null"""
	)
	return len(members)


def send_win_back_emails(today=None) -> int:
	from gym_pulse.utils import emails

	today = getdate(today or nowdate())
	days = cint(get_settings().win_back_email_days)
	if not days:
		return 0
	sent = 0
	for member in frappe.get_all(
		"Gym Member",
		filters={
			"status": "Active",
			"marketing_opt_in": 1,
			"email": ("is", "set"),
			"last_visit": ("<", add_days(today, -days)),
		},
		fields=["name", "last_visit", "win_back_sent_on"],
	):
		if member.win_back_sent_on and getdate(member.win_back_sent_on) >= getdate(member.last_visit):
			continue  # already sent for this absence
		if emails.send_win_back(frappe.get_doc("Gym Member", member.name)):
			sent += 1
		frappe.db.set_value("Gym Member", member.name, "win_back_sent_on", today, update_modified=False)
	return sent


def send_birthday_greetings(today=None) -> int:
	from gym_pulse.utils import emails

	today = getdate(today or nowdate())
	if not cint(get_settings().send_birthday_emails):
		return 0
	sent = 0
	for name in frappe.get_all(
		"Gym Member",
		filters={
			"status": ("in", ("Active", "Frozen")),
			"marketing_opt_in": 1,
			"email": ("is", "set"),
			"date_of_birth": ("is", "set"),
		},
		fields=["name", "date_of_birth"],
	):
		dob = getdate(name.date_of_birth)
		if (dob.month, dob.day) == (today.month, today.day) and emails.send_birthday(
			frappe.get_doc("Gym Member", name.name)
		):
			sent += 1
	return sent


def remind_certificate_expiry() -> int:
	from gym_pulse.utils.coaching import expiring_certificates

	rows = expiring_certificates(30)
	if rows:
		lines = [
			_("{0}: {1} expires on {2}").format(
				get_link_to_form("Gym Trainer", row.trainer, row.trainer_name),
				row.certification,
				frappe.format(row.valid_until, "Date"),
			)
			for row in rows
		]
		notify_managers(
			_("{0} trainer certificate(s) expire soon").format(len(rows)), "<br>".join(lines), "Gym Trainer"
		)
		for row in rows:
			frappe.db.set_value(
				"Gym Trainer Certification", row.name, "reminder_sent", 1, update_modified=False
			)
	return len(rows)


def membership_periods(
	include_trials: bool = False, branch: str | None = None, plan: str | None = None
) -> dict:
	"""Each member's membership periods, for the churn report."""
	filters = {"docstatus": 1, "status": ("!=", "Cancelled")}
	if branch:
		filters["branch"] = branch
	if plan:
		filters["plan"] = plan
	if not include_trials:
		trials = frappe.get_all("Gym Membership Plan", filters={"is_trial": 1}, pluck="name")
		if trials:
			filters["plan"] = ("not in", trials) if not plan else plan
	periods = defaultdict(list)
	for row in frappe.get_all("Gym Membership", filters=filters, fields=["member", "start_date", "end_date"]):
		if row.end_date and getdate(row.end_date) >= getdate(row.start_date):
			periods[row.member].append((getdate(row.start_date), getdate(row.end_date)))
	return dict(periods)
