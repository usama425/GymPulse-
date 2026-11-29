from urllib.parse import quote

import frappe
from frappe import _
from frappe.utils import add_days, cint, nowdate

from gym_pulse.member_api import public_plans
from gym_pulse.utils.permissions import current_member
from gym_pulse.utils.settings import get_settings

no_cache = 1

PARQ = (
	"parq_heart_condition",
	"parq_chest_pain_activity",
	"parq_chest_pain_rest",
	"parq_dizziness",
	"parq_joint_problem",
	"parq_bp_medication",
	"parq_other_reason",
)


def get_context(context):
	if current_member():
		frappe.local.flags.redirect_location = "/my-gym"
		raise frappe.Redirect
	settings = get_settings()
	meta = frappe.get_meta("Gym Member")
	context.title = _("Join")
	context.gym_name = settings.gym_name or "GymPulse"
	context.closed = not cint(settings.allow_online_signup)
	context.plans = public_plans()
	context.selected = frappe.form_dict.get("plan") or (context.plans[0].name if context.plans else None)
	context.waiver = settings.waiver_text
	context.today = nowdate()
	context.last_start = add_days(nowdate(), cint(settings.online_start_days) or 30)
	context.parq = [(field, _(meta.get_label(field))) for field in PARQ]
	context.parq_fields = list(PARQ)
	context.goals = [g for g in (meta.get_options("fitness_goal") or "").split("\n") if g]
	context.login_url = "/login?redirect-to=" + quote("/my-gym")
	return context
