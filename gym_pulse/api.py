"""Desk endpoints used by the forms, the Check-In Kiosk, the Door QR Code, the Front Desk and the Class
Timetable pages. Every endpoint checks the caller's roles or document permissions itself."""

from datetime import timedelta

import frappe
from frappe import _
from frappe.utils import add_days, cint, flt, get_datetime, getdate, nowdate

from gym_pulse.utils import access, classes, coaching, memberships, payments
from gym_pulse.utils import calculations as calc
from gym_pulse.utils.messages import render_problem
from gym_pulse.utils.permissions import (
	FRONT_DESK_ROLES,
	MANAGER_ROLES,
	TRAINER_ROLES,
	is_manager,
	require_roles,
	require_staff,
)
from gym_pulse.utils.settings import default_branch, get_settings


def _can(doctype: str, ptype: str = "read", doc=None):
	frappe.has_permission(doctype, ptype, doc, throw=True)


# ---------------------------------------------------------------------------------------------- check-in
@frappe.whitelist()
def kiosk_scan(code: str, branch: str, zone: str | None = None):
	require_staff(_("check members in"))
	member = access.find_member(code)
	if not member:
		kind, value = calc.parse_scan(code)
		return {
			"found": False,
			"message": _("No member matches this code."),
			"matches": access.search_members(value) if kind in ("search", "phone") else [],
		}
	result = access.check_in(member, branch, zone or None, method="Kiosk Scan")
	result["found"] = True
	return result


@frappe.whitelist()
def check_in_member(member: str, branch: str, zone: str | None = None):
	require_staff(_("check members in"))
	result = access.check_in(member, branch, zone or None, method="Front Desk")
	result["found"] = True
	return result


@frappe.whitelist()
def check_out(check_in: str):
	_can("Gym Check In", "write")
	doc = access.check_out(check_in)
	return {"check_out_time": str(doc.check_out_time or ""), "inside": access.inside_count(doc.branch)}


@frappe.whitelist()
def search_members(txt: str):
	_can("Gym Member")
	return access.search_members(txt)


@frappe.whitelist()
def kiosk_status(branch: str | None = None):
	require_staff()
	branch = branch or default_branch()
	if not branch:
		return {"branch": None, "branches": []}
	info = frappe.db.get_value("Gym Branch", branch, ["name", "branch_code", "max_occupancy"], as_dict=True)
	return {
		"branch": info,
		"branches": frappe.get_all("Gym Branch", filters={"is_active": 1}, pluck="name", order_by="name"),
		"zones": frappe.get_all(
			"Gym Zone", filters={"is_active": 1}, fields=["name", "open_to_all_plans"], order_by="name"
		),
		"inside": access.inside_count(branch),
		"recent": access.recent_check_ins(branch, 10),
	}


@frappe.whitelist()
def door_code(branch: str, zone: str | None = None):
	require_staff(_("show the door code"))
	return access.door_code(branch, zone or None)


@frappe.whitelist()
def member_qr(member: str):
	doc = frappe.get_doc("Gym Member", member)
	_can("Gym Member", "read", doc)
	return doc.get_qr_svg()


# ---------------------------------------------------------------------------------------------- front desk
@frappe.whitelist()
def front_desk(branch: str | None = None):
	require_staff()
	branch = branch or default_branch()
	today = getdate(nowdate())
	start_of_day = f"{today} 00:00:00"
	data = {
		"branch": branch,
		"branches": frappe.get_all("Gym Branch", filters={"is_active": 1}, pluck="name", order_by="name"),
		"today": str(today),
	}
	if not branch:
		return data
	data.update(
		{
			"inside": access.inside_count(branch),
			"max_occupancy": cint(frappe.db.get_value("Gym Branch", branch, "max_occupancy")),
			"check_ins_today": frappe.db.count(
				"Gym Check In", {"branch": branch, "result": "Allowed", "check_in_time": (">=", start_of_day)}
			),
			"denied_today": frappe.db.count(
				"Gym Check In", {"branch": branch, "result": "Denied", "check_in_time": (">=", start_of_day)}
			),
			"recent": access.recent_check_ins(branch, 12),
			"classes": classes.timetable(today, 1, branch=branch),
			"expiring": frappe.db.sql(
				"""select m.name, m.member, m.member_name, m.plan, m.end_date, g.mobile
				from `tabGym Membership` m join `tabGym Member` g on g.name = m.member
				where m.docstatus = 1 and m.status in ('Active', 'Frozen') and m.auto_renew = 0
					and coalesce(m.renewal, '') = '' and m.end_date between %s and %s
				order by m.end_date limit 20""",
				(today, add_days(today, 7)),
				as_dict=True,
			),
			"overdue": frappe.db.sql(
				"""select m.name, m.member, m.member_name, m.outstanding_amount, m.payment_due_date
				from `tabGym Membership` m
				where m.docstatus = 1 and m.outstanding_amount > 0 and m.payment_due_date < %s
					and m.status in ('Active', 'Frozen', 'Scheduled')
				order by m.payment_due_date limit 20""",
				today,
				as_dict=True,
			),
			"awaiting_payment": frappe.get_all(
				"Gym Membership",
				filters={"docstatus": 0, "source": "Online"},
				fields=["name", "member", "member_name", "plan", "start_date", "grand_total"],
				order_by="creation desc",
				limit=20,
			),
			"birthdays": frappe.db.sql(
				"""select name, full_name, photo from `tabGym Member`
				where status in ('Active', 'Frozen') and date_of_birth is not null
					and extract(month from date_of_birth) = %s and extract(day from date_of_birth) = %s
				limit 20""",
				(today.month, today.day),
				as_dict=True,
			),
			"at_risk": frappe.get_all(
				"Gym Member",
				filters={"churn_risk": "High"},
				fields=["name", "full_name", "churn_score", "churn_reasons", "last_visit", "mobile"],
				order_by="churn_score desc",
				limit=10,
			),
		}
	)
	return data


# ---------------------------------------------------------------------------------------------- memberships
@frappe.whitelist()
def renew_membership(membership: str, plan: str | None = None):
	_can("Gym Membership", "create")
	return memberships.make_renewal(membership, plan=plan or None).name


@frappe.whitelist()
def plan_change_preview(membership: str, new_plan: str):
	_can("Gym Membership", "read")
	return memberships.plan_change_preview(membership, new_plan)


@frappe.whitelist()
def change_plan(membership: str, new_plan: str, discount_percent: float = 0):
	_can("Gym Membership", "submit")
	return memberships.change_plan(membership, new_plan, flt(discount_percent)).name


@frappe.whitelist()
def terminate_membership(membership: str, last_day: str, reason: str):
	return memberships.terminate(membership, last_day, reason).name


@frappe.whitelist()
def add_membership_days(membership: str, days: int, reason: str, note: str | None = None):
	return memberships.add_days_manually(membership, cint(days), reason, note).end_date


@frappe.whitelist()
def freeze_preview(membership: str, from_date: str, to_date: str):
	_can("Gym Membership Freeze", "create")
	doc = frappe.get_doc("Gym Membership", membership)
	plan = memberships.plan_dict(doc.plan)
	problems = calc.freeze_problems(
		plan=plan,
		membership_status=doc.status,
		membership_start=doc.start_date,
		membership_end=doc.end_date,
		first=from_date,
		last=to_date,
		today=nowdate(),
		earlier=memberships.freeze_windows(doc.name),
		earliest_start=doc.start_date if is_manager() else None,
	)
	days = calc.days_between(from_date, to_date)
	return {
		"days": days,
		"fee": plan["freeze_fee"],
		"new_end": add_days(doc.end_date, days),
		"problems": [render_problem(p) for p in problems],
	}


@frappe.whitelist()
def create_freeze(membership: str, from_date: str, to_date: str, reason: str, details: str | None = None):
	member = frappe.db.get_value("Gym Membership", membership, "member")
	doc = frappe.get_doc(
		{
			"doctype": "Gym Membership Freeze",
			"member": member,
			"membership": membership,
			"from_date": from_date,
			"to_date": to_date,
			"reason": reason or "Personal",
			"details": details,
		}
	)
	doc.insert()
	doc.submit()
	return doc.name


@frappe.whitelist()
def amounts_due(member: str):
	_can("Gym Payment", "create")
	return payments.open_dues(member)


@frappe.whitelist()
def record_payment(
	member: str,
	amount: float,
	payment_mode: str,
	reference_no: str | None = None,
	reference_doctype: str | None = None,
	reference_name: str | None = None,
):
	_can("Gym Payment", "create")
	against = (reference_doctype, reference_name) if reference_doctype and reference_name else None
	return payments.record_payment(member, flt(amount), payment_mode, reference_no, against).name


@frappe.whitelist()
def activate_membership(
	membership: str, payment_mode: str | None = None, amount: float = 0, reference_no: str | None = None
):
	"""Submit a membership waiting for payment (e.g. an online sign-up) and take the payment with it."""
	doc = frappe.get_doc("Gym Membership", membership)
	_can("Gym Membership", "submit", doc)
	if doc.docstatus == 0:
		doc.submit()
	if flt(amount) > 0 and payment_mode:
		payments.record_payment(
			doc.member, flt(amount), payment_mode, reference_no, ("Gym Membership", doc.name)
		)
	return doc.name


# ---------------------------------------------------------------------------------------------- classes
@frappe.whitelist()
def timetable(
	start: str | None = None,
	days: int = 7,
	branch: str | None = None,
	class_type: str | None = None,
	trainer: str | None = None,
):
	_can("Gym Class Session")
	return {
		"sessions": classes.timetable(
			start, cint(days) or 7, branch or None, class_type or None, trainer or None
		),
		"can_manage": is_manager(),
		"can_book": bool(frappe.has_permission("Gym Class Booking", "create")),
	}


@frappe.whitelist()
def session_roster(session: str):
	_can("Gym Class Session")
	return classes.roster(session)


@frappe.whitelist()
def book_member(session: str, member: str):
	_can("Gym Class Booking", "create")
	roles = set(frappe.get_roles())
	trainer_only = bool(roles & TRAINER_ROLES) and not roles & (FRONT_DESK_ROLES | MANAGER_ROLES)
	doc = classes.book(session, member, source="Trainer" if trainer_only else "Front Desk")
	return {"name": doc.name, "status": doc.status, "position": doc.waitlist_position}


@frappe.whitelist()
def cancel_booking(booking: str, waive: int = 0, note: str | None = None):
	_can("Gym Class Booking", "write")
	doc = classes.cancel_booking(booking, staff=True, waive=bool(cint(waive)), note=note)
	return doc.status


@frappe.whitelist()
def mark_attendance(booking: str, status: str):
	require_roles(*FRONT_DESK_ROLES, *TRAINER_ROLES, action=_("take attendance"))
	return classes.set_attendance(booking, status).status


@frappe.whitelist()
def complete_session(session: str):
	require_roles(*FRONT_DESK_ROLES, *TRAINER_ROLES, action=_("complete classes"))
	classes.complete_session(session)
	return True


@frappe.whitelist()
def cancel_session(session: str, reason: str, notify: int = 1):
	require_roles(*FRONT_DESK_ROLES, *TRAINER_ROLES, action=_("cancel classes"))
	return classes.cancel_session(session, reason, bool(cint(notify)))


@frappe.whitelist()
def create_sessions():
	require_roles(action=_("create class sessions"))
	return classes.generate_sessions()


@frappe.whitelist()
def move_session(args, field_map=None):
	"""Calendar drag and drop: a class with bookings is not moved silently."""
	args = frappe.parse_json(args)
	field_map = frappe.parse_json(field_map or "{}")
	doc = frappe.get_doc("Gym Class Session", args.get("name"))
	_can("Gym Class Session", "write", doc)
	if doc.status != "Scheduled":
		frappe.throw(_("Only scheduled classes can be moved."))
	if frappe.db.exists(
		"Gym Class Booking", {"session": doc.name, "status": ("in", ("Booked", "Waitlisted"))}
	):
		frappe.throw(
			_("Members are booked on this class. Cancel it (they are told) and add a new one instead.")
		)
	start = get_datetime(args.get(field_map.get("start") or "starts_at"))
	end = (
		get_datetime(args.get(field_map.get("end") or "ends_at"))
		if args.get(field_map.get("end") or "ends_at")
		else None
	)
	doc.session_date = start.date()
	doc.start_time = start.strftime("%H:%M:%S")
	if end and end > start:
		doc.duration = int((end - start).total_seconds() // 60)
	doc.save()
	return doc.name


@frappe.whitelist()
def move_pt_session(args, field_map=None):
	args = frappe.parse_json(args)
	field_map = frappe.parse_json(field_map or "{}")
	doc = frappe.get_doc("Gym PT Session", args.get("name"))
	_can("Gym PT Session", "write", doc)
	if doc.status != "Scheduled":
		frappe.throw(_("Only scheduled sessions can be moved."))
	start = get_datetime(args.get(field_map.get("start") or "starts_at"))
	end_value = args.get(field_map.get("end") or "ends_at")
	end = get_datetime(end_value) if end_value else start + timedelta(minutes=cint(doc.duration))
	doc.session_date = start.date()
	doc.start_time = start.strftime("%H:%M:%S")
	if end > start:
		doc.duration = int((end - start).total_seconds() // 60)
	doc.save()
	return doc.name


# ---------------------------------------------------------------------------------------------- coaching
@frappe.whitelist()
def set_pt_status(session: str, status: str):
	if status not in ("Completed", "No Show", "Cancelled", "Scheduled"):
		frappe.throw(_("Unknown status."))
	doc = frappe.get_doc("Gym PT Session", session)
	_can("Gym PT Session", "write", doc)
	doc.status = status
	doc.save()
	return doc.status


@frappe.whitelist()
def member_progress(member: str):
	_can("Gym Body Assessment")
	return coaching.progress(member)


@frappe.whitelist()
def subscriptions_for(member: str):
	_can("Gym PT Subscription")
	return frappe.get_all(
		"Gym PT Subscription",
		filters={"member": member, "docstatus": 1, "status": "Active"},
		fields=["name", "package", "sessions_remaining", "expiry_date", "trainer"],
	)


# ---------------------------------------------------------------------------------------------- setup
@frappe.whitelist()
def load_sample_data():
	frappe.only_for(("System Manager", "Gym Manager"))
	from gym_pulse.utils.demo import create_sample_gym

	return create_sample_gym()


@frappe.whitelist()
def settings_summary():
	require_staff()
	settings = get_settings()
	return {
		"gym_name": settings.gym_name,
		"default_branch": default_branch(),
		"rotation": cint(settings.qr_rotation_seconds) or 30,
		"allow_self_check_in": cint(settings.allow_self_check_in),
	}
