# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import get_datetime

from gym_pulse.utils import access

LOCKED = ("member", "branch", "zone", "check_in_time", "result", "method")


class GymCheckIn(Document):
	def before_insert(self):
		access.prepare(self)

	def validate(self):
		if not self.is_new():
			before = self.get_doc_before_save()
			for field in LOCKED:
				old, new = (before.get(field) if before else None), self.get(field)
				if field == "check_in_time":
					old, new = get_datetime(old) if old else None, get_datetime(new) if new else None
				if before and (old or None) != (new or None):
					frappe.throw(
						_("A check-in cannot be changed after it is recorded ({0}).").format(
							_(self.meta.get_label(field))
						)
					)
		if self.check_out_time:
			if self.result != "Allowed":
				frappe.throw(_("Only an allowed check-in can be checked out."))
			if get_datetime(self.check_out_time) < get_datetime(self.check_in_time):
				frappe.throw(_("The check-out time is before the check-in time."))
			self.duration_minutes = int(
				(get_datetime(self.check_out_time) - get_datetime(self.check_in_time)).total_seconds() // 60
			)
		else:
			self.duration_minutes = 0

	def after_insert(self):
		access.after_insert(self)
