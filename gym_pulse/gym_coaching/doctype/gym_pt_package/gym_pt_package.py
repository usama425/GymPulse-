# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, flt


class GymPTPackage(Document):
	def validate(self):
		if cint(self.sessions) < 1 or cint(self.validity_days) < 1:
			frappe.throw(_("A package has at least one session and lasts at least one day."))
		if flt(self.price) < 0:
			frappe.throw(_("The price cannot be negative."))
		if not 15 <= cint(self.session_minutes or 60) <= 240:
			frappe.throw(_("A session lasts between 15 and 240 minutes."))
