# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document


class GymStudio(Document):
	def validate(self):
		if (self.capacity or 0) < 1:
			frappe.throw(_("Capacity must be at least 1."))
