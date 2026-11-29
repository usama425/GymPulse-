"""Role helpers and row-level rules.

Gym Managers do everything; the front desk sells memberships, takes payments, checks members in and books
classes; trainers run classes, personal training, body assessments and workout plans. A trainer who has no
wider role only sees their own personal training sessions and workout plans. Members never use the desk:
they use the website pages, which work through ``member_api`` and only ever show the member's own data.
"""

import frappe
from frappe import _

MANAGER_ROLES = {"System Manager", "Gym Manager"}
FRONT_DESK_ROLES = {"Gym Front Desk"}
TRAINER_ROLES = {"Gym Trainer"}
STAFF_ROLES = MANAGER_ROLES | FRONT_DESK_ROLES | TRAINER_ROLES
MEMBER_ROLE = "Gym Member"


def roles(user=None) -> set:
	return set(frappe.get_roles(user or frappe.session.user))


def is_manager(user=None) -> bool:
	user = user or frappe.session.user
	return user == "Administrator" or bool(roles(user) & MANAGER_ROLES)


def has_any(*wanted, user=None) -> bool:
	user = user or frappe.session.user
	return user == "Administrator" or bool(roles(user) & (set(wanted) | MANAGER_ROLES))


def require_roles(*wanted, action: str = ""):
	if not has_any(*wanted):
		frappe.throw(
			_("You are not allowed to {0}.").format(action or _("do this")),
			frappe.PermissionError,
		)


def require_staff(action: str = ""):
	require_roles(*FRONT_DESK_ROLES, *TRAINER_ROLES, action=action)


def has_app_permission() -> bool:
	return frappe.session.user == "Administrator" or bool(roles() & STAFF_ROLES)


def is_trainer_only(user=None) -> bool:
	"""A trainer with no front desk or manager role."""
	user = user or frappe.session.user
	if user == "Administrator":
		return False
	user_roles = roles(user)
	return "Gym Trainer" in user_roles and not (user_roles & (MANAGER_ROLES | FRONT_DESK_ROLES))


def trainer_for_user(user=None) -> str | None:
	user = user or frappe.session.user
	if user in ("Guest", None):
		return None
	return frappe.db.get_value("Gym Trainer", {"user": user}, "name")


def current_member(user=None) -> str | None:
	"""The Gym Member linked to the logged-in website user."""
	user = user or frappe.session.user
	if user in ("Guest", None):
		return None
	return frappe.db.get_value("Gym Member", {"user": user}, "name")


def require_member() -> str:
	member = current_member()
	if not member:
		frappe.throw(_("Please log in with your member account."), frappe.PermissionError)
	return member


def _own_trainer_condition(doctype: str, user):
	if not is_trainer_only(user):
		return ""
	trainer = trainer_for_user(user)
	if not trainer:
		return "1=0"
	return "`tab{0}`.`trainer` = {1}".format(doctype, frappe.db.escape(trainer))


def pt_session_query(user=None, doctype=None):
	return _own_trainer_condition("Gym PT Session", user or frappe.session.user)


def workout_plan_query(user=None, doctype=None):
	return _own_trainer_condition("Gym Workout Plan", user or frappe.session.user)


def own_trainer_permission(doc, ptype=None, user=None):
	"""Controllers can only take permission away: return True unless a trainer-only user opens another
	trainer's session or plan. New documents are theirs to fill in."""
	user = user or frappe.session.user
	if not is_trainer_only(user) or doc.is_new() or not doc.get("trainer"):
		return True
	return doc.get("trainer") == trainer_for_user(user)
