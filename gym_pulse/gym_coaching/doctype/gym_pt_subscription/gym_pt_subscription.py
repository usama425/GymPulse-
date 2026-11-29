# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, nowdate

from gym_pulse.utils import calculations as calc
from gym_pulse.utils import coaching
from gym_pulse.utils.memberships import update_member_summary


class GymPTSubscription(Document):
	def validate(self):
		coaching.subscription_amounts(self)
		if self.trainer and frappe.db.get_value("Gym Trainer", self.trainer, "status") == "Left":
			frappe.throw(_("This trainer has left the gym."))
		self.status = calc.pt_subscription_status(
			self.docstatus, self.sessions_total, self.sessions_used or 0, self.expiry_date, nowdate()
		)

	def on_submit(self):
		coaching.refresh_subscription(self.name)
		update_member_summary(self.member)

	def before_cancel(self):
		if flt(self.paid_amount) > 0:
			frappe.throw(_("Cancel the payments for this package first."))
		if frappe.db.exists(
			"Gym PT Session",
			{"subscription": self.name, "status": ("in", ("Scheduled", "Completed", "No Show"))},
		):
			frappe.throw(_("Sessions are booked or used from this package: cancel them first."))

	def on_cancel(self):
		self.db_set("status", "Cancelled", update_modified=False)
		update_member_summary(self.member)
