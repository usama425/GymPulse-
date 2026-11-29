# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document

from gym_pulse.utils import classes


class GymClassBooking(Document):
	def validate(self):
		if self.is_new():
			classes.prepare_booking(self)
			return
		before = self.get_doc_before_save()
		if not before:
			return
		for field in ("session", "member"):
			if before.get(field) != self.get(field):
				frappe.throw(_("Make a new booking instead of changing the class or the member."))
		if before.status != self.status and not self.flags.status_change:
			frappe.throw(_("Use the buttons to cancel a booking or take attendance."))

	def after_insert(self):
		classes.after_booking(self)

	def on_trash(self):
		if self.status in ("Booked", "Waitlisted"):
			frappe.throw(_("Cancel the booking instead of deleting it."))

	def after_delete(self):
		classes.update_counts(self.session)
