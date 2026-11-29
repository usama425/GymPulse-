"""Test data for the integration tests: a small gym of its own (so tests never touch real records)."""

from datetime import timedelta

import frappe
from frappe.utils import add_days, getdate, now_datetime, nowdate

BRANCH, STUDIO, TRAINER_NAME, CLASS = "Test Branch", "Test Studio", "Test Trainer", "Test Spin"
MONTHLY, PREMIUM, PACK, TRIAL = "Test Monthly", "Test Premium", "Test Pack", "Test Trial"

SETTINGS = {
	"require_waiver": 1,
	"payment_due_days": 7,
	"block_check_in_when_overdue": 1,
	"enforce_opening_hours": 1,
	"enforce_occupancy": 1,
	"cooldown_minutes": 5,
	"tax_rate": 0,
	"booking_window_days": 7,
	"booking_closes_minutes": 15,
	"cancel_cutoff_hours": 2,
	"enable_waitlist": 1,
	"waitlist_size": 5,
	"waitlist_cutoff_minutes": 60,
	"max_open_bookings": 6,
	"no_show_limit": 3,
	"no_show_window_days": 30,
	"booking_ban_days": 7,
	"referral_reward_days": 7,
	"waive_joining_fee_on_renewal": 1,
	"renewal_discount_percent": 0,
	"plan_change_fee": 0,
	"allow_downgrades": 0,
	"match_class_minutes": 30,
}


def reset_caches():
	frappe.clear_document_cache("GymPulse Settings", "GymPulse Settings")
	for doctype, name in (
		("Gym Branch", BRANCH),
		("Gym Membership Plan", MONTHLY),
		("Gym Membership Plan", PACK),
	):
		frappe.clear_document_cache(doctype, name)


def settings(**values):
	for key, value in {**SETTINGS, **values}.items():
		frappe.db.set_single_value("GymPulse Settings", key, value)
	reset_caches()


def _ensure(doctype, name, values):
	if not frappe.db.exists(doctype, name):
		frappe.get_doc({"doctype": doctype, **values}).insert(ignore_permissions=True)


def sample_gym():
	"""Roles, masters and a branch that is always open with a studio, a trainer, a class and four plans."""
	from gym_pulse.install import create_masters, create_roles, setup_settings

	create_roles()
	create_masters()
	setup_settings()
	settings()
	_ensure(
		"Gym Branch",
		BRANCH,
		{"branch_name": BRANCH, "branch_code": "TB", "open_24_hours": 1, "max_occupancy": 0},
	)
	_ensure("Gym Studio", STUDIO, {"studio_name": STUDIO, "branch": BRANCH, "capacity": 30})
	_ensure(
		"Gym Class Type",
		CLASS,
		{"class_name": CLASS, "category": "Cycling", "default_duration": 30, "default_capacity": 10},
	)
	if not frappe.db.exists("Gym Trainer", {"trainer_name": TRAINER_NAME}):
		frappe.get_doc({"doctype": "Gym Trainer", "trainer_name": TRAINER_NAME, "status": "Active"}).insert(
			ignore_permissions=True
		)
	plans = [
		{
			"plan_name": MONTHLY,
			"price": 100,
			"joining_fee": 20,
			"duration_value": 1,
			"duration_unit": "Months",
			"classes_per_month": 2,
			"min_freeze_days": 3,
			"max_freeze_days": 30,
			"max_freezes": 2,
		},
		{
			"plan_name": PREMIUM,
			"price": 200,
			"joining_fee": 20,
			"duration_value": 1,
			"duration_unit": "Months",
		},
		{
			"plan_name": PACK,
			"plan_type": "Visit Pack",
			"price": 40,
			"visits_included": 2,
			"validity_days": 30,
			"allow_freeze": 0,
		},
		{
			"plan_name": TRIAL,
			"plan_type": "Visit Pack",
			"price": 0,
			"visits_included": 1,
			"validity_days": 7,
			"is_trial": 1,
			"allow_freeze": 0,
		},
	]
	for plan in plans:
		_ensure("Gym Membership Plan", plan["plan_name"], plan)
	reset_caches()
	return BRANCH


def trainer() -> str:
	return frappe.db.get_value("Gym Trainer", {"trainer_name": TRAINER_NAME}, "name")


def member(first_name="Test", last_name=None, **values):
	doc = frappe.get_doc(
		{
			"doctype": "Gym Member",
			"first_name": first_name,
			"last_name": last_name or frappe.generate_hash(length=6),
			"paper_waiver_signed": 1,
			"home_branch": BRANCH,
			**values,
		}
	)
	doc.insert(ignore_permissions=True)
	return doc.name


def membership(member_name, plan=MONTHLY, start=None, submit=True, **values):
	doc = frappe.get_doc(
		{
			"doctype": "Gym Membership",
			"member": member_name,
			"plan": plan,
			"start_date": start or nowdate(),
			"branch": BRANCH,
			**values,
		}
	)
	doc.insert(ignore_permissions=True)
	if submit:
		doc.submit()
	return doc


def pay(doc, amount=None):
	from gym_pulse.utils.payments import record_payment

	return record_payment(
		doc.member,
		amount if amount is not None else doc.outstanding_amount,
		"Cash",
		against=(doc.doctype, doc.name),
	)


def session(day=None, at="10:00:00", capacity=10, duration=30, starts_in: timedelta | None = None):
	"""A class tomorrow at 10:00 by default; ``starts_in`` puts it that far from now instead."""
	if starts_in is not None:
		start = now_datetime() + starts_in
		day, at = start.date(), start.strftime("%H:%M:00")
	doc = frappe.get_doc(
		{
			"doctype": "Gym Class Session",
			"class_type": CLASS,
			"trainer": trainer(),
			"branch": BRANCH,
			"studio": STUDIO,
			"session_date": day or add_days(nowdate(), 1),
			"start_time": at,
			"duration": duration,
			"capacity": capacity,
		}
	)
	doc.insert(ignore_permissions=True)
	return doc


def days_ago(days: int):
	return getdate(add_days(nowdate(), -days))
