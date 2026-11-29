import secrets

import frappe
from frappe import _
from frappe.utils import cint, flt

SETTINGS = "GymPulse Settings"


def get_settings():
	return frappe.get_cached_doc(SETTINGS)


def setting(fieldname, default=None):
	value = get_settings().get(fieldname)
	return default if value in (None, "") else value


def settings_link() -> str:
	return '<a href="/desk/gympulse-settings">' + _("GymPulse Settings") + "</a>"


def erpnext_installed() -> bool:
	return "erpnext" in frappe.get_installed_apps()


def gym_name() -> str:
	return setting("gym_name") or "GymPulse"


def default_branch() -> str | None:
	name = setting("default_branch")
	if name and frappe.db.get_value("Gym Branch", name, "is_active"):
		return name
	return frappe.db.get_value("Gym Branch", {"is_active": 1}, "name", order_by="creation asc")


def require_branch(doc, fieldname: str = "branch") -> str:
	"""Fill an empty branch from the settings (or the first active branch)."""
	if not doc.get(fieldname):
		doc.set(fieldname, default_branch())
	if not doc.get(fieldname):
		frappe.throw(_("Create a Gym Branch first."), title=_("Setup Required"))
	return doc.get(fieldname)


def tax_settings() -> tuple[float, bool]:
	settings = get_settings()
	return flt(settings.tax_rate), bool(cint(settings.prices_include_tax))


def door_secret() -> str:
	"""Secret behind the rotating door QR code; created on first use."""
	settings = frappe.get_single(SETTINGS)
	value = settings.get_password("qr_secret", raise_exception=False)
	if not value:
		value = secrets.token_hex(32)
		settings.qr_secret = value
		settings.flags.ignore_permissions = True
		settings.flags.ignore_mandatory = True
		settings.save()
	return value
