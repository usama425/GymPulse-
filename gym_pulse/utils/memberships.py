"""Membership engine.

Prices and dates of a membership, its status, the extra days added by freezes, closures and referral
rewards, renewals (manual, online and automatic), plan changes with a pro-rata credit, terminations, and
the summary kept on each Gym Member.

The end date of a submitted membership is always rebuilt from its parts: the plan's own end date, plus the
extra days in its Extensions table, cut short only by a plan change or a termination. When the end date
moves, a renewal that follows on moves with it, so memberships never overlap.
"""

import frappe
from frappe import _
from frappe.utils import add_days, cint, date_diff, flt, get_link_to_form, getdate, nowdate

from gym_pulse.utils import calculations as calc
from gym_pulse.utils.permissions import is_manager, require_roles
from gym_pulse.utils.settings import setting, tax_settings

MEMBERSHIP = "Gym Membership"


# ---------------------------------------------------------------------------------------------- lookups
def plan_dict(plan_name: str) -> dict:
	plan = frappe.get_cached_doc("Gym Membership Plan", plan_name)
	return {
		"name": plan.name,
		"plan_type": plan.plan_type,
		"price": flt(plan.price),
		"is_trial": cint(plan.is_trial),
		"all_branches": cint(plan.all_branches),
		"branches": [row.branch for row in plan.branches],
		"extra_zones": [row.zone for row in plan.extra_zones],
		"access_from": plan.access_from,
		"access_to": plan.access_to,
		"max_visits_per_day": cint(plan.max_visits_per_day),
		"class_access": plan.class_access or "All Classes",
		"class_types": [row.class_type for row in plan.class_types],
		"classes_per_month": cint(plan.classes_per_month),
		"allow_freeze": cint(plan.allow_freeze),
		"max_freezes": cint(plan.max_freezes),
		"min_freeze_days": cint(plan.min_freeze_days),
		"max_freeze_days": cint(plan.max_freeze_days),
		"freeze_fee": flt(plan.freeze_fee),
	}


def freeze_windows(membership_name: str, exclude: str | None = None) -> list:
	filters = {"membership": membership_name, "docstatus": 1}
	if exclude:
		filters["name"] = ("!=", exclude)
	rows = frappe.get_all(
		"Gym Membership Freeze", filters=filters, fields=["from_date", "to_date", "resumed_on"]
	)
	windows = (calc.freeze_window(r.from_date, r.to_date, r.resumed_on) for r in rows)
	return [w for w in windows if w]


def compute_status(doc, today=None) -> str:
	today = getdate(today or nowdate())
	windows = freeze_windows(doc.name) if doc.docstatus == 1 and not doc.is_new() else []
	terminated = bool(doc.terminated_on) and today > getdate(doc.end_date)
	return calc.membership_status(
		doc.docstatus,
		doc.start_date,
		doc.end_date,
		today,
		frozen=calc.is_frozen_on(today, windows),
		changed=bool(doc.changed_to),
		terminated=terminated,
		plan_type=doc.plan_type,
		visits_remaining=cint(doc.visits_remaining) if doc.plan_type == "Visit Pack" else None,
	)


def running_membership(member: str, on=None) -> dict | None:
	"""The membership a member is using on a day (or the next one to start, when none is running)."""
	on = getdate(on or nowdate())
	rows = frappe.get_all(
		MEMBERSHIP,
		filters={"member": member, "docstatus": 1, "status": ("in", calc.OPEN_MEMBERSHIP_STATUSES)},
		fields=["name", "plan", "status", "start_date", "end_date", "renewal"],
		order_by="start_date asc",
	)
	for row in rows:
		if getdate(row.start_date) <= on <= getdate(row.end_date):
			return row
	return rows[0] if rows else None


# ---------------------------------------------------------------------------------------------- draft rules
def validate_membership(doc):
	"""Draft memberships and the submit itself (docstatus is already 1 when submitting)."""
	plan = frappe.get_cached_doc("Gym Membership Plan", doc.plan)
	if doc.is_new() and not plan.is_active:
		frappe.throw(_("Plan {0} is no longer sold.").format(frappe.bold(doc.plan)))
	if (
		doc.is_new()
		and frappe.db.get_value("Gym Member", doc.member, "blocked")
		and doc.source != "Auto Renewal"
	):
		frappe.msgprint(_("Note: this member's access is blocked."), indicator="orange", alert=True)
	set_dates(doc, plan)
	apply_pricing(doc, plan)
	_validate_trial(doc, plan)
	_validate_overlap(doc)
	doc.status = compute_status(doc)


def set_dates(doc, plan=None):
	plan = plan or frappe.get_cached_doc("Gym Membership Plan", doc.plan)
	doc.plan_type = plan.plan_type
	doc.base_end_date = calc.term_end(
		doc.start_date, plan.plan_type, plan.duration_value, plan.duration_unit, plan.validity_days
	)
	if plan.plan_type == "Visit Pack":
		doc.visits_included = cint(plan.visits_included)
	else:
		doc.visits_included = doc.visits_used = 0
	rebuild_end_date(doc)
	doc.payment_due_date = add_days(doc.start_date, cint(setting("payment_due_days", 7)))


def rebuild_end_date(doc):
	doc.extension_days = sum(cint(row.days) for row in doc.extensions)
	freezes = [row for row in doc.extensions if row.reason == "Freeze"]
	doc.freeze_count = len(freezes)
	doc.frozen_days = sum(cint(row.days) for row in freezes)
	end = add_days(doc.base_end_date, doc.extension_days)
	if doc.ends_early_on and getdate(doc.ends_early_on) < getdate(end):
		end = doc.ends_early_on
	doc.end_date = end
	if doc.plan_type == "Visit Pack":
		doc.visits_remaining = max(cint(doc.visits_included) - cint(doc.visits_used), 0)


def apply_pricing(doc, plan=None):
	plan = plan or frappe.get_cached_doc("Gym Membership Plan", doc.plan)
	doc.plan_price = flt(plan.price)
	promo = validate_promo(doc)
	renewal = doc.source in ("Renewal", "Auto Renewal")
	if doc.source == "Plan Change":
		fee = flt(setting("plan_change_fee"))
	elif (
		doc.waive_joining_fee
		or (renewal and cint(setting("waive_joining_fee_on_renewal")))
		or (promo and promo.waive_joining_fee)
	):
		fee = 0
	else:
		fee = flt(plan.joining_fee)
	doc.joining_fee = fee
	limit = flt(setting("max_discount_percent"))
	if (
		flt(doc.discount_percent) > limit
		and not doc.flags.system_pricing
		and not is_manager()
		and doc.has_value_changed("discount_percent")
	):
		frappe.throw(
			_("Discounts above {0}% need a Gym Manager.").format(limit), title=_("Discount Too High")
		)
	promo_amount = (
		calc.promo_discount(doc.plan_price, promo.discount_type, promo.discount_value) if promo else 0
	)
	rate, inclusive = tax_settings()
	doc.update(
		calc.membership_amounts(
			doc.plan_price, fee, promo_amount, doc.discount_percent, doc.credit_from_previous, rate, inclusive
		)
	)
	refresh_amount_due(doc)


def refresh_amount_due(doc):
	doc.total_due = calc.money(flt(doc.grand_total) + flt(doc.additional_charges))
	doc.outstanding_amount, doc.payment_status = calc.payment_state(doc.total_due, doc.paid_amount)


def validate_promo(doc):
	if not doc.promo_code:
		return None
	if not frappe.db.exists("Gym Promo Code", doc.promo_code):
		frappe.throw(_("Promo code {0} does not exist.").format(frappe.bold(doc.promo_code)))
	promo = frappe.get_cached_doc("Gym Promo Code", doc.promo_code)
	today = getdate(nowdate())

	def refuse(message):
		frappe.throw(message, title=_("Promo Code {0}").format(promo.name))

	if not promo.is_active:
		refuse(_("This code is no longer active."))
	if promo.valid_from and today < getdate(promo.valid_from):
		refuse(_("This code is valid from {0}.").format(frappe.format(promo.valid_from, "Date")))
	if promo.valid_until and today > getdate(promo.valid_until):
		refuse(_("This code expired on {0}.").format(frappe.format(promo.valid_until, "Date")))
	plans = [row.plan for row in promo.plans]
	if plans and doc.plan not in plans:
		refuse(_("This code is not valid for the {0} plan.").format(doc.plan))
	others = {"promo_code": promo.name, "docstatus": 1, "name": ("!=", doc.name or "")}
	if cint(promo.max_uses) and frappe.db.count(MEMBERSHIP, others) >= cint(promo.max_uses):
		refuse(_("This code has been used the maximum number of times."))
	if promo.once_per_member and frappe.db.exists(MEMBERSHIP, {**others, "member": doc.member}):
		refuse(_("This member has already used this code."))
	if promo.new_members_only and frappe.db.exists(
		MEMBERSHIP, {"member": doc.member, "docstatus": 1, "name": ("!=", doc.name or "")}
	):
		refuse(_("This code is for new members only."))
	return promo


def _validate_trial(doc, plan):
	if not plan.is_trial:
		return
	trial_plans = frappe.get_all("Gym Membership Plan", filters={"is_trial": 1}, pluck="name")
	if frappe.db.exists(
		MEMBERSHIP,
		{
			"member": doc.member,
			"plan": ("in", trial_plans),
			"docstatus": ("<", 2),
			"name": ("!=", doc.name or ""),
		},
	):
		frappe.throw(_("A free trial can only be taken once."), title=_("Trial Already Used"))


def _validate_overlap(doc):
	rows = frappe.get_all(
		MEMBERSHIP,
		filters={"member": doc.member, "docstatus": 1, "name": ("!=", doc.name or "")},
		fields=["name", "start_date", "end_date", "status"],
	)
	start, end = getdate(doc.start_date), getdate(doc.end_date)
	for row in rows:
		if getdate(row.start_date) <= end and start <= getdate(row.end_date):
			frappe.throw(
				_(
					"{0} already has membership {1} from {2} to {3}. Renew it instead, so the new one starts when it ends."
				).format(
					doc.member_name or doc.member,
					get_link_to_form(MEMBERSHIP, row.name),
					frappe.format(row.start_date, "Date"),
					frappe.format(row.end_date, "Date"),
				),
				title=_("Overlapping Membership"),
			)


# ---------------------------------------------------------------------------------------------- submit / cancel
def on_submit(doc):
	if doc.renewed_from:
		frappe.db.set_value(MEMBERSHIP, doc.renewed_from, "renewal", doc.name, update_modified=False)
	refresh_promo_usage(doc.promo_code)
	reward_referrer(doc)
	update_plan_count(doc.plan)
	update_member_summary(doc.member)
	from gym_pulse.utils import emails

	emails.send_membership_confirmation(doc)


def before_cancel(doc):
	if flt(doc.paid_amount) > 0:
		frappe.throw(
			_("Payments of {0} are allocated to this membership. Cancel those payments first.").format(
				frappe.format(doc.paid_amount, "Currency")
			)
		)
	for field, label in (("renewal", _("renewal")), ("changed_to", _("plan change"))):
		other = doc.get(field)
		if other and frappe.db.get_value(MEMBERSHIP, other, "docstatus") == 1:
			frappe.throw(_("Cancel the {0} {1} first.").format(label, get_link_to_form(MEMBERSHIP, other)))
	freeze = frappe.db.get_value("Gym Membership Freeze", {"membership": doc.name, "docstatus": 1}, "name")
	if freeze:
		frappe.throw(_("Cancel freeze {0} first.").format(get_link_to_form("Gym Membership Freeze", freeze)))


def on_cancel(doc):
	doc.db_set("status", "Cancelled", update_modified=False)
	# clear the links back to this membership (Frappe refuses the cancel while a submitted one points here)
	if doc.renewed_from:
		frappe.db.set_value(MEMBERSHIP, doc.renewed_from, "renewal", None, update_modified=False)
	if doc.changed_from:
		old = frappe.get_doc(MEMBERSHIP, doc.changed_from)
		old.changed_to = None
		old.ends_early_on = None
		save_submitted(old)
	from gym_pulse.utils.classes import cancel_member_bookings

	cancel_member_bookings(doc.member, membership=doc.name, note=_("Membership cancelled"))
	undo_referral_reward(doc)
	refresh_promo_usage(doc.promo_code)
	update_plan_count(doc.plan)
	update_member_summary(doc.member)


def save_submitted(doc):
	"""Save a submitted membership after the code changed its extra days, cut-off or links."""
	doc.flags.ignore_validate_update_after_submit = True
	doc.flags.ignore_permissions = True
	doc.save()


def before_update_after_submit(doc):
	rebuild_end_date(doc)
	refresh_amount_due(doc)
	doc.status = compute_status(doc)


def on_update_after_submit(doc):
	shift_renewal(doc)
	update_plan_count(doc.plan)
	update_member_summary(doc.member)


def shift_renewal(doc):
	"""Keep a renewal starting the day after this membership ends."""
	if not doc.renewal:
		return
	renewal = frappe.get_doc(MEMBERSHIP, doc.renewal)
	new_start = getdate(add_days(doc.end_date, 1))
	if renewal.docstatus == 2 or getdate(renewal.start_date) == new_start:
		return
	if renewal.status not in ("Draft", "Scheduled"):
		return
	shift = date_diff(new_start, renewal.start_date)
	renewal.start_date = new_start
	renewal.base_end_date = add_days(renewal.base_end_date, shift)
	renewal.payment_due_date = add_days(renewal.payment_due_date, shift)
	renewal.add_comment(
		"Info",
		_("Start moved to {0} because {1} now ends earlier.").format(
			frappe.format(new_start, "Date"), doc.name
		)
		if shift < 0
		else _("Start moved to {0} because {1} was extended.").format(
			frappe.format(new_start, "Date"), doc.name
		),
	)
	if renewal.docstatus == 0:
		renewal.flags.ignore_permissions = True
		renewal.save()
	else:
		save_submitted(renewal)


# ---------------------------------------------------------------------------------------------- extra days
def add_extension(membership_name: str, days: int, reason: str, reference=(None, None), note=None, fee=0):
	doc = frappe.get_doc(MEMBERSHIP, membership_name)
	if doc.docstatus != 1:
		frappe.throw(_("Days can only be added to a submitted membership."))
	doc.append(
		"extensions",
		{
			"extension_date": nowdate(),
			"days": cint(days),
			"reason": reason,
			"reference_doctype": reference[0],
			"reference_name": reference[1],
			"note": (note or "")[:140],
		},
	)
	if fee:
		doc.additional_charges = calc.money(flt(doc.additional_charges) + flt(fee))
	save_submitted(doc)
	return doc


def remove_extensions(reference_doctype: str, reference_name: str, fee=0) -> list[str]:
	parents = frappe.get_all(
		"Gym Membership Extension",
		filters={
			"reference_doctype": reference_doctype,
			"reference_name": reference_name,
			"parenttype": MEMBERSHIP,
		},
		pluck="parent",
		distinct=True,
	)
	for name in parents:
		doc = frappe.get_doc(MEMBERSHIP, name)
		doc.extensions = [
			row
			for row in doc.extensions
			if not (row.reference_doctype == reference_doctype and row.reference_name == reference_name)
		]
		if fee:
			doc.additional_charges = calc.money(max(flt(doc.additional_charges) - flt(fee), 0))
		save_submitted(doc)
	return parents


def set_extension_days(reference_doctype: str, reference_name: str, days: int):
	for name in frappe.get_all(
		"Gym Membership Extension",
		filters={
			"reference_doctype": reference_doctype,
			"reference_name": reference_name,
			"parenttype": MEMBERSHIP,
		},
		pluck="parent",
		distinct=True,
	):
		doc = frappe.get_doc(MEMBERSHIP, name)
		for row in doc.extensions:
			if row.reference_doctype == reference_doctype and row.reference_name == reference_name:
				row.days = cint(days)
		save_submitted(doc)


def add_days_manually(membership_name: str, days: int, reason: str, note: str):
	require_roles(action=_("add days to a membership"))
	if cint(days) <= 0 or cint(days) > 365:
		frappe.throw(_("Add between 1 and 365 days."))
	if reason not in ("Compensation", "Other"):
		reason = "Compensation"
	return add_extension(
		membership_name, days, reason, note=note or _("Added by {0}").format(frappe.session.user)
	)


# ---------------------------------------------------------------------------------------------- renewals
def make_renewal(source_name: str, plan=None, start_date=None, source="Renewal", submit=False):
	old = frappe.get_doc(MEMBERSHIP, source_name)
	if old.docstatus != 1 or old.status in ("Cancelled", "Plan Changed", "Terminated"):
		frappe.throw(_("Only a submitted, running or expired membership can be renewed."))
	existing = frappe.db.get_value(MEMBERSHIP, {"renewed_from": old.name, "docstatus": ("<", 2)}, "name")
	if existing:
		frappe.throw(
			_("This membership is already renewed by {0}.").format(get_link_to_form(MEMBERSHIP, existing)),
			title=_("Already Renewed"),
		)
	plan = plan or old.plan
	if not frappe.db.get_value("Gym Membership Plan", plan, "is_active"):
		frappe.throw(_("Plan {0} is no longer sold: choose another plan.").format(frappe.bold(plan)))
	if cint(frappe.db.get_value("Gym Membership Plan", plan, "is_trial")):
		frappe.throw(_("A free trial cannot be renewed: choose a paid plan."))
	new = frappe.new_doc(MEMBERSHIP)
	new.update(
		{
			"member": old.member,
			"plan": plan,
			"start_date": start_date or calc.renewal_start(old.end_date, nowdate()),
			"branch": old.branch,
			"source": source,
			"auto_renew": old.auto_renew,
			"renewed_from": old.name,
			"discount_percent": flt(setting("renewal_discount_percent")),
		}
	)
	new.flags.system_pricing = True
	new.insert(ignore_permissions=True)
	if submit:
		new.submit()
	return new


def process_auto_renewals(today=None) -> int:
	today = getdate(today or nowdate())
	lead = cint(setting("auto_renew_days_before", 3))
	rows = frappe.get_all(
		MEMBERSHIP,
		filters={
			"docstatus": 1,
			"auto_renew": 1,
			"status": ("in", ("Active", "Frozen")),
			"end_date": ("<=", add_days(today, lead)),
		},
		fields=["name", "renewal"],
	)
	count = 0
	for row in rows:
		if row.renewal or frappe.db.exists(MEMBERSHIP, {"renewed_from": row.name, "docstatus": ("<", 2)}):
			continue
		frappe.db.savepoint("gym_auto_renewal")
		try:
			make_renewal(row.name, source="Auto Renewal", submit=True)
			count += 1
		except Exception:
			frappe.db.rollback(save_point="gym_auto_renewal")
			frappe.log_error(title=f"GymPulse: automatic renewal of {row.name} failed")
	return count


def send_renewal_reminders(today=None) -> int:
	from gym_pulse.utils import emails

	today = getdate(today or nowdate())
	days = calc.parse_day_list(setting("renewal_reminder_days"))
	if not days:
		return 0
	rows = frappe.get_all(
		MEMBERSHIP,
		filters={
			"docstatus": 1,
			"auto_renew": 0,
			"status": ("in", ("Active", "Frozen")),
			"end_date": ("between", (today, add_days(today, max(days)))),
		},
		fields=["name", "end_date", "renewal", "last_reminder_days"],
	)
	sent = 0
	for row in rows:
		if row.renewal or frappe.db.exists(MEMBERSHIP, {"renewed_from": row.name, "docstatus": ("<", 2)}):
			continue
		due = calc.reminder_due(date_diff(row.end_date, today), days, cint(row.last_reminder_days))
		if not due:
			continue
		emails.send_renewal_reminder(frappe.get_doc(MEMBERSHIP, row.name))
		frappe.db.set_value(MEMBERSHIP, row.name, "last_reminder_days", due, update_modified=False)
		sent += 1
	return sent


# ---------------------------------------------------------------------------------------------- plan changes
def plan_change_preview(membership_name: str, new_plan: str, today=None) -> dict:
	today = getdate(today or nowdate())
	old = frappe.get_doc(MEMBERSHIP, membership_name)
	if old.docstatus != 1 or old.status != "Active":
		frappe.throw(_("Only an active membership can change plan (this one is {0}).").format(_(old.status)))
	if new_plan == old.plan:
		frappe.throw(_("Choose a different plan."))
	plan = frappe.get_cached_doc("Gym Membership Plan", new_plan)
	if not plan.is_active or plan.is_trial:
		frappe.throw(_("Plan {0} cannot be chosen.").format(frappe.bold(new_plan)))
	renewal = frappe.db.get_value(MEMBERSHIP, {"renewed_from": old.name, "docstatus": ("<", 2)}, "name")
	if renewal:
		frappe.throw(
			_("This membership is already renewed by {0}. Change the plan when the renewal starts.").format(
				get_link_to_form(MEMBERSHIP, renewal)
			)
		)
	if frappe.db.exists(
		"Gym Membership Freeze", {"membership": old.name, "docstatus": 1, "status": "Scheduled"}
	):
		frappe.throw(_("Cancel the membership's upcoming freeze before changing the plan."))
	downgrade = calc.is_downgrade(old.plan_price, plan.price)
	if downgrade and not cint(setting("allow_downgrades")) and not is_manager():
		frappe.throw(
			_("Changing to a cheaper plan is not allowed (GymPulse Settings)."), title=_("Downgrade")
		)
	value = flt(old.plan_price) - flt(old.discount_amount)
	credit = calc.plan_change_credit(
		value, old.plan_type, old.start_date, old.end_date, today, old.visits_included, old.visits_remaining
	)
	fee = flt(setting("plan_change_fee"))
	rate, inclusive = tax_settings()
	amounts = calc.membership_amounts(plan.price, fee, 0, 0, credit, rate, inclusive)
	return {
		"current_plan": old.plan,
		"new_plan": plan.name,
		"credit": credit,
		"credit_used": amounts["credit_from_previous"],
		"credit_lost": calc.money(credit - amounts["credit_from_previous"]),
		"new_price": flt(plan.price),
		"fee": fee,
		"total": amounts["grand_total"],
		"is_downgrade": downgrade,
		"old_ends": add_days(today, -1),
		"new_starts": today,
		"new_ends": calc.term_end(
			today, plan.plan_type, plan.duration_value, plan.duration_unit, plan.validity_days
		),
	}


def change_plan(membership_name: str, new_plan: str, discount_percent=0):
	preview = plan_change_preview(membership_name, new_plan)
	old = frappe.get_doc(MEMBERSHIP, membership_name)
	new = frappe.new_doc(MEMBERSHIP)
	new.update(
		{
			"member": old.member,
			"plan": new_plan,
			"start_date": preview["new_starts"],
			"branch": old.branch,
			"source": "Plan Change",
			"changed_from": old.name,
			"credit_from_previous": preview["credit"],
			"discount_percent": flt(discount_percent),
			"auto_renew": old.auto_renew,
		}
	)
	new.flags.system_pricing = not flt(discount_percent)
	# the old membership ends yesterday first, so the two never overlap
	old.ends_early_on = preview["old_ends"]
	old.changed_to = None
	save_submitted(old)
	new.insert(ignore_permissions=True)
	new.submit()
	old.reload()
	old.changed_to = new.name
	save_submitted(old)
	move_bookings(old.name, new)
	new.add_comment(
		"Info",
		_("Changed from {0} ({1}): credit {2} for the unused part.").format(
			old.name, old.plan, frappe.format(preview["credit"], "Currency")
		),
	)
	return new


def move_bookings(old_name: str, new):
	"""Upcoming class bookings follow the member to the new membership when the new plan allows them."""
	from gym_pulse.utils.classes import cancel_booking, class_allowed

	plan = plan_dict(new.plan)
	for row in frappe.get_all(
		"Gym Class Booking",
		filters={
			"membership": old_name,
			"status": ("in", ("Booked", "Waitlisted")),
			"session_date": (">=", nowdate()),
		},
		fields=["name", "class_type"],
	):
		if class_allowed(plan, row.class_type):
			frappe.db.set_value("Gym Class Booking", row.name, "membership", new.name, update_modified=False)
		else:
			cancel_booking(row.name, staff=True, note=_("Not included in the new plan"))


# ---------------------------------------------------------------------------------------------- termination
def terminate(membership_name: str, last_day, reason: str):
	require_roles(action=_("terminate memberships"))
	doc = frappe.get_doc(MEMBERSHIP, membership_name)
	if doc.docstatus != 1 or doc.status not in ("Active", "Frozen"):
		frappe.throw(_("Only a running membership can be terminated."))
	last_day = getdate(last_day)
	if last_day < getdate(nowdate()) and not is_manager():
		frappe.throw(_("The last day cannot be in the past."))
	if not getdate(doc.start_date) <= last_day <= getdate(doc.end_date):
		frappe.throw(_("The last day must fall within the membership."))
	if not (reason or "").strip():
		frappe.throw(_("Give a reason."))
	renewal = frappe.db.get_value(MEMBERSHIP, {"renewed_from": doc.name, "docstatus": ("<", 2)}, "name")
	if renewal:
		frappe.throw(
			_("Cancel or delete the renewal {0} first.").format(get_link_to_form(MEMBERSHIP, renewal)),
			title=_("Renewal Exists"),
		)
	doc.terminated_on = last_day
	doc.ends_early_on = last_day
	doc.termination_reason = reason.strip()[:500]
	doc.auto_renew = 0
	save_submitted(doc)
	from gym_pulse.utils.classes import cancel_member_bookings

	cancel_member_bookings(
		doc.member, from_date=add_days(last_day, 1), membership=doc.name, note=_("Membership terminated")
	)
	doc.add_comment(
		"Info", _("Terminated from {0}: {1}").format(frappe.format(last_day, "Date"), doc.termination_reason)
	)
	return doc


# ---------------------------------------------------------------------------------------------- visits
def use_visit(membership_name: str):
	frappe.db.sql(
		"""update `tabGym Membership`
		set visits_used = visits_used + 1, visits_remaining = greatest(visits_remaining - 1, 0)
		where name = %s""",
		membership_name,
	)
	doc = frappe.get_doc(MEMBERSHIP, membership_name)
	status = compute_status(doc)
	if status != doc.status:
		doc.db_set("status", status, update_modified=False)
		update_member_summary(doc.member)
		update_plan_count(doc.plan)


# ---------------------------------------------------------------------------------------------- referrals and promos
def reward_referrer(doc):
	days = cint(setting("referral_reward_days"))
	member = frappe.db.get_value("Gym Member", doc.member, ["referred_by", "referral_rewarded"], as_dict=True)
	if (
		not days
		or not member
		or not member.referred_by
		or member.referral_rewarded
		or flt(doc.grand_total) <= 0
		or cint(frappe.db.get_value("Gym Membership Plan", doc.plan, "is_trial"))
	):
		return
	target = running_membership(member.referred_by)
	referrer = frappe.get_doc("Gym Member", member.referred_by)
	if not target:
		referrer.add_comment(
			"Info",
			_("Referred {0}, but had no running membership to add the reward days to.").format(
				doc.member_name
			),
		)
		return
	add_extension(
		target.name, days, "Referral", (MEMBERSHIP, doc.name), note=_("Referred {0}").format(doc.member_name)
	)
	frappe.db.set_value("Gym Member", doc.member, "referral_rewarded", 1, update_modified=False)
	referrer.add_comment("Info", _("{0} free days for referring {1}.").format(days, doc.member_name))


def undo_referral_reward(doc):
	if remove_extensions(MEMBERSHIP, doc.name):
		frappe.db.set_value("Gym Member", doc.member, "referral_rewarded", 0, update_modified=False)


def refresh_promo_usage(code: str | None):
	if code:
		frappe.db.set_value(
			"Gym Promo Code",
			code,
			"times_used",
			frappe.db.count(MEMBERSHIP, {"promo_code": code, "docstatus": 1}),
			update_modified=False,
		)


# ---------------------------------------------------------------------------------------------- summaries
def update_plan_count(plan: str | None):
	if plan:
		frappe.db.set_value(
			"Gym Membership Plan",
			plan,
			"active_members",
			frappe.db.count(
				MEMBERSHIP, {"plan": plan, "docstatus": 1, "status": ("in", ("Active", "Frozen"))}
			),
			update_modified=False,
		)


def update_member_summary(member: str, today=None):
	today = getdate(today or nowdate())
	rows = frappe.get_all(
		MEMBERSHIP,
		filters={"member": member, "docstatus": 1},
		fields=["name", "plan", "status", "start_date", "end_date", "renewal"],
		order_by="start_date asc",
	)
	by_name = {row.name: row for row in rows}
	current = (
		next((r for r in rows if r.status in ("Active", "Frozen")), None)
		or next((r for r in rows if r.status == "Scheduled"), None)
		or (rows[-1] if rows else None)
	)
	valid_until = None
	if current:
		valid_until, following, seen = current.end_date, current.renewal, {current.name}
		while following and following in by_name and following not in seen:
			seen.add(following)
			row = by_name[following]
			if row.status in calc.OPEN_MEMBERSHIP_STATUSES:
				valid_until = row.end_date
			following = row.renewal
	outstanding = sum(
		flt(value)
		for doctype in (MEMBERSHIP, "Gym PT Subscription")
		for value in frappe.get_all(
			doctype,
			filters={"member": member, "docstatus": 1, "outstanding_amount": (">", 0)},
			pluck="outstanding_amount",
		)
	)
	frappe.db.set_value(
		"Gym Member",
		member,
		{
			"status": calc.member_status(r.status for r in rows),
			"current_membership": current.name if current else None,
			"current_plan": current.plan if current else None,
			"valid_until": valid_until,
			"member_since": rows[0].start_date if rows else None,
			"outstanding_amount": calc.money(outstanding),
		},
		update_modified=False,
	)


def refresh_statuses(today=None) -> dict:
	"""Daily: freezes and memberships move on with the calendar (Scheduled -> Active -> Expired...)."""
	today = getdate(today or nowdate())
	freezes = 0
	for row in frappe.get_all(
		"Gym Membership Freeze",
		filters={"docstatus": 1, "status": ("in", ("Scheduled", "Active"))},
		fields=["name", "status", "from_date", "to_date", "resumed_on"],
	):
		status = calc.freeze_status(1, row.from_date, row.to_date, today, row.resumed_on)
		if status != row.status:
			frappe.db.set_value("Gym Membership Freeze", row.name, "status", status, update_modified=False)
			freezes += 1
	members, plans = set(), set()
	for name in frappe.get_all(
		MEMBERSHIP, filters={"docstatus": 1, "status": ("in", calc.OPEN_MEMBERSHIP_STATUSES)}, pluck="name"
	):
		doc = frappe.get_doc(MEMBERSHIP, name)
		status = compute_status(doc, today)
		if status != doc.status:
			doc.db_set("status", status, update_modified=False)
			members.add(doc.member)
			plans.add(doc.plan)
	for member in members:
		update_member_summary(member, today)
	for plan in plans:
		update_plan_count(plan)
	return {"freezes": freezes, "memberships": len(members)}
