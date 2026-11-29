import re
from urllib.parse import quote, urlencode

import frappe
from frappe import _

from gym_pulse.utils.permissions import current_member

no_cache = 1


def get_context(context):
	args = {
		key: re.sub(r"[^A-Za-z0-9 _-]", "", str(frappe.form_dict.get(key) or ""))[:140]
		for key in ("b", "t", "z")
	}
	if frappe.session.user == "Guest":
		target = "/gym-check-in?" + urlencode({k: v for k, v in args.items() if v})
		frappe.local.flags.redirect_location = "/login?redirect-to=" + quote(target)
		raise frappe.Redirect
	context.title = _("Check In")
	context.no_cache = 1
	context.member = current_member()
	context.args = args
	context.valid = bool(args["b"] and args["t"])
	return context
