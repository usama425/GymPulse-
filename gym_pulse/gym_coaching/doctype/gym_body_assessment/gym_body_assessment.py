# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, getdate, nowdate

from gym_pulse.utils import coaching

RANGES = {
	"height_cm": (80, 250),
	"weight_kg": (20, 400),
	"body_fat_percent": (2, 70),
	"body_water_percent": (20, 80),
	"resting_heart_rate": (25, 220),
	"systolic_bp": (60, 260),
	"diastolic_bp": (30, 160),
}


class GymBodyAssessment(Document):
	def validate(self):
		if getdate(self.assessment_date) > getdate(nowdate()):
			frappe.throw(_("An assessment cannot be dated in the future."))
		coaching.assessment_metrics(self)
		for field, (low, high) in RANGES.items():
			value = flt(self.get(field))
			if value and not low <= value <= high:
				frappe.throw(
					_("{0} should be between {1} and {2}.").format(_(self.meta.get_label(field)), low, high)
				)
