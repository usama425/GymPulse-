# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import re

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, getdate


def normalise(code: str) -> str:
	return re.sub(r"[^A-Za-z0-9]", "", code or "").upper()


class GymPromoCode(Document):
	def before_insert(self):
		self.code = normalise(self.code)

	def validate(self):
		if not self.code or not 3 <= len(self.code) <= 20:
			frappe.throw(_("A code has 3 to 20 letters or digits."))
		if self.is_new():
			self.code = normalise(self.code)
		elif normalise(self.code) != self.name:
			frappe.throw(_("Rename the promo code instead of editing its code."))
		if flt(self.discount_value) <= 0:
			frappe.throw(_("The discount must be more than zero."))
		if self.discount_type == "Percent" and flt(self.discount_value) > 100:
			frappe.throw(_("A percentage discount cannot be more than 100%."))
		if self.valid_from and self.valid_until and getdate(self.valid_until) < getdate(self.valid_from):
			frappe.throw(_("The code expires before it starts."))
		if (self.max_uses or 0) < 0:
			frappe.throw(_("Uses allowed cannot be negative."))
