"""Website endpoints for members (/my-gym, /gym-classes, /gym-check-in) and visitors (/gym-plans, /join).

Visitors can only read the public plans, check a promo code and join (rate limited per IP address). A
logged-in member can only ever touch their own membership, bookings and card: every endpoint finds the
member from the session user, never from a parameter.
"""

import re

import frappe
from frappe import _
from frappe.rate_limiter import rate_limit
from frappe.utils import add_days, cint, flt, getdate, now_datetime, nowdate, validate_email_address

from gym_pulse.utils import access, classes, emails, memberships, qr
from gym_pulse.utils import calculations as calc
from gym_pulse.utils.notify import notify, users_with_role
from gym_pulse.utils.permissions import require_member
from gym_pulse.utils.settings import default_branch, get_settings, setting, tax_settings


def _clean(value, length: int) -> str:
	return re.sub(r"\s+", " ", str(value or "")).strip()[:length]


def public_plans() -> list[dict]:
	rate, inclusive = tax_settings()
	plans = frappe.get_all(
		"Gym Membership Plan",
		filters={"is_active": 1, "available_online": 1},
		fields=[
			"name",
			"plan_type",
			"price",
			"joining_fee",
			"duration_value",
			"duration_unit",
			"visits_included",
			"validity_days",
			"is_trial",
			"description",
			"features",
			"color",
			"class_access",
			"classes_per_month",
			"allow_freeze",
			"access_from",
			"access_to",
		],
		order_by="sort_order asc, price asc",
	)
	for plan in plans:
		plan.features = [line.strip() for line in (plan.features or "").splitlines() if line.strip()]
		plan.length = (
			_("{0} visits within {1} days").format(plan.visits_included, plan.validity_days)
			if plan.plan_type == "Visit Pack"
			else "{0} {1}".format(
				plan.duration_value,
				_(plan.duration_unit if cint(plan.duration_value) != 1 else plan.duration_unit[:-1]).lower(),
			)
		)
		plan.access_hours = (
			"{0} - {1}".format(calc.short_time(plan.access_from), calc.short_time(plan.access_to))
			if plan.access_from
			else None
		)
		plan.price_note = (
			_("incl. tax") if rate and inclusive else (_("+ {0}% tax").format(rate) if rate else "")
		)
	return plans


@frappe.whitelist(allow_guest=True)
@rate_limit(limit=60, seconds=60 * 60)
def check_promo(code: str, plan: str):
	code = re.sub(r"[^A-Za-z0-9]", "", code or "").upper()
	promo = frappe.db.get_value(
		"Gym Promo Code",
		code,
		[
			"name",
			"is_active",
			"discount_type",
			"discount_value",
			"valid_from",
			"valid_until",
			"waive_joining_fee",
			"new_members_only",
		],
		as_dict=True,
	)
	today = getdate(nowdate())
	if (
		not promo
		or not promo.is_active
		or (promo.valid_from and today < getdate(promo.valid_from))
		or (promo.valid_until and today > getdate(promo.valid_until))
	):
		return {"valid": False, "message": _("This code is not valid.")}
	plans = frappe.get_all(
		"Gym Promo Code Plan", filters={"parent": promo.name, "parenttype": "Gym Promo Code"}, pluck="plan"
	)
	if plans and plan not in plans:
		return {"valid": False, "message": _("This code is not valid for the {0} plan.").format(plan)}
	price = flt(
		frappe.db.get_value(
			"Gym Membership Plan", {"name": plan, "is_active": 1, "available_online": 1}, "price"
		)
	)
	discount = calc.promo_discount(price, promo.discount_type, promo.discount_value)
	return {
		"valid": True,
		"code": promo.name,
		"discount": discount,
		"waive_joining_fee": cint(promo.waive_joining_fee),
		"message": _("{0} off the plan price.").format(frappe.format(discount, "Currency"))
		+ (" " + _("No joining fee.") if promo.waive_joining_fee else ""),
	}


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=5, seconds=60 * 60)
def join(
	plan: str,
	first_name: str,
	last_name: str,
	email: str,
	mobile: str,
	date_of_birth: str | None = None,
	gender: str | None = None,
	start_date: str | None = None,
	emergency_contact_name: str | None = None,
	emergency_contact_phone: str | None = None,
	promo_code: str | None = None,
	waiver_name: str | None = None,
	parq: str | None = None,
	marketing_opt_in: int = 1,
	fitness_goal: str | None = None,
):
	settings = get_settings()
	if not cint(settings.allow_online_signup):
		frappe.throw(_("Online sign-up is closed. Please visit us at the front desk."))
	first_name, last_name = _clean(first_name, 60), _clean(last_name, 60)
	email = _clean(email, 120).lower()
	mobile = _clean(mobile, 30)
	if not first_name or not last_name:
		frappe.throw(_("Please give your first and last name."))
	validate_email_address(email, throw=True)
	if len(re.sub(r"\D", "", mobile)) < 7:
		frappe.throw(_("Please give a valid mobile number."))
	if not frappe.db.get_value("Gym Membership Plan", {"name": plan, "is_active": 1, "available_online": 1}):
		frappe.throw(_("Please choose one of the plans on the page."))
	waiver_name = _clean(waiver_name, 120)
	if not waiver_name or waiver_name.lower() != f"{first_name} {last_name}".lower():
		frappe.throw(_("Type your full name exactly as above to accept the waiver."))
	dob = getdate(date_of_birth) if date_of_birth else None
	if not dob:
		frappe.throw(_("Please give your date of birth."))
	minimum = cint(settings.min_member_age)
	if minimum and calc.age_on(dob, nowdate()) is not None and calc.age_on(dob, nowdate()) < minimum:
		frappe.throw(
			_(
				"Members joining online must be at least {0}. Please visit us with a parent or guardian."
			).format(minimum)
		)
	start = getdate(start_date or nowdate())
	today = getdate(nowdate())
	if not today <= start <= getdate(add_days(today, cint(settings.online_start_days) or 30)):
		frappe.throw(
			_("Choose a start date within the next {0} days.").format(cint(settings.online_start_days) or 30)
		)
	digits = re.sub(r"\D", "", mobile)[-9:]
	if frappe.db.exists("Gym Member", {"email": email}) or frappe.db.sql(
		"""select name from `tabGym Member`
		where replace(replace(replace(coalesce(mobile, ''), ' ', ''), '-', ''), '+', '') like %s limit 1""",
		(f"%{digits}",),
	):
		frappe.throw(
			_("You are already one of our members. Log in to renew, or ask the front desk."),
			title=_("Welcome Back"),
		)
	answers = [cint(a) for a in (frappe.parse_json(parq) or [])][:7] if parq else []
	answers += [0] * (7 - len(answers))
	member = frappe.get_doc(
		{
			"doctype": "Gym Member",
			"first_name": first_name,
			"last_name": last_name,
			"email": email,
			"mobile": mobile,
			"date_of_birth": dob,
			"gender": gender if gender in ("Female", "Male", "Other") else None,
			"home_branch": default_branch(),
			"lead_source": "Website",
			"emergency_contact_name": _clean(emergency_contact_name, 100),
			"emergency_contact_phone": _clean(emergency_contact_phone, 30),
			"waiver_signed_name": waiver_name,
			"marketing_opt_in": cint(marketing_opt_in),
			"fitness_goal": fitness_goal
			if fitness_goal in frappe.get_meta("Gym Member").get_options("fitness_goal").split("\n")
			else None,
			**dict(
				zip(
					(
						"parq_heart_condition",
						"parq_chest_pain_activity",
						"parq_chest_pain_rest",
						"parq_dizziness",
						"parq_joint_problem",
						"parq_bp_medication",
						"parq_other_reason",
					),
					answers,
					strict=True,
				)
			),
		}
	)
	member.insert(ignore_permissions=True)
	membership = frappe.get_doc(
		{
			"doctype": "Gym Membership",
			"member": member.name,
			"plan": plan,
			"start_date": start,
			"source": "Online",
			"branch": default_branch(),
			"promo_code": re.sub(r"[^A-Za-z0-9]", "", promo_code or "").upper() or None,
		}
	)
	membership.flags.system_pricing = True
	membership.insert(ignore_permissions=True)
	if flt(membership.grand_total) <= 0:
		membership.submit()
		message = _(
			"You're in! Your membership starts on {0}. Show the QR code in your member area at the front desk."
		).format(frappe.format(start, "Date"))
	else:
		emails.send_reservation(membership)
		notify(
			users_with_role("Gym Front Desk", "Gym Manager"),
			_("Online sign-up: {0} ({1}) is waiting for payment").format(member.full_name, plan),
			doctype="Gym Membership",
			name=membership.name,
		)
		message = _(
			"Your {0} membership is reserved. Pay {1} at the front desk on your first visit to start it."
		).format(plan, frappe.format(membership.grand_total, "Currency"))
	return {
		"member": member.name,
		"membership": membership.name,
		"amount_due": flt(membership.grand_total),
		"active": membership.docstatus == 1,
		"has_login": bool(frappe.db.get_value("Gym Member", member.name, "user")),
		"message": message,
	}


# ---------------------------------------------------------------------------------------------- member area
def member_summary(member: str) -> dict:
	"""Everything /my-gym shows (only the member's own data)."""
	doc = frappe.get_doc("Gym Member", member)
	today = getdate(nowdate())
	current = memberships.running_membership(member)
	membership = frappe.get_doc("Gym Membership", current.name) if current else None
	pending = frappe.get_all(
		"Gym Membership",
		filters={"member": member, "docstatus": 0},
		fields=["name", "plan", "start_date", "grand_total"],
		limit=1,
	)
	visits = frappe.get_all(
		"Gym Check In",
		filters={"member": member, "result": "Allowed"},
		fields=["check_in_time", "branch", "duration_minutes"],
		order_by="check_in_time desc",
		limit=200,
	)
	bookings = frappe.db.sql(
		"""select b.name, b.status, b.waitlist_position, s.title, s.class_type, s.session_date, s.start_time,
			s.trainer_name, s.studio, s.starts_at
		from `tabGym Class Booking` b join `tabGym Class Session` s on s.name = b.session
		where b.member = %s and b.status in ('Booked', 'Waitlisted') and s.starts_at > %s
		order by s.starts_at limit 20""",
		(member, now_datetime()),
		as_dict=True,
	)
	for booking in bookings:
		booking.start_label = calc.short_time(booking.start_time)
	freezes = frappe.get_all(
		"Gym Membership Freeze",
		filters={"member": member, "docstatus": 1, "status": ("in", ("Scheduled", "Active"))},
		fields=["name", "from_date", "to_date", "status", "days"],
	)
	plan = memberships.plan_dict(membership.plan) if membership else None
	month_start = today.replace(day=1)
	classes_used = (
		frappe.db.count(
			"Gym Class Booking",
			{
				"member": member,
				"status": ("in", calc.USES_A_CLASS),
				"session_date": ("between", (month_start, calc.month_bounds(today)[1])),
			},
		)
		if plan and plan["classes_per_month"]
		else None
	)
	settings = get_settings()
	can_renew = bool(
		membership
		and cint(settings.allow_online_renewal)
		and membership.status in ("Active", "Frozen")
		and not membership.renewal
		and not frappe.db.exists("Gym Membership", {"renewed_from": membership.name, "docstatus": ("<", 2)})
	)
	plan_names = [p.name for p in public_plans() if not p.is_trial]
	return {
		"member": doc,
		"membership": membership,
		"plan": plan,
		"pending": pending[0] if pending else None,
		"qr_svg": qr.svg(qr.card_payload(doc.qr_token)) if doc.qr_token else "",
		"visits_this_month": len([v for v in visits if getdate(v.check_in_time) >= month_start]),
		"streak": calc.weekly_streak([getdate(v.check_in_time) for v in visits], today),
		"recent_visits": visits[:8],
		"bookings": bookings,
		"freezes": freezes,
		"classes_used": classes_used,
		"can_freeze": bool(
			membership
			and plan
			and plan["allow_freeze"]
			and cint(settings.allow_online_freeze)
			and membership.status in ("Active", "Scheduled")
		),
		"freeze_notice": cint(settings.freeze_notice_days),
		"can_renew": can_renew,
		"renewal_plans": plan_names,
		"assessments": [a for a in _assessments(member)],
		"workout": _active_workout(member),
		"ban": classes.booking_ban(member),
	}


def _assessments(member: str) -> list:
	from gym_pulse.utils.coaching import progress

	return progress(member, shared_only=True)


def _active_workout(member: str):
	name = frappe.db.get_value("Gym Workout Plan", {"member": member, "status": "Active"}, "name")
	if not name:
		return None
	plan = frappe.get_doc("Gym Workout Plan", name)
	from gym_pulse.utils.jinja import workout_days

	return {
		"title": plan.plan_title,
		"notes": plan.notes,
		"weeks": plan.weeks,
		"days": workout_days(plan),
		"trainer": plan.trainer,
	}


@frappe.whitelist(methods=["POST"])
def book_class(session: str):
	member = require_member()
	doc = classes.book(session, member, source="Website")
	return {"status": doc.status, "position": doc.waitlist_position}


@frappe.whitelist(methods=["POST"])
def cancel_class(booking: str):
	member = require_member()
	return classes.cancel_booking(booking, member=member).status


@frappe.whitelist(methods=["POST"])
def request_freeze(from_date: str, to_date: str, reason: str = "Personal", details: str | None = None):
	member = require_member()
	if not cint(setting("allow_online_freeze")):
		frappe.throw(_("Please ask the front desk to freeze your membership."))
	current = memberships.running_membership(member)
	if not current:
		frappe.throw(_("You have no running membership to freeze."))
	if reason not in ("Medical", "Travel", "Work", "Personal", "Other"):
		reason = "Other"
	doc = frappe.get_doc(
		{
			"doctype": "Gym Membership Freeze",
			"member": member,
			"membership": current.name,
			"from_date": from_date,
			"to_date": to_date,
			"reason": reason,
			"details": _clean(details, 500),
			"requested_online": 1,
		}
	)
	doc.insert(ignore_permissions=True)
	doc.submit()
	return {"name": doc.name, "days": doc.days, "fee": flt(doc.fee)}


@frappe.whitelist(methods=["POST"])
def renew_online(plan: str | None = None):
	member = require_member()
	if not cint(setting("allow_online_renewal")):
		frappe.throw(_("Please renew at the front desk."))
	current = memberships.running_membership(member)
	if not current:
		frappe.throw(_("You have no running membership to renew. Please visit the front desk."))
	if plan and not frappe.db.get_value(
		"Gym Membership Plan", {"name": plan, "is_active": 1, "available_online": 1, "is_trial": 0}
	):
		frappe.throw(_("Please choose one of the plans listed."))
	renewal = memberships.make_renewal(current.name, plan=plan or None, source="Renewal")
	renewal.add_comment("Info", _("Renewed online by the member."))
	renewal.submit()
	return {
		"name": renewal.name,
		"start": str(renewal.start_date),
		"end": str(renewal.end_date),
		"amount": flt(renewal.grand_total),
	}


@frappe.whitelist(methods=["POST"])
def self_check_in(b: str, t: str, z: str | None = None):
	member = require_member()
	result = access.self_check_in(member, _clean(b, 10).upper(), _clean(z, 140) or None, _clean(t, 40))
	return {
		"allowed": result["allowed"],
		"message": result["message"],
		"alerts": result["alerts"],
		"time": result["time"],
	}
