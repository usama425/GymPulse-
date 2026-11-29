# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, getdate, nowdate

from gym_pulse.tests.factories import (
	MONTHLY,
	PREMIUM,
	TRIAL,
	days_ago,
	member,
	membership,
	pay,
	reset_caches,
	sample_gym,
)
from gym_pulse.utils import calculations as calc
from gym_pulse.utils import memberships


def freeze(doc, start_in, end_in):
	f = frappe.get_doc(
		{
			"doctype": "Gym Membership Freeze",
			"member": doc.member,
			"membership": doc.name,
			"from_date": add_days(nowdate(), start_in),
			"to_date": add_days(nowdate(), end_in),
			"reason": "Travel",
		}
	)
	f.insert()
	return f


class TestGymMembership(FrappeTestCase):
	def setUp(self):
		sample_gym()

	def tearDown(self):
		frappe.db.rollback()
		reset_caches()

	def test_price_dates_and_member_summary(self):
		doc = membership(member())
		self.assertEqual(getdate(doc.end_date), calc.term_end(nowdate(), "Time Based", 1, "Months"))
		self.assertEqual(doc.grand_total, 120)  # 100 + 20 joining fee, no tax
		self.assertEqual((doc.status, doc.payment_status), ("Active", "Unpaid"))
		summary = frappe.db.get_value(
			"Gym Member", doc.member, ["status", "current_plan", "outstanding_amount"], as_dict=True
		)
		self.assertEqual(
			(summary.status, summary.current_plan, summary.outstanding_amount), ("Active", MONTHLY, 120)
		)

	def test_renewal_follows_on_without_joining_fee(self):
		old = membership(member())
		new = memberships.make_renewal(old.name, submit=True)
		self.assertEqual(getdate(new.start_date), getdate(add_days(old.end_date, 1)))
		self.assertEqual((new.joining_fee, new.status), (0, "Scheduled"))
		self.assertEqual(frappe.db.get_value("Gym Membership", old.name, "renewal"), new.name)
		with self.assertRaises(frappe.ValidationError):
			memberships.make_renewal(old.name)

	def test_freeze_extends_and_moves_the_renewal(self):
		old = membership(member())
		renewal = memberships.make_renewal(old.name, submit=True)
		f = freeze(old, 2, 11)
		f.submit()
		old.reload()
		renewal.reload()
		self.assertEqual(old.extension_days, 10)
		self.assertEqual(getdate(old.end_date), getdate(add_days(old.base_end_date, 10)))
		self.assertEqual(getdate(renewal.start_date), getdate(add_days(old.end_date, 1)))
		f.cancel()
		old.reload()
		renewal.reload()
		self.assertEqual(old.extension_days, 0)
		self.assertEqual(getdate(renewal.start_date), getdate(add_days(old.base_end_date, 1)))

	def test_freeze_rules_apply(self):
		doc = membership(member())
		with self.assertRaises(frappe.ValidationError):
			freeze(doc, 1, 2)  # the plan's shortest freeze is 3 days

	def test_plan_change_credits_the_unused_days(self):
		old = membership(member(), start=days_ago(10))
		credit = calc.plan_change_credit(100, "Time Based", old.start_date, old.end_date, nowdate())
		new = memberships.change_plan(old.name, PREMIUM)
		old.reload()
		self.assertEqual(old.status, "Plan Changed")
		self.assertEqual(getdate(old.end_date), days_ago(1))
		self.assertEqual(new.credit_from_previous, credit)
		self.assertEqual(new.grand_total, calc.money(200 - credit))
		self.assertEqual(new.status, "Active")

	def test_overlapping_membership_is_refused(self):
		person = member()
		membership(person)
		with self.assertRaises(frappe.ValidationError):
			membership(person, start=add_days(nowdate(), 5))

	def test_free_trial_only_once(self):
		person = member()
		membership(person, plan=TRIAL)
		with self.assertRaises(frappe.ValidationError):
			membership(person, plan=TRIAL, start=add_days(nowdate(), 30))

	def test_cancel_needs_the_payments_cancelled_first(self):
		doc = membership(member())
		payment = pay(doc, 50)
		doc.reload()
		with self.assertRaises(frappe.ValidationError):
			doc.cancel()
		payment.cancel()
		doc.reload()
		doc.cancel()
		self.assertEqual(frappe.db.get_value("Gym Member", doc.member, "status"), "Prospect")

	def test_referral_adds_days_to_the_referrer(self):
		referrer = member("Referrer")
		theirs = membership(referrer)
		friend = member("Friend", referred_by=referrer)
		membership(friend)
		theirs.reload()
		self.assertEqual(theirs.extension_days, 7)
		self.assertTrue(frappe.db.get_value("Gym Member", friend, "referral_rewarded"))
