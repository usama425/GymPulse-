"""Turn the ``(code, message, args)`` tuples of utils/calculations.py into translated text."""

from datetime import date, datetime

import frappe
from frappe import _


def _value(value):
	if isinstance(value, datetime):
		return "{0} {1}".format(frappe.format(value.date(), "Date"), value.strftime("%H:%M"))
	if isinstance(value, date):
		return frappe.format(value, "Date")
	if isinstance(value, float):
		return frappe.format(value, "Currency")
	return str(value if value is not None else "")


def render(message: str, args=()) -> str:
	return _(message).format(*[_value(a) for a in args or ()])


def render_problem(problem) -> str:
	_code, message, args = problem
	return render(message, args)


def throw_problems(problems, title=None):
	if problems:
		frappe.throw("<br>".join(render_problem(p) for p in problems), title=title)
