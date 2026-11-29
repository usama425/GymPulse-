# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, flt

from gym_pulse.utils import calculations as calc


class GymMembershipPlan(Document):
	def validate(self):
		if flt(self.price) < 0 or flt(self.joining_fee) < 0 or flt(self.freeze_fee) < 0:
			frappe.throw(_("Prices cannot be negative."))
		if self.is_trial and (flt(self.price) or flt(self.joining_fee)):
			frappe.throw(_("A free trial has no price and no joining fee."))
		if self.plan_type == "Visit Pack":
			if cint(self.visits_included) < 1:
				frappe.throw(_("A visit pack includes at least one visit."))
			if cint(self.validity_days) < 1:
				frappe.throw(_("Say how many days the visit pack is valid for."))
		elif cint(self.duration_value) < 1:
			frappe.throw(_("Say how long the plan lasts."))
		if not self.all_branches and not self.branches:
			frappe.throw(_("Choose the branches, or tick Valid at Every Branch."))
		if self.class_access == "Selected Classes" and not self.class_types:
			frappe.throw(_("Choose the classes included."))
		if cint(self.classes_per_month) < 0 or cint(self.max_visits_per_day) < 0:
			frappe.throw(_("Limits cannot be negative."))
		if (self.access_from and not self.access_to) or (self.access_to and not self.access_from):
			frappe.throw(_("Give both access times, or neither."))
		if self.access_from and calc.to_time(self.access_from) == calc.to_time(self.access_to):
			frappe.throw(_("Access starts and ends at the same time."))
		if self.allow_freeze:
			if cint(self.min_freeze_days) < 1:
				self.min_freeze_days = 1
			if cint(self.max_freeze_days) and cint(self.max_freeze_days) < cint(self.min_freeze_days):
				frappe.throw(_("The total days frozen cannot be less than the shortest freeze."))
		premium = [
			row.zone
			for row in self.extra_zones
			if frappe.db.get_value("Gym Zone", row.zone, "open_to_all_plans")
		]
		if premium:
			frappe.msgprint(
				_("{0} is already included in every plan.").format(", ".join(premium)),
				indicator="blue",
				alert=True,
			)
