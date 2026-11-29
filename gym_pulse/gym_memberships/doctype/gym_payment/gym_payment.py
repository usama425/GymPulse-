# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document

from gym_pulse.utils import accounting, emails, payments


class GymPayment(Document):
	def validate(self):
		payments.validate_payment(self)

	def before_submit(self):
		payments.before_submit_payment(self)

	def on_submit(self):
		payments.refresh_references(self)
		accounting.make_payment_journal_entry(self)
		emails.queue_payment_receipt(self.name)

	def before_cancel(self):
		accounting.before_payment_cancel(self)

	def on_cancel(self):
		payments.refresh_references(self)

	@frappe.whitelist()
	def get_amounts_due(self):
		frappe.has_permission(self.doctype, "write", self, throw=True)
		if not self.member:
			return []
		return payments.open_dues(self.member)
