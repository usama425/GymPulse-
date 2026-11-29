# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document

from gym_pulse.utils import coaching


class GymPTSession(Document):
	def validate(self):
		coaching.validate_pt_session(self)

	def on_update(self):
		coaching.after_pt_session_change(self)

	def after_delete(self):
		coaching.refresh_subscription(self.subscription)
