# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document

from gym_pulse.utils import classes


class GymClassSession(Document):
	def validate(self):
		classes.validate_session(self)

	def on_update(self):
		if not self.is_new() and not self.flags.in_insert:
			before = self.get_doc_before_save()
			if before and before.capacity != self.capacity:
				classes.update_counts(self.name)
				if self.capacity > before.capacity and self.status == "Scheduled":
					classes.promote_waitlist(self)
					classes.update_counts(self.name)
		classes.class_changed(self.name)
