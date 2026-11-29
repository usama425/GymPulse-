# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

from datetime import timedelta

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import now_datetime

from gym_pulse.tests.factories import PREMIUM, days_ago, member, membership, reset_caches, sample_gym, session
from gym_pulse.utils import classes

BOOKING = "Gym Class Booking"


class TestGymClassBooking(FrappeTestCase):
	def setUp(self):
		sample_gym()

	def tearDown(self):
		frappe.flags.in_gym_demo = False
		frappe.db.rollback()
		reset_caches()

	def two_members(self):
		a, b = member("A"), member("B")
		membership(a)
		membership(b)
		return a, b

	def test_full_class_goes_to_the_waitlist(self):
		s = session(capacity=1)
		a, b = self.two_members()
		first, second = classes.book(s.name, a), classes.book(s.name, b)
		self.assertEqual((first.status, second.status, second.waitlist_position), ("Booked", "Waitlisted", 1))
		s.reload()
		self.assertEqual((s.booked_count, s.waitlist_count, s.spots_left), (1, 1, 0))

	def test_cancelling_moves_the_waitlist_up(self):
		s = session(capacity=1)
		a, b = self.two_members()
		first, second = classes.book(s.name, a), classes.book(s.name, b)
		classes.cancel_booking(first.name, member=a)
		self.assertEqual(frappe.db.get_value(BOOKING, first.name, "status"), "Cancelled")
		self.assertEqual(frappe.db.get_value(BOOKING, second.name, "status"), "Booked")

	def test_late_cancellation(self):
		start = now_datetime() + timedelta(minutes=70)
		if (start + timedelta(minutes=30)).date() != start.date():
			self.skipTest("too close to midnight")
		person = member()
		membership(person)
		booking = classes.book(session(starts_in=timedelta(minutes=70)).name, person)
		classes.cancel_booking(booking.name, member=person)
		self.assertEqual(frappe.db.get_value(BOOKING, booking.name, "status"), "Late Cancel")

	def test_monthly_class_limit(self):
		person = member()
		membership(person)  # Test Monthly includes 2 classes a month
		sessions = [session(at=at) for at in ("08:00:00", "10:00:00", "12:00:00")]
		classes.book(sessions[0].name, person)
		classes.book(sessions[1].name, person)
		with self.assertRaises(frappe.ValidationError):
			classes.book(sessions[2].name, person)

	def test_no_shows_pause_online_booking(self):
		person = member()
		membership(person, plan=PREMIUM, start=days_ago(20))
		frappe.flags.in_gym_demo = True  # write past bookings with their final status
		for offset in (3, 4, 5):
			past = session(day=days_ago(offset), at="08:00:00")
			doc = frappe.get_doc(
				{"doctype": BOOKING, "session": past.name, "member": person, "status": "No Show"}
			)
			doc.flags.import_history = True
			doc.insert(ignore_permissions=True)
		frappe.flags.in_gym_demo = False
		upcoming = session()
		with self.assertRaises(frappe.ValidationError):
			classes.book(upcoming.name, person, source="Website")
		self.assertEqual(classes.book(upcoming.name, person).status, "Booked")  # the desk can still book
