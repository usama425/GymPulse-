"""Helpers for the print formats (registered in hooks.py under ``jinja``)."""

import frappe
from frappe.utils import money_in_words as _money_in_words

from gym_pulse.utils import calculations as calc
from gym_pulse.utils import qr


def gym_settings():
	return frappe.get_cached_doc("GymPulse Settings")


def member_qr(member: str, scale: int = 5) -> str:
	"""Data URI of the member's card QR code (the kiosk scans it)."""
	token = frappe.db.get_value("Gym Member", member, "qr_token")
	return qr.data_uri(qr.card_payload(token), scale=scale) if token else ""


def money_in_words(amount) -> str:
	return _money_in_words(amount)


def short_time(value) -> str:
	return calc.short_time(value)


def plan_terms(plan_name: str) -> list[str]:
	"""Plain-language rules of a plan, for the membership agreement."""
	from frappe import _

	plan = frappe.get_cached_doc("Gym Membership Plan", plan_name)
	terms = []
	if plan.plan_type == "Visit Pack":
		terms.append(_("{0} visits, valid for {1} days.").format(plan.visits_included, plan.validity_days))
	else:
		terms.append(_("Runs for {0} {1}.").format(plan.duration_value, _(plan.duration_unit).lower()))
	if plan.all_branches:
		terms.append(_("Valid at every branch."))
	else:
		terms.append(_("Valid at: {0}.").format(", ".join(r.branch for r in plan.branches)))
	if plan.access_from or plan.access_to:
		terms.append(
			_("Access from {0} to {1}.").format(
				calc.short_time(plan.access_from) or "00:00", calc.short_time(plan.access_to) or "23:59"
			)
		)
	if plan.max_visits_per_day:
		terms.append(_("Up to {0} visit(s) a day.").format(plan.max_visits_per_day))
	if plan.extra_zones:
		terms.append(_("Includes: {0}.").format(", ".join(r.zone for r in plan.extra_zones)))
	if plan.class_access == "No Classes":
		terms.append(_("Group classes are not included."))
	else:
		classes = (
			_("all classes")
			if plan.class_access == "All Classes"
			else ", ".join(r.class_type for r in plan.class_types)
		)
		limit = _("{0} a month").format(plan.classes_per_month) if plan.classes_per_month else _("unlimited")
		terms.append(_("Classes: {0} ({1}).").format(classes, limit))
	if plan.allow_freeze:
		terms.append(
			_("Can be frozen {0} time(s), {1} to {2} days in total{3}.").format(
				plan.max_freezes or _("any number of"),
				plan.min_freeze_days or 1,
				plan.max_freeze_days or _("unlimited"),
				(" · " + _("fee {0} per freeze").format(frappe.format(plan.freeze_fee, "Currency")))
				if plan.freeze_fee
				else "",
			)
		)
	else:
		terms.append(_("Cannot be frozen."))
	return terms


def workout_days(doc) -> list[dict]:
	"""Exercises of a workout plan grouped by day."""
	days = {}
	for row in doc.exercises:
		days.setdefault(row.day, []).append(row)
	return [{"day": day, "rows": rows} for day, rows in sorted(days.items(), key=lambda d: d[0])]


def assessment_rows(doc) -> list[dict]:
	from gym_pulse.utils.coaching import assessment_comparison

	return assessment_comparison(doc)
