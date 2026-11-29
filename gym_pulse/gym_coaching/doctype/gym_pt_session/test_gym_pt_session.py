# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, nowdate

from gym_pulse.tests.factories import member, reset_caches, sample_gym, trainer

PACKAGE = "Test PT Two"


class TestGymPTSession(FrappeTestCase):
	def setUp(self):
		sample_gym()
		if not frappe.db.exists("Gym PT Package", PACKAGE):
			frappe.get_doc(
				{
					"doctype": "Gym PT Package",
					"package_name": PACKAGE,
					"sessions": 2,
					"validity_days": 30,
					"price": 100,
				}
			).insert(ignore_permissions=True)

	def tearDown(self):
		frappe.db.rollback()
		reset_caches()

	def book(self, person, subscription, at):
		return frappe.get_doc(
			{
				"doctype": "Gym PT Session",
				"member": person,
				"trainer": trainer(),
				"subscription": subscription,
				"session_date": add_days(nowdate(), 1),
				"start_time": at,
				"duration": 60,
			}
		).insert()

	def test_package_limits_the_sessions(self):
		person = member()
		sub = frappe.get_doc(
			{
				"doctype": "Gym PT Subscription",
				"member": person,
				"package": PACKAGE,
				"trainer": trainer(),
				"start_date": nowdate(),
			}
		)
		sub.insert()
		sub.submit()
		self.book(person, sub.name, "08:00:00")
		self.book(person, sub.name, "10:00:00")
		sub.reload()
		self.assertEqual((sub.sessions_booked, sub.sessions_remaining), (2, 0))
		with self.assertRaises(frappe.ValidationError):
			self.book(person, sub.name, "12:00:00")

	def test_trainer_cannot_be_double_booked(self):
		first, second = member("One"), member("Two")
		doc = frappe.get_doc(
			{
				"doctype": "Gym PT Session",
				"member": first,
				"trainer": trainer(),
				"complimentary": 1,
				"session_date": add_days(nowdate(), 1),
				"start_time": "09:00:00",
				"duration": 60,
			}
		).insert()
		clash = frappe.get_doc(
			{
				"doctype": "Gym PT Session",
				"member": second,
				"trainer": trainer(),
				"complimentary": 1,
				"session_date": add_days(nowdate(), 1),
				"start_time": "09:30:00",
				"duration": 60,
			}
		)
		with self.assertRaises(frappe.ValidationError):
			clash.insert()
		self.assertTrue(doc.name)
