"""Check-in engine.

Every way in goes through the same rules (utils/calculations.check_in_decision): the kiosk that scans
membership cards, the rotating door QR code that members scan with their phone, and a check-in typed in at
the front desk. Refused attempts are logged too, so the access log shows who tried to get in and why they
could not. A second scan within the cool-down only says welcome again.
"""

import time

import frappe
from frappe import _
from frappe.utils import add_to_date, cint, flt, get_datetime, getdate, now_datetime

from gym_pulse.utils import calculations as calc
from gym_pulse.utils import qr
from gym_pulse.utils.memberships import compute_status, freeze_windows, plan_dict, use_visit
from gym_pulse.utils.messages import render
from gym_pulse.utils.notify import check_in_event
from gym_pulse.utils.settings import door_secret, get_settings, setting

CHECK_IN = "Gym Check In"
MEMBER_FIELDS = [
	"name",
	"full_name",
	"photo",
	"status",
	"blocked",
	"block_reason",
	"waiver_signed",
	"health_flag",
	"date_of_birth",
	"outstanding_amount",
	"valid_until",
	"current_plan",
]


# ---------------------------------------------------------------------------------------------- lookups
def find_member(code: str) -> str | None:
	kind, value = calc.parse_scan(code)
	if kind == "token":
		return frappe.db.get_value("Gym Member", {"qr_token": value}, "name")
	if kind == "member":
		return value if frappe.db.exists("Gym Member", value) else None
	if kind == "phone":
		rows = frappe.db.sql(
			"""select name from `tabGym Member`
			where replace(replace(replace(replace(coalesce(mobile, ''), ' ', ''), '-', ''), '+', ''), '(', '') like %s
			limit 2""",
			(f"%{value[-9:]}",),
		)
		return rows[0][0] if len(rows) == 1 else None
	return None


def search_members(txt: str, limit: int = 8) -> list[dict]:
	txt = (txt or "").strip()
	if len(txt) < 2:
		return []
	like = f"%{txt}%"
	return frappe.get_all(
		"Gym Member",
		or_filters=[
			["full_name", "like", like],
			["mobile", "like", like],
			["name", "like", like],
			["email", "like", like],
		],
		fields=["name", "full_name", "mobile", "photo", "status", "current_plan"],
		order_by="full_name asc",
		limit=limit,
	)


def membership_for_check_in(member: str, today) -> dict | None:
	"""The membership that decides a check-in: the running one, else the next to start, else an online
	sign-up waiting for payment, else the last one."""
	today = getdate(today)
	rows = frappe.get_all(
		"Gym Membership",
		filters={"member": member, "docstatus": ("<", 2)},
		fields=[
			"name",
			"docstatus",
			"plan",
			"plan_type",
			"status",
			"start_date",
			"end_date",
			"visits_remaining",
			"outstanding_amount",
			"payment_due_date",
			"renewal",
		],
		order_by="start_date desc",
	)
	submitted = [r for r in rows if r.docstatus == 1]
	for row in submitted:
		if row.status in calc.OPEN_MEMBERSHIP_STATUSES:
			# the stored status may still be yesterday's when the daily job has not run yet
			row.status = compute_status(frappe.get_doc("Gym Membership", row.name), today)
	pick = (
		next((r for r in submitted if r.status in ("Active", "Frozen")), None)
		or next((r for r in reversed(submitted) if r.status == "Scheduled"), None)
		or next((r for r in rows if r.docstatus == 0), None)
		or (submitted[0] if submitted else None)
	)
	if not pick:
		return None
	data = dict(pick)
	data["outstanding"] = flt(pick.outstanding_amount)
	data["renewed"] = bool(pick.renewal)
	if pick.status == "Frozen":
		data["frozen_until"] = calc.frozen_until(today, freeze_windows(pick.name))
	return data


def branch_context(branch: str, now) -> dict:
	doc = frappe.get_cached_doc("Gym Branch", branch)
	today = getdate(now)
	closure = frappe.db.sql(
		"""select reason from `tabGym Closure`
		where docstatus = 1 and from_date <= %(day)s and to_date >= %(day)s
			and (coalesce(branch, '') = '' or branch = %(branch)s)
		limit 1""",
		{"day": today, "branch": branch},
	)
	return {
		"hours": [(row.weekday, row.opens, row.closes) for row in doc.opening_hours],
		"open_24_hours": cint(doc.open_24_hours),
		"max_occupancy": cint(doc.max_occupancy),
		"closure": closure[0][0] if closure else None,
		"branch_code": doc.branch_code,
		"is_active": cint(doc.is_active),
	}


def inside_count(branch: str, now=None) -> int:
	now = now or now_datetime()
	hours = cint(setting("auto_checkout_hours", 4)) or 4
	return frappe.db.count(
		CHECK_IN,
		{
			"branch": branch,
			"result": "Allowed",
			"check_out_time": ("is", "not set"),
			"check_in_time": (">=", add_to_date(now, hours=-hours)),
		},
	)


# ---------------------------------------------------------------------------------------------- decision
def decide(member: str, branch: str, zone: str | None = None, now=None) -> dict:
	now = get_datetime(now or now_datetime())
	settings = get_settings()
	values = frappe.db.get_value("Gym Member", member, MEMBER_FIELDS, as_dict=True)
	if not values:
		frappe.throw(_("Member {0} not found.").format(member))
	membership = membership_for_check_in(member, now.date())
	place = branch_context(branch, now)
	ctx = {
		"now": now,
		"blocked": cint(values.blocked),
		"block_reason": values.block_reason,
		"closure": place["closure"],
		"enforce_hours": cint(settings.enforce_opening_hours),
		"hours": place["hours"],
		"open_24_hours": place["open_24_hours"],
		"branch": branch,
		"zone": zone,
		"zone_open_to_all": cint(frappe.db.get_value("Gym Zone", zone, "open_to_all_plans")) if zone else 1,
		"membership": membership,
		"plan": plan_dict(membership["plan"]) if membership else {},
		"require_waiver": cint(settings.require_waiver),
		"waiver_signed": cint(values.waiver_signed),
		"block_overdue": cint(settings.block_check_in_when_overdue),
		"visits_today": frappe.db.count(
			CHECK_IN,
			{"member": member, "result": "Allowed", "check_in_time": (">=", f"{now.date()} 00:00:00")},
		),
		"enforce_occupancy": cint(settings.enforce_occupancy),
		"inside": inside_count(branch, now),
		"max_occupancy": place["max_occupancy"],
	}
	decision = calc.check_in_decision(ctx)
	return {"decision": decision, "membership": membership, "member": values, "ctx": ctx}


def prepare(doc):
	"""Fill a new Gym Check In from the rules. Desk entries that break a rule are refused outright; the
	kiosk and door code pass in their own decision so refusals can be logged."""
	if not doc.get("branch"):
		from gym_pulse.utils.settings import require_branch

		require_branch(doc)
	result = doc.flags.decided or decide(doc.member, doc.branch, doc.zone, doc.check_in_time)
	decision, membership = result["decision"], result["membership"]
	if not decision["allowed"] and not doc.flags.decided:
		frappe.throw(render(decision["message"], decision["args"]), title=_("Check-in Refused"))
	doc.result = "Allowed" if decision["allowed"] else "Denied"
	doc.denial_reason = None if decision["allowed"] else render(decision["message"], decision["args"])[:140]
	doc.membership = membership.get("name") if membership else None
	doc.plan = membership.get("plan") if membership else None
	doc.visit_counted = int(bool(decision["allowed"] and decision["counts_visit"]))
	if not doc.recorded_by and frappe.session.user != "Guest":
		doc.recorded_by = frappe.session.user


def after_insert(doc):
	if doc.result == "Allowed":
		if doc.visit_counted and doc.membership:
			use_visit(doc.membership)
		from gym_pulse.utils.classes import match_attendance

		match_attendance(doc)
		frappe.db.set_value(
			"Gym Member",
			doc.member,
			{
				"last_visit": doc.check_in_time,
				"total_visits": frappe.db.count(CHECK_IN, {"member": doc.member, "result": "Allowed"}),
			},
			update_modified=False,
		)
	check_in_event(
		branch=doc.branch,
		check_in=doc.name,
		member_name=doc.member_name,
		photo=frappe.db.get_value("Gym Member", doc.member, "photo"),
		result=doc.result,
		reason=doc.denial_reason,
		method=doc.method,
		time=str(doc.check_in_time),
		inside=inside_count(doc.branch),
	)


# ---------------------------------------------------------------------------------------------- actions
def check_in(member: str, branch: str, zone: str | None = None, method: str = "Front Desk") -> dict:
	now = now_datetime()
	if not frappe.db.get_value("Gym Branch", branch, "is_active"):
		frappe.throw(_("Branch {0} is not active.").format(branch))
	last = frappe.db.get_value(
		CHECK_IN,
		{"member": member, "branch": branch, "result": "Allowed", "check_out_time": ("is", "not set")},
		["name", "check_in_time"],
		order_by="check_in_time desc",
		as_dict=True,
	)
	if last and calc.is_repeat_scan(last.check_in_time, now, cint(setting("cooldown_minutes", 5))):
		return card(frappe.get_doc(CHECK_IN, last.name), repeat=True)
	result = decide(member, branch, zone, now)
	doc = frappe.new_doc(CHECK_IN)
	doc.update({"member": member, "branch": branch, "zone": zone, "check_in_time": now, "method": method})
	doc.flags.decided = result
	doc.insert(ignore_permissions=True)
	return card(doc, result=result)


def card(doc, repeat: bool = False, result: dict | None = None) -> dict:
	"""What the kiosk shows: the decision, the member, and anything the desk should mention."""
	member = frappe.db.get_value("Gym Member", doc.member, MEMBER_FIELDS, as_dict=True)
	result = result or decide(doc.member, doc.branch, doc.zone, doc.check_in_time)
	membership = dict(result["membership"] or {})
	if membership.get("name") and membership.get("plan_type") == "Visit Pack":
		# this visit has just been taken off the pack
		membership["visits_remaining"] = cint(
			frappe.db.get_value("Gym Membership", membership["name"], "visits_remaining")
		)
	class_title = None
	if doc.class_booking:
		class_title = frappe.db.get_value("Gym Class Booking", doc.class_booking, "class_type")
	alerts = []
	if doc.result == "Allowed":
		alerts = [
			render(message, args)
			for _code, message, args in calc.check_in_alerts(
				{
					"now": doc.check_in_time,
					"membership": membership,
					"renewed": membership.get("renewed"),
					"outstanding": member.outstanding_amount,
					"date_of_birth": member.date_of_birth,
					"health_flag": member.health_flag,
					"class_title": class_title,
				}
			)
		]
	if repeat:
		message = _("Welcome back, already checked in at {0}.").format(
			get_datetime(doc.check_in_time).strftime("%H:%M")
		)
	elif doc.result == "Allowed":
		message = _("Welcome, {0}!").format(member.full_name.split(" ")[0])
	else:
		message = doc.denial_reason
	return {
		"allowed": doc.result == "Allowed",
		"repeat": repeat,
		"message": message,
		"check_in": doc.name,
		"time": str(doc.check_in_time),
		"member": {
			"name": member.name,
			"full_name": member.full_name,
			"photo": member.photo,
			"status": member.status,
			"plan": membership.get("plan") or member.current_plan,
			"valid_until": str(member.valid_until or membership.get("end_date") or ""),
			"visits_remaining": membership.get("visits_remaining")
			if membership.get("plan_type") == "Visit Pack"
			else None,
		},
		"alerts": alerts,
		"inside": inside_count(doc.branch),
	}


def check_out(name: str, auto: bool = False, when=None):
	doc = frappe.get_doc(CHECK_IN, name)
	if doc.result != "Allowed" or doc.check_out_time:
		return doc
	doc.check_out_time = when or now_datetime()
	doc.auto_checked_out = int(auto)
	doc.flags.ignore_permissions = True
	doc.save()
	check_in_event(branch=doc.branch, check_in=doc.name, checked_out=1, inside=inside_count(doc.branch))
	return doc


def auto_check_out() -> int:
	hours = cint(setting("auto_checkout_hours", 4)) or 4
	rows = frappe.get_all(
		CHECK_IN,
		filters={
			"result": "Allowed",
			"check_out_time": ("is", "not set"),
			"check_in_time": ("<", add_to_date(now_datetime(), hours=-hours)),
		},
		fields=["name", "check_in_time"],
		limit=1000,
	)
	for row in rows:
		check_out(row.name, auto=True, when=add_to_date(row.check_in_time, hours=hours))
	return len(rows)


# ---------------------------------------------------------------------------------------------- door QR code
def door_code(branch: str, zone: str | None = None) -> dict:
	if not cint(setting("allow_self_check_in")):
		frappe.throw(_("Self check-in is switched off in GymPulse Settings."))
	code = frappe.db.get_value("Gym Branch", {"name": branch, "is_active": 1}, "branch_code")
	if not code:
		frappe.throw(_("Branch {0} is not active.").format(branch))
	rotation = max(cint(setting("qr_rotation_seconds", 30)), 10)
	now = time.time()
	token = calc.door_token(door_secret(), code, zone, calc.door_window(now, rotation))
	url = qr.door_url(code, zone, token)
	return {
		"svg": qr.svg(url, scale=8),
		"url": url,
		"rotation": rotation,
		"expires_in": round(rotation - (now % rotation), 1),
		"inside": inside_count(branch),
	}


def self_check_in(member: str, branch_code: str, zone: str | None, token: str) -> dict:
	if not cint(setting("allow_self_check_in")):
		frappe.throw(_("Self check-in is switched off. Please check in at the front desk."))
	branch = frappe.db.get_value("Gym Branch", {"branch_code": branch_code, "is_active": 1}, "name")
	if not branch:
		frappe.throw(_("This code is not from one of our branches."))
	if zone and not frappe.db.exists("Gym Zone", zone):
		zone = None
	if not calc.door_token_valid(
		door_secret(), branch_code, zone, token, time.time(), cint(setting("qr_rotation_seconds", 30))
	):
		frappe.throw(
			_("This code has expired. Please scan the screen at the door again."), title=_("Code Expired")
		)
	return check_in(member, branch, zone, method="Door QR")


# ---------------------------------------------------------------------------------------------- live data
def recent_check_ins(branch: str | None = None, limit: int = 15) -> list[dict]:
	filters = {"branch": branch} if branch else {}
	rows = frappe.get_all(
		CHECK_IN,
		filters=filters,
		fields=[
			"name",
			"member",
			"member_name",
			"check_in_time",
			"check_out_time",
			"result",
			"denial_reason",
			"method",
			"branch",
		],
		order_by="check_in_time desc",
		limit=limit,
	)
	photos = dict(
		frappe.get_all(
			"Gym Member",
			filters={"name": ("in", [r.member for r in rows] or [""])},
			fields=["name", "photo"],
			as_list=True,
		)
	)
	for row in rows:
		row.photo = photos.get(row.member)
	return rows
