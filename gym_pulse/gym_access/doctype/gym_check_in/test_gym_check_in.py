# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

from datetime import timedelta

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, now_datetime, nowdate

from gym_pulse.tests.factories import (
	BRANCH,
	PACK,
	days_ago,
	member,
	membership,
	pay,
	reset_caches,
	sample_gym,
	session,
)
from gym_pulse.utils import access, classes


class TestGymCheckIn(FrappeTestCase):
	def setUp(self):
		sample_gym()

	def tearDown(self):
		frappe.db.rollback()
		reset_caches()

	def test_allowed_then_repeat_scan(self):
		person = member()
		pay(membership(person))
		first = access.check_in(person, BRANCH, method="Kiosk Scan")
		self.assertTrue(first["allowed"])
		self.assertFalse(first["repeat"])
		again = access.check_in(person, BRANCH, method="Kiosk Scan")
		self.assertTrue(again["repeat"])
		self.assertEqual(frappe.db.count("Gym Check In", {"member": person}), 1)

	def test_refusals_are_logged(self):
		person = member()
		result = access.check_in(person, BRANCH, method="Kiosk Scan")
		self.assertFalse(result["allowed"])
		self.assertEqual(frappe.db.get_value("Gym Check In", {"member": person}, "result"), "Denied")

	def test_visit_pack_runs_out(self):
		person = member()
		pack = membership(person, plan=PACK)
		pay(pack)
		for _visit in range(2):
			result = access.check_in(person, BRANCH)
			self.assertTrue(result["allowed"])
			access.check_out(result["check_in"])
		self.assertFalse(access.check_in(person, BRANCH)["allowed"])
		self.assertEqual(frappe.db.get_value("Gym Membership", pack.name, "visits_remaining"), 0)

	def test_overdue_payment_is_refused(self):
		person = member()
		membership(person, start=days_ago(10))  # due 7 days after the start, never paid
		self.assertFalse(access.check_in(person, BRANCH)["allowed"])

	def test_frozen_membership_is_refused(self):
		person = member()
		doc = membership(person, start=days_ago(5))
		pay(doc)
		frappe.get_doc(
			{
				"doctype": "Gym Membership Freeze",
				"member": person,
				"membership": doc.name,
				"from_date": nowdate(),
				"to_date": add_days(nowdate(), 5),
				"reason": "Medical",
			}
		).insert().submit()
		self.assertFalse(access.check_in(person, BRANCH)["allowed"])

	def test_check_in_marks_class_attendance(self):
		start = now_datetime() + timedelta(minutes=20)
		if (start + timedelta(minutes=30)).date() != start.date() or start.date() != now_datetime().date():
			self.skipTest("too close to midnight")
		person = member()
		pay(membership(person))
		booking = classes.book(session(starts_in=timedelta(minutes=20)).name, person)
		access.check_in(person, BRANCH)
		self.assertEqual(frappe.db.get_value("Gym Class Booking", booking.name, "status"), "Attended")
