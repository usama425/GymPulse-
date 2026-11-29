# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document


class GymClassType(Document):
	def validate(self):
		if not 5 <= (self.default_duration or 0) <= 600:
			frappe.throw(_("A class lasts between 5 and 600 minutes."))
		if (self.default_capacity or 0) < 1:
			frappe.throw(_("Capacity must be at least 1."))
