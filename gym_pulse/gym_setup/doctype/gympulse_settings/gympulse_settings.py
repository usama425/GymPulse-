# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import secrets

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint

from gym_pulse.utils import calculations as calc

NON_NEGATIVE = (
	"payment_due_days",
	"auto_renew_days_before",
	"referral_reward_days",
	"churn_grace_days",
	"cooldown_minutes",
	"match_class_minutes",
	"booking_window_days",
	"booking_closes_minutes",
	"max_open_bookings",
	"cancel_cutoff_hours",
	"waitlist_size",
	"waitlist_cutoff_minutes",
	"no_show_limit",
	"no_show_window_days",
	"booking_ban_days",
	"class_reminder_hours",
	"win_back_email_days",
	"freeze_notice_days",
	"online_start_days",
	"min_member_age",
)


class GymPulseSettings(Document):
	def validate(self):
		for fieldname in NON_NEGATIVE:
			if cint(self.get(fieldname)) < 0:
				frappe.throw(_("{0} cannot be negative.").format(_(self.meta.get_label(fieldname))))
		if not 0 <= (self.tax_rate or 0) <= 100:
			frappe.throw(_("The tax rate must be between 0 and 100%."))
		if (
			not 0 <= (self.max_discount_percent or 0) <= 100
			or not 0 <= (self.renewal_discount_percent or 0) <= 100
		):
			frappe.throw(_("Discounts must be between 0 and 100%."))
		self.renewal_reminder_days = ",".join(str(d) for d in calc.parse_day_list(self.renewal_reminder_days))
		if cint(self.auto_checkout_hours) < 1:
			self.auto_checkout_hours = 4
		if cint(self.qr_rotation_seconds) < 10:
			frappe.throw(_("The door code should change at most every 10 seconds."))
		if cint(self.risk_days_absent_high) <= cint(self.risk_days_absent_medium):
			frappe.throw(_("High churn risk must start later than medium churn risk."))
		if not self.get_password("qr_secret", raise_exception=False):
			self.qr_secret = secrets.token_hex(32)

	@frappe.whitelist()
	def reset_door_secret(self):
		"""A new secret makes every door code shown so far useless at once."""
		frappe.only_for(("System Manager", "Gym Manager"))
		self.qr_secret = secrets.token_hex(32)
		self.save()
		return True
