# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe.tests.utils import FrappeTestCase

from gym_pulse.tests.factories import days_ago, member, membership, pay, reset_caches, sample_gym
from gym_pulse.utils import memberships


class TestGymPayment(FrappeTestCase):
	def setUp(self):
		sample_gym()

	def tearDown(self):
		frappe.db.rollback()
		reset_caches()

	def test_partial_payment_then_cancel(self):
		doc = membership(member())
		payment = pay(doc, 50)
		doc.reload()
		self.assertEqual(
			(doc.paid_amount, doc.outstanding_amount, doc.payment_status), (50, 70, "Partly Paid")
		)
		payment.cancel()
		doc.reload()
		self.assertEqual((doc.outstanding_amount, doc.payment_status), (120, "Unpaid"))

	def test_overpayment_is_refused(self):
		doc = membership(member())
		with self.assertRaises(frappe.ValidationError):
			pay(doc, 500)

	def test_payment_is_shared_oldest_first(self):
		person = member()
		first = membership(person, start=days_ago(40))
		second = memberships.make_renewal(first.name, submit=True)
		payment = frappe.get_doc(
			{"doctype": "Gym Payment", "member": person, "payment_mode": "Cash", "paid_amount": 150}
		)
		payment.insert()
		payment.submit()
		first.reload()
		second.reload()
		self.assertEqual(first.outstanding_amount, 0)
		self.assertEqual(second.outstanding_amount, 70)  # renewal: 100, no joining fee
		self.assertEqual(frappe.db.get_value("Gym Member", person, "outstanding_amount"), 70)
