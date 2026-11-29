# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import validate_email_address

from gym_pulse.utils import calculations as calc
from gym_pulse.utils.coaching import sync_trainer_user


class GymTrainer(Document):
	def validate(self):
		if self.email:
			validate_email_address(self.email.strip(), throw=True)
		for row in self.availability:
			if calc.to_time(row.to_time) <= calc.to_time(row.from_time):
				frappe.throw(_("Availability row {0}: 'To' must be after 'From'.").format(row.idx))
		if self.pt_pay_type == "Percent of Session Value" and not 0 <= (self.pt_pay_value or 0) <= 100:
			frappe.throw(_("The personal training percentage must be between 0 and 100."))
		if self.has_value_changed("status") and self.status == "Left" and not self.is_new():
			active = frappe.db.count("Gym Class Schedule", {"trainer": self.name, "is_active": 1})
			if active:
				frappe.msgprint(
					_("{0} active class schedules still name this trainer: give them a new trainer.").format(
						active
					),
					indicator="orange",
				)

	def on_update(self):
		sync_trainer_user(self)
