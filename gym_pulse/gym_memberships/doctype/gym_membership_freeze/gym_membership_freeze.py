# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import add_days, getdate, nowdate

from gym_pulse.utils import calculations as calc
from gym_pulse.utils import emails, memberships
from gym_pulse.utils.classes import cancel_member_bookings
from gym_pulse.utils.messages import throw_problems
from gym_pulse.utils.permissions import is_manager
from gym_pulse.utils.settings import setting


class GymMembershipFreeze(Document):
	def validate(self):
		membership = frappe.get_doc("Gym Membership", self.membership)
		if membership.member != self.member:
			frappe.throw(_("Membership {0} belongs to another member.").format(self.membership))
		if membership.docstatus != 1:
			frappe.throw(_("Submit the membership before freezing it."))
		self.days = calc.days_between(self.from_date, self.to_date)
		plan = memberships.plan_dict(membership.plan)
		self.fee = plan["freeze_fee"]
		if self.requested_online:
			earliest = add_days(nowdate(), max(int(setting("freeze_notice_days", 1) or 0), 0))
		elif is_manager():
			earliest = membership.start_date
		else:
			earliest = None
		problems = calc.freeze_problems(
			plan=plan,
			membership_status=membership.status,
			membership_start=membership.start_date,
			membership_end=membership.end_date,
			first=self.from_date,
			last=self.to_date,
			today=nowdate(),
			earlier=memberships.freeze_windows(membership.name, exclude=self.name),
			earliest_start=earliest,
		)
		throw_problems(problems, title=_("Cannot Freeze"))
		self.status = calc.freeze_status(
			self.docstatus, self.from_date, self.to_date, nowdate(), self.resumed_on
		)

	def on_submit(self):
		memberships.add_extension(
			self.membership, self.days, "Freeze", (self.doctype, self.name), note=_(self.reason), fee=self.fee
		)
		cancel_member_bookings(
			self.member, from_date=self.from_date, to_date=self.to_date, note=_("Membership frozen")
		)
		emails.send_freeze_confirmation(self)

	def before_cancel(self):
		if getdate(self.from_date) <= getdate(nowdate()) and not self.resumed_on and not is_manager():
			frappe.throw(_("This freeze has started: use Back Early instead of cancelling it."))

	def on_cancel(self):
		self.db_set("status", "Cancelled", update_modified=False)
		memberships.remove_extensions(self.doctype, self.name, fee=self.fee)

	@frappe.whitelist()
	def end_early(self, resume_date=None):
		"""The member is back before the freeze ends: give back the unused days."""
		frappe.has_permission(self.doctype, "submit", self, throw=True)
		resume = getdate(resume_date or nowdate())
		if self.docstatus != 1 or self.status != "Active":
			frappe.throw(_("Only a freeze that is running can end early."))
		if not getdate(self.from_date) < resume <= getdate(self.to_date):
			frappe.throw(
				_("The member can come back from {0} to {1}.").format(
					frappe.format(add_days(self.from_date, 1), "Date"), frappe.format(self.to_date, "Date")
				)
			)
		window = calc.freeze_window(self.from_date, self.to_date, resume)
		days_used = calc.days_between(*window) if window else 0
		self.db_set({"resumed_on": resume, "days_used": days_used, "status": "Ended Early"})
		memberships.set_extension_days(self.doctype, self.name, days_used)
		emails.send_freeze_confirmation(self, ended_early=True)
		return days_used
