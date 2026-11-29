# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

from datetime import timedelta

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, getdate, now_datetime

from gym_pulse.utils import calculations as calc
from gym_pulse.utils import classes

KEY_FIELDS = (
	"class_type",
	"trainer",
	"studio",
	"branch",
	"start_time",
	"duration",
	"capacity",
	"valid_from",
	"valid_until",
	"is_active",
	*calc.WEEKDAY_FIELDS,
)


class GymClassSchedule(Document):
	def validate(self):
		kind = frappe.get_cached_doc("Gym Class Type", self.class_type)
		if not cint(self.duration):
			self.duration = kind.default_duration
		if not cint(self.capacity):
			self.capacity = kind.default_capacity
		studio = frappe.get_cached_doc("Gym Studio", self.studio)
		if studio.branch != self.branch:
			frappe.throw(_("Studio {0} is at {1}, not {2}.").format(self.studio, studio.branch, self.branch))
		if cint(studio.capacity) and cint(self.capacity) > cint(studio.capacity):
			frappe.throw(_("{0} holds {1} people at most.").format(self.studio, studio.capacity))
		if not 5 <= cint(self.duration) <= 600:
			frappe.throw(_("A class lasts between 5 and 600 minutes."))
		days = classes.schedule_weekdays(self)
		if not days:
			frappe.throw(_("Tick at least one day."))
		if self.valid_until and getdate(self.valid_until) < getdate(self.valid_from):
			frappe.throw(_("The schedule ends before it starts."))
		starts = calc.combine("2000-01-01", self.start_time)
		if (starts + timedelta(minutes=cint(self.duration))).date() != starts.date():
			frappe.throw(_("A class must end before midnight."))
		trainer_status = frappe.db.get_value("Gym Trainer", self.trainer, "status")
		if self.is_active and trainer_status == "Left":
			frappe.throw(_("This trainer has left the gym."))
		short = {
			"Monday": "Mon",
			"Tuesday": "Tue",
			"Wednesday": "Wed",
			"Thursday": "Thu",
			"Friday": "Fri",
			"Saturday": "Sat",
			"Sunday": "Sun",
		}
		self.title = "{0} · {1} · {2}".format(
			self.class_type, " ".join(_(short[d]) for d in days), calc.short_time(self.start_time)
		)

	def after_insert(self):
		if self.is_active:
			result = classes.generate_sessions(self.name)
			if result["created"]:
				frappe.msgprint(_("{0} class sessions created.").format(result["created"]), alert=True)

	def on_update(self):
		if self.is_new() or self.flags.in_insert:
			return
		before = self.get_doc_before_save()
		if before and any(before.get(f) != self.get(f) for f in KEY_FIELDS):
			upcoming = frappe.db.count(
				"Gym Class Session",
				{"schedule": self.name, "status": "Scheduled", "starts_at": (">", now_datetime())},
			)
			if upcoming:
				frappe.msgprint(
					_(
						"{0} upcoming sessions still follow the old schedule. Use <b>Update Upcoming Sessions</b> to apply the changes."
					).format(upcoming),
					indicator="orange",
					alert=True,
				)

	@frappe.whitelist()
	def update_upcoming_sessions(self):
		frappe.has_permission(self.doctype, "write", self, throw=True)
		return classes.update_future_sessions(self.name)

	@frappe.whitelist()
	def create_sessions(self):
		frappe.has_permission(self.doctype, "write", self, throw=True)
		return classes.generate_sessions(self.name)
