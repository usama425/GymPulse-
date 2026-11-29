# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import re

import frappe
from frappe import _
from frappe.model.document import Document

from gym_pulse.utils import calculations as calc


class GymBranch(Document):
	def validate(self):
		self.branch_code = re.sub(r"[^A-Za-z0-9]", "", self.branch_code or "").upper()
		if not 1 <= len(self.branch_code) <= 10:
			frappe.throw(_("The code uses 1 to 10 letters or digits."))
		if (self.max_occupancy or 0) < 0:
			frappe.throw(_("The occupancy limit cannot be negative."))
		by_day = {}
		for row in self.opening_hours:
			opens, closes = calc.to_time(row.opens), calc.to_time(row.closes)
			if not opens or not closes or closes <= opens:
				frappe.throw(
					_(
						"Row {0}: closing time must be after opening time (use Open 24 Hours for round-the-clock)."
					).format(row.idx)
				)
			for other_opens, other_closes in by_day.get(row.weekday, []):
				if opens < other_closes and other_opens < closes:
					frappe.throw(
						_("Row {0}: overlaps another opening period on {1}.").format(row.idx, _(row.weekday))
					)
			by_day.setdefault(row.weekday, []).append((opens, closes))
