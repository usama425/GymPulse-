import frappe
from frappe import _

from gym_pulse.member_api import public_plans
from gym_pulse.utils.permissions import current_member
from gym_pulse.utils.settings import get_settings

no_cache = 1


def get_context(context):
	settings = get_settings()
	context.title = _("Membership Plans")
	context.gym_name = settings.gym_name or "GymPulse"
	context.plans = public_plans()
	context.allow_signup = bool(settings.allow_online_signup)
	context.is_member = bool(current_member())
	return context
