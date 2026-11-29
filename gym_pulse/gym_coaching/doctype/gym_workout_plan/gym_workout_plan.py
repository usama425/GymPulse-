# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import add_days, cint


class GymWorkoutPlan(Document):
	def validate(self):
		if cint(self.weeks) < 1 or cint(self.weeks) > 52:
			frappe.throw(_("A workout plan runs for 1 to 52 weeks."))
		if self.start_date:
			self.end_date = add_days(self.start_date, cint(self.weeks) * 7 - 1)
		self.days_per_week = len({row.day for row in self.exercises})
		if self.status == "Active" and not self.exercises:
			frappe.throw(_("Add the exercises before making the plan active."))

	def on_update(self):
		if self.status == "Active":
			for name in frappe.get_all(
				"Gym Workout Plan",
				filters={"member": self.member, "status": "Active", "name": ("!=", self.name)},
				pluck="name",
			):
				frappe.db.set_value("Gym Workout Plan", name, "status", "Archived")
