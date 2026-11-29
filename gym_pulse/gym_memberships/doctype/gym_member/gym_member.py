# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import re

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, getdate, now_datetime, nowdate, validate_email_address

from gym_pulse.utils import qr
from gym_pulse.utils.permissions import MEMBER_ROLE
from gym_pulse.utils.settings import setting

PARQ_FIELDS = (
	"parq_heart_condition",
	"parq_chest_pain_activity",
	"parq_chest_pain_rest",
	"parq_dizziness",
	"parq_joint_problem",
	"parq_bp_medication",
	"parq_other_reason",
)


class GymMember(Document):
	def validate(self):
		self.first_name = (self.first_name or "").strip()
		self.last_name = (self.last_name or "").strip()
		self.full_name = " ".join(p for p in (self.first_name, self.last_name) if p)
		if self.email:
			self.email = self.email.strip().lower()
			validate_email_address(self.email, throw=True)
		if self.mobile and len(re.sub(r"\D", "", self.mobile)) < 7:
			frappe.throw(_("Enter a valid mobile number."))
		if self.date_of_birth and getdate(self.date_of_birth) > getdate(nowdate()):
			frappe.throw(_("The date of birth is in the future."))
		if self.referred_by and self.referred_by == self.name:
			frappe.throw(_("A member cannot refer themselves."))
		if not self.qr_token:
			self.qr_token = qr.new_token()
		self.set_health_flag()
		self.set_waiver()

	def set_health_flag(self):
		if any(cint(self.get(f)) for f in PARQ_FIELDS):
			self.health_flag = "Cleared" if cint(self.clearance_received) else "Clearance Needed"
		else:
			self.health_flag = ""

	def set_waiver(self):
		signed = bool(self.waiver_signature or cint(self.paper_waiver_signed) or self.waiver_signed_name)
		if signed and not self.waiver_signed_on:
			self.waiver_signed_on = now_datetime()
		self.waiver_signed = int(signed)
		if not signed:
			self.waiver_signed_on = None

	def after_insert(self):
		self.ensure_portal_user()

	def on_update(self):
		if not self.is_new() and self.has_value_changed("email") and self.email and not self.user:
			self.ensure_portal_user()

	def ensure_portal_user(self):
		"""A website login for the member area (/my-gym), when the settings ask for one."""
		if not self.email or self.user or not cint(setting("create_portal_users")):
			return
		user = frappe.db.get_value("User", {"name": self.email}) or frappe.db.get_value(
			"User", {"email": self.email}
		)
		if user and frappe.db.exists("Gym Member", {"user": user, "name": ("!=", self.name)}):
			return  # the email already belongs to another member (e.g. a parent paying for a child)
		if not user:
			new_user = frappe.get_doc(
				{
					"doctype": "User",
					"email": self.email,
					"first_name": self.first_name,
					"last_name": self.last_name,
					"user_type": "Website User",
					"send_welcome_email": 0 if frappe.flags.in_gym_demo or frappe.flags.in_test else 1,
					"roles": [{"role": MEMBER_ROLE}],
				}
			)
			new_user.flags.ignore_permissions = True
			new_user.insert()
			user = new_user.name
		else:
			existing = frappe.get_doc("User", user)
			if MEMBER_ROLE not in [r.role for r in existing.roles]:
				existing.flags.ignore_permissions = True
				existing.add_roles(MEMBER_ROLE)
		self.db_set("user", user, update_modified=False)

	@frappe.whitelist()
	def reset_qr_code(self):
		"""A lost card: the old QR code stops working at once."""
		frappe.has_permission(self.doctype, "write", self, throw=True)
		self.db_set("qr_token", qr.new_token())
		self.add_comment("Info", _("Membership card QR code replaced."))
		return self.qr_token

	@frappe.whitelist()
	def get_qr_svg(self):
		frappe.has_permission(self.doctype, "read", self, throw=True)
		return qr.svg(qr.card_payload(self.qr_token), scale=6) if self.qr_token else ""
