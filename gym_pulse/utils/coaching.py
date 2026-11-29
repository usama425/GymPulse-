"""Personal training packages and sessions, body assessments and trainer helpers."""

from datetime import timedelta

import frappe
from frappe import _
from frappe.utils import add_days, cint, flt, getdate, now_datetime, nowdate

from gym_pulse.utils import calculations as calc
from gym_pulse.utils.classes import studio_or_trainer_clash
from gym_pulse.utils.permissions import is_manager, trainer_for_user
from gym_pulse.utils.settings import setting, tax_settings

PT_SESSION, PT_SUBSCRIPTION = "Gym PT Session", "Gym PT Subscription"


# ---------------------------------------------------------------------------------------------- packages
def subscription_amounts(doc):
	package = frappe.get_cached_doc("Gym PT Package", doc.package)
	if doc.is_new() and not package.is_active:
		frappe.throw(_("Package {0} is no longer sold.").format(doc.package))
	limit = flt(setting("max_discount_percent"))
	if flt(doc.discount_percent) > limit and not is_manager() and doc.has_value_changed("discount_percent"):
		frappe.throw(
			_("Discounts above {0}% need a Gym Manager.").format(limit), title=_("Discount Too High")
		)
	doc.sessions_total = cint(package.sessions)
	doc.expiry_date = add_days(doc.start_date, max(cint(package.validity_days), 1) - 1)
	doc.price = flt(package.price)
	rate, inclusive = tax_settings()
	amounts = calc.membership_amounts(doc.price, 0, 0, doc.discount_percent, 0, rate, inclusive)
	doc.net_total, doc.tax_amount, doc.grand_total = (
		amounts["net_total"],
		amounts["tax_amount"],
		amounts["grand_total"],
	)
	doc.session_value = calc.money(doc.net_total / doc.sessions_total) if doc.sessions_total else 0
	doc.outstanding_amount, doc.payment_status = calc.payment_state(doc.grand_total, doc.paid_amount)
	if doc.docstatus == 0:
		doc.sessions_remaining = doc.sessions_total


def refresh_subscription(name: str | None):
	if not name:
		return
	counts = dict(
		frappe.db.sql(
			"select status, count(*) from `tabGym PT Session` where subscription = %s group by status", name
		)
	)
	values = frappe.db.get_value(
		PT_SUBSCRIPTION, name, ["docstatus", "sessions_total", "expiry_date"], as_dict=True
	)
	used = cint(counts.get("Completed")) + cint(counts.get("No Show"))
	booked = cint(counts.get("Scheduled"))
	frappe.db.set_value(
		PT_SUBSCRIPTION,
		name,
		{
			"sessions_used": used,
			"sessions_booked": booked,
			"sessions_remaining": max(cint(values.sessions_total) - used - booked, 0),
			"status": calc.pt_subscription_status(
				values.docstatus, cint(values.sessions_total), used, values.expiry_date, nowdate()
			),
		},
		update_modified=False,
	)


def refresh_subscription_statuses() -> int:
	changed = 0
	for row in frappe.get_all(
		PT_SUBSCRIPTION,
		filters={"docstatus": 1, "status": "Active", "expiry_date": ("<", nowdate())},
		pluck="name",
	):
		refresh_subscription(row)
		changed += 1
	return changed


# ---------------------------------------------------------------------------------------------- sessions
def pt_times(doc):
	doc.end_time = calc.add_minutes(doc.start_time, doc.duration)
	doc.starts_at = calc.combine(doc.session_date, doc.start_time)
	doc.ends_at = doc.starts_at + timedelta(minutes=cint(doc.duration))
	member_name = doc.member_name or frappe.db.get_value("Gym Member", doc.member, "full_name") or doc.member
	trainer_name = (
		doc.trainer_name or frappe.db.get_value("Gym Trainer", doc.trainer, "trainer_name") or doc.trainer
	)
	doc.title = f"{member_name} · {trainer_name}"


def validate_pt_session(doc):
	if not 15 <= cint(doc.duration) <= 240:
		frappe.throw(_("A session lasts between 15 and 240 minutes."))
	pt_times(doc)
	if doc.ends_at.date() != getdate(doc.session_date):
		frappe.throw(_("A session must end on the day it starts."))
	trainer = frappe.get_cached_doc("Gym Trainer", doc.trainer)
	if doc.status == "Scheduled" and trainer.status == "Left":
		frappe.throw(_("{0} has left the gym.").format(trainer.trainer_name))
	if doc.status in ("Completed", "No Show") and calc.to_datetime(doc.starts_at) > now_datetime():
		frappe.throw(_("A session in the future cannot be marked {0}.").format(_(doc.status)))
	if doc.status in ("Scheduled", "Completed"):
		clash = studio_or_trainer_clash(None, doc.trainer, doc.starts_at, doc.ends_at, pt_exclude=doc.name)
		if clash:
			frappe.throw(clash, title=_("Trainer Busy"))
		other = frappe.db.sql(
			"""select trainer_name from `tabGym PT Session`
			where member = %(member)s and status in ('Scheduled', 'Completed') and name != %(name)s
				and starts_at < %(ends)s and ends_at > %(starts)s limit 1""",
			{"member": doc.member, "name": doc.name or "", "starts": doc.starts_at, "ends": doc.ends_at},
		)
		if other:
			frappe.throw(_("The member already has a session with {0} at that time.").format(other[0][0]))
	if doc.status == "Scheduled" and not doc.outside_hours:
		rows = [
			(r.weekday, r.from_time, r.to_time)
			for r in trainer.availability
			if not r.branch or not doc.branch or r.branch == doc.branch
		]
		if trainer.availability and not calc.trainer_available(
			rows, doc.session_date, doc.start_time, doc.end_time
		):
			frappe.throw(
				_(
					"{0} does not usually train at this time. Pick another time, or tick 'Outside the Trainer's Usual Hours' if they agreed."
				).format(trainer.trainer_name),
				title=_("Outside Working Hours"),
			)
	if doc.complimentary:
		doc.subscription = None
		return
	if not doc.subscription:
		frappe.throw(_("Choose the member's training package, or tick Free Session."))
	sub = frappe.db.get_value(
		PT_SUBSCRIPTION,
		doc.subscription,
		["member", "docstatus", "status", "start_date", "expiry_date", "sessions_total"],
		as_dict=True,
	)
	if not sub or sub.member != doc.member or sub.docstatus != 1:
		frappe.throw(_("{0} is not a submitted package of this member.").format(doc.subscription))
	before = doc.get_doc_before_save()
	counts_now = doc.status in ("Scheduled", "Completed", "No Show")
	counted_before = (
		bool(before)
		and before.status in ("Scheduled", "Completed", "No Show")
		and before.subscription == doc.subscription
	)
	if counts_now and not counted_before:
		if sub.status not in ("Active",):
			frappe.throw(_("Package {0} is {1}.").format(doc.subscription, _(sub.status)))
		if not getdate(sub.start_date) <= getdate(doc.session_date) <= getdate(sub.expiry_date):
			frappe.throw(
				_("Package {0} can be used from {1} to {2}.").format(
					doc.subscription,
					frappe.format(sub.start_date, "Date"),
					frappe.format(sub.expiry_date, "Date"),
				)
			)
		taken = frappe.db.count(
			PT_SESSION,
			{
				"subscription": doc.subscription,
				"status": ("in", ("Scheduled", "Completed", "No Show")),
				"name": ("!=", doc.name or ""),
			},
		)
		if taken >= cint(sub.sessions_total):
			frappe.throw(
				_("All {0} sessions of package {1} are used or booked.").format(
					sub.sessions_total, doc.subscription
				)
			)


def after_pt_session_change(doc):
	before = doc.get_doc_before_save()
	refresh_subscription(doc.subscription)
	if before and before.subscription and before.subscription != doc.subscription:
		refresh_subscription(before.subscription)


# ---------------------------------------------------------------------------------------------- assessments
ASSESSMENT_FIELDS = [
	"name",
	"assessment_date",
	"height_cm",
	"weight_kg",
	"body_fat_percent",
	"muscle_mass_kg",
	"waist_cm",
	"bmi",
	"resting_heart_rate",
	"pushups",
	"plank_seconds",
]


def assessment_metrics(doc):
	member = frappe.db.get_value(
		"Gym Member", doc.member, ["date_of_birth", "gender", "target_weight"], as_dict=True
	)
	previous = frappe.get_all(
		"Gym Body Assessment",
		filters={
			"member": doc.member,
			"assessment_date": ("<=", doc.assessment_date),
			"name": ("!=", doc.name or ""),
		},
		fields=ASSESSMENT_FIELDS,
		order_by="assessment_date desc, creation desc",
		limit=1,
	)
	previous = previous[0] if previous else None
	if not flt(doc.height_cm) and previous:
		doc.height_cm = previous.height_cm
	if not doc.trainer:
		doc.trainer = trainer_for_user()
	if not doc.next_assessment_date:
		doc.next_assessment_date = add_days(doc.assessment_date, 30)
	doc.gender = member.gender
	doc.age = calc.age_on(member.date_of_birth, doc.assessment_date)
	doc.bmi = calc.bmi(doc.weight_kg, doc.height_cm)
	doc.bmi_category = calc.bmi_category(doc.bmi)
	doc.fat_mass_kg, doc.lean_mass_kg = calc.body_composition(doc.weight_kg, doc.body_fat_percent)
	doc.bmr = calc.bmr(doc.weight_kg, doc.height_cm, doc.age, doc.gender)
	doc.waist_hip_ratio = calc.ratio(doc.waist_cm, doc.hip_cm)
	doc.blood_pressure_category = calc.blood_pressure_category(doc.systolic_bp, doc.diastolic_bp)
	doc.previous_assessment = previous.name if previous else None
	doc.weight_change = calc.change(doc.weight_kg, previous.weight_kg) if previous else None
	doc.body_fat_change = calc.change(doc.body_fat_percent, previous.body_fat_percent) if previous else None
	doc.waist_change = calc.change(doc.waist_cm, previous.waist_cm) if previous else None
	doc.target_weight = member.target_weight
	doc.to_target_kg = (
		round(flt(doc.weight_kg) - flt(member.target_weight), 1) if flt(member.target_weight) else None
	)


def progress(member: str, shared_only: bool = False) -> list[dict]:
	filters = {"member": member}
	if shared_only:
		filters["shared_with_member"] = 1
	rows = frappe.get_all(
		"Gym Body Assessment",
		filters=filters,
		fields=ASSESSMENT_FIELDS,
		order_by="assessment_date asc, creation asc",
	)
	for row in rows:
		row.assessment_date = str(row.assessment_date)
	return rows


def assessment_comparison(doc) -> list[dict]:
	"""Rows for the assessment print format: first, previous and this assessment side by side."""
	first = frappe.get_all(
		"Gym Body Assessment",
		filters={
			"member": doc.member,
			"name": ("!=", doc.name),
			"assessment_date": ("<=", doc.assessment_date),
		},
		fields=["name", *ASSESSMENT_FIELDS[1:], "hip_cm", "chest_cm", "arm_cm", "thigh_cm"],
		order_by="assessment_date asc, creation asc",
		limit=1,
	)
	first = first[0] if first else None
	previous = (
		frappe.db.get_value(
			"Gym Body Assessment",
			doc.previous_assessment,
			[*ASSESSMENT_FIELDS[1:], "hip_cm", "chest_cm", "arm_cm", "thigh_cm"],
			as_dict=True,
		)
		if doc.previous_assessment
		else None
	)
	labels = [
		("weight_kg", _("Weight (kg)")),
		("body_fat_percent", _("Body Fat (%)")),
		("muscle_mass_kg", _("Muscle Mass (kg)")),
		("bmi", _("BMI")),
		("waist_cm", _("Waist (cm)")),
		("hip_cm", _("Hips (cm)")),
		("chest_cm", _("Chest (cm)")),
		("arm_cm", _("Arm (cm)")),
		("thigh_cm", _("Thigh (cm)")),
		("resting_heart_rate", _("Resting Heart Rate")),
		("pushups", _("Push-ups")),
		("plank_seconds", _("Plank (s)")),
	]
	rows = []
	for field, label in labels:
		current = doc.get(field)
		if not current and not (previous and previous.get(field)):
			continue
		rows.append(
			{
				"label": label,
				"first": first.get(field)
				if first and first.name != (doc.previous_assessment or "")
				else None,
				"previous": previous.get(field) if previous else None,
				"current": current,
				"change": calc.change(current, previous.get(field)) if previous else None,
			}
		)
	return rows


# ---------------------------------------------------------------------------------------------- trainers
def sync_trainer_user(doc):
	"""Give the trainer's login the Gym Trainer role."""
	if not doc.user or doc.user in ("Administrator", "Guest"):
		return
	user = frappe.get_doc("User", doc.user)
	if "Gym Trainer" not in [r.role for r in user.roles]:
		user.flags.ignore_permissions = True
		user.add_roles("Gym Trainer")


def expiring_certificates(within_days: int = 30) -> list[dict]:
	return frappe.db.sql(
		"""select c.name, c.parent as trainer, t.trainer_name, c.certification, c.valid_until
		from `tabGym Trainer Certification` c join `tabGym Trainer` t on t.name = c.parent
		where c.parenttype = 'Gym Trainer' and t.status != 'Left' and c.reminder_sent = 0
			and c.valid_until is not null and c.valid_until <= %s""",
		add_days(nowdate(), within_days),
		as_dict=True,
	)
