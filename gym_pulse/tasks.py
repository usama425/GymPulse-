"""Scheduled jobs (see scheduler_events in hooks.py)."""

import frappe

from gym_pulse.utils import access, classes, coaching, memberships, retention


def _step(label: str, method, *args):
	"""Run one step of a job; a failure is logged and rolled back without stopping the next steps."""
	frappe.db.savepoint("gym_step")
	try:
		return method(*args)
	except Exception:
		frappe.db.rollback(save_point="gym_step")
		frappe.log_error(title=f"GymPulse: {label} failed")
		return None


def process_class_sessions():
	_step("finishing classes", classes.process_sessions)


def auto_check_out():
	_step("automatic check-out", access.auto_check_out)


def daily_maintenance():
	steps = (
		("membership statuses", memberships.refresh_statuses),
		("automatic renewals", memberships.process_auto_renewals),
		("renewal reminders", memberships.send_renewal_reminders),
		("training package statuses", coaching.refresh_subscription_statuses),
		("class sessions", classes.generate_sessions),
		("churn scores", retention.update_churn_scores),
		("win-back emails", retention.send_win_back_emails),
		("birthday emails", retention.send_birthday_greetings),
		("certificate reminders", retention.remind_certificate_expiry),
	)
	for label, method in steps:
		_step(label, method)
		frappe.db.commit()
