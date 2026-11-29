from urllib.parse import quote

import frappe
from frappe import _
from frappe.utils import flt

from gym_pulse.member_api import member_summary
from gym_pulse.utils.permissions import current_member

no_cache = 1


def sparkline(values: list, width: int = 260, height: int = 60) -> str:
	"""A tiny server-side SVG line for the progress section (no chart library on the website)."""
	points = [flt(v) for v in values if v]
	if len(points) < 2:
		return ""
	low, high = min(points), max(points)
	spread = (high - low) or 1
	step = (width - 10) / (len(points) - 1)
	coords = [(5 + i * step, height - 8 - (p - low) / spread * (height - 16)) for i, p in enumerate(points)]
	path = " ".join(f"{x:.1f},{y:.1f}" for x, y in coords)
	dots = "".join(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3"/>' for x, y in coords)
	return (
		f'<svg class="gp-spark" viewBox="0 0 {width} {height}" width="100%" height="{height}" role="img">'
		f'<polyline points="{path}" fill="none" stroke-width="2.5"/>{dots}</svg>'
	)


def get_context(context):
	if frappe.session.user == "Guest":
		frappe.local.flags.redirect_location = "/login?redirect-to=" + quote("/my-gym")
		raise frappe.Redirect
	context.title = _("My Gym")
	context.no_cache = 1
	member = current_member()
	if not member:
		context.no_member = True
		return context
	context.update(member_summary(member))
	weights = [a.weight_kg for a in context.assessments]
	context.weight_chart = sparkline(weights)
	if len(context.assessments) >= 2:
		first, last = context.assessments[0], context.assessments[-1]
		context.weight_change = (
			round(flt(last.weight_kg) - flt(first.weight_kg), 1)
			if first.weight_kg and last.weight_kg
			else None
		)
		context.fat_change = (
			round(flt(last.body_fat_percent) - flt(first.body_fat_percent), 1)
			if first.body_fat_percent and last.body_fat_percent
			else None
		)
	return context
