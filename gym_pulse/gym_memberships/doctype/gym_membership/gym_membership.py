# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document

from gym_pulse.utils import memberships
from gym_pulse.utils.settings import require_branch


class GymMembership(Document):
	def validate(self):
		if self.docstatus == 0 and not self.source:
			self.source = "Front Desk"
		require_branch(self)
		memberships.validate_membership(self)

	def on_submit(self):
		memberships.on_submit(self)

	def before_cancel(self):
		memberships.before_cancel(self)

	def on_cancel(self):
		memberships.on_cancel(self)

	def before_update_after_submit(self):
		memberships.before_update_after_submit(self)

	def on_update_after_submit(self):
		memberships.on_update_after_submit(self)
