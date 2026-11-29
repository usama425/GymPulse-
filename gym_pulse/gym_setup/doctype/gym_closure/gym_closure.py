# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, getdate

from gym_pulse.utils import calculations as calc
from gym_pulse.utils import memberships
from gym_pulse.utils.classes import cancel_session


class GymClosure(Document):
	def validate(self):
		if getdate(self.to_date) < getdate(self.from_date):
			frappe.throw(_("The closure ends before it starts."))
		self.days = calc.days_between(self.from_date, self.to_date)
		if self.days > 90:
			frappe.throw(_("A closure can last 90 days at most."))

	def on_submit(self):
		cancelled = extended = 0
		if self.cancel_classes:
			filters = {
				"status": "Scheduled",
				"session_date": ("between", (self.from_date, self.to_date)),
			}
			if self.branch:
				filters["branch"] = self.branch
			for name in frappe.get_all("Gym Class Session", filters=filters, pluck="name"):
				cancel_session(
					name,
					_("{0} is closed: {1}").format(self.branch or _("The gym"), self.reason),
					cint(self.notify_members),
				)
				cancelled += 1
		if self.extend_memberships:
			for row in frappe.get_all(
				"Gym Membership",
				filters={
					"docstatus": 1,
					"status": ("in", ("Active", "Frozen", "Scheduled")),
					"start_date": ("<=", self.to_date),
					"end_date": (">=", self.from_date),
				},
				fields=["name", "plan"],
			):
				plan = memberships.plan_dict(row.plan)
				if plan["plan_type"] == "Visit Pack" or not (
					not self.branch or calc.branch_allowed(plan, self.branch)
				):
					continue
				memberships.add_extension(
					row.name, self.days, "Closure", (self.doctype, self.name), note=self.reason
				)
				extended += 1
		self.db_set({"sessions_cancelled": cancelled, "memberships_extended": extended})
		frappe.msgprint(
			_("{0} classes cancelled, {1} memberships extended by {2} days.").format(
				cancelled, extended, self.days
			),
			alert=True,
		)

	def on_cancel(self):
		memberships.remove_extensions(self.doctype, self.name)
		if self.sessions_cancelled:
			frappe.msgprint(_("The classes cancelled for this closure stay cancelled."), alert=True)
