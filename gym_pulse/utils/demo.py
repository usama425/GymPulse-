"""Sample data: a two-branch gym with six weeks of history.

It goes through the same code as real use: memberships are priced, submitted, renewed, frozen and upgraded
by the membership engine, payments are allocated, sessions come from the weekly schedules and upcoming
bookings go through the booking rules (one class ends up full with a waitlist). Only the past is written
directly: old check-ins and the bookings of classes that have already happened.
"""

import random
from datetime import datetime, time, timedelta

import frappe
from frappe import _
from frappe.utils import add_days, getdate, nowdate

from gym_pulse.utils import calculations as calc
from gym_pulse.utils import classes, memberships, retention
from gym_pulse.utils.notify import notify

MAIN, RIVERSIDE = "Main Branch", "Riverside"
HISTORY_DAYS = 42

PEOPLE = [
	("Aisha", "Khan", "Female"),
	("Ben", "Carter", "Male"),
	("Chloe", "Martin", "Female"),
	("Daniel", "Okafor", "Male"),
	("Emma", "Rossi", "Female"),
	("Farid", "Rahimi", "Male"),
	("Grace", "Lee", "Female"),
	("Hassan", "Ali", "Male"),
	("Isla", "Murphy", "Female"),
	("Jack", "Wilson", "Male"),
	("Kenji", "Sato", "Male"),
	("Lena", "Fischer", "Female"),
	("Marco", "Bianchi", "Male"),
	("Nadia", "Haddad", "Female"),
	("Oliver", "Brown", "Male"),
	("Priya", "Sharma", "Female"),
	("Quinn", "Taylor", "Other"),
	("Rosa", "Garcia", "Female"),
	("Sam", "Nguyen", "Male"),
	("Tara", "Walsh", "Female"),
	("Umar", "Siddiqui", "Male"),
	("Valentina", "Lopez", "Female"),
	("Will", "Evans", "Male"),
	("Yara", "Mansour", "Female"),
	("Zoe", "Clarke", "Female"),
	("Adam", "Novak", "Male"),
	("Bella", "Costa", "Female"),
	("Chris", "Adeyemi", "Male"),
	("Dina", "Petrova", "Female"),
	("Ethan", "Park", "Male"),
]

# plan, days since it started, visit profile, payment ("paid", "part", "unpaid"), renewals before it
PROFILES = [
	("Annual Standard", 240, "regular", "paid", 0),
	("Annual Standard", 150, "regular", "paid", 0),
	("Annual Standard", 60, "declining", "paid", 0),
	("Annual Standard", 300, "casual", "paid", 0),
	("Annual Standard", 20, "regular", "paid", 0),
	("Monthly Standard", 26, "regular", "paid", 3),
	("Monthly Standard", 25, "declining", "paid", 2),
	("Monthly Standard", 12, "regular", "paid", 1),
	("Monthly Standard", 8, "casual", "part", 0),
	("Monthly Standard", 18, "absent", "unpaid", 1),
	("Monthly Standard", 3, "regular", "paid", 0),
	("Monthly Standard", 15, "regular", "paid", 4),
	("Monthly Standard", 22, "casual", "paid", 0),
	("Premium Monthly", 10, "regular", "paid", 2),
	("Premium Monthly", 27, "regular", "paid", 1),
	("Premium Monthly", 14, "casual", "paid", 0),
	("Premium Monthly", 5, "regular", "paid", 0),
	("Premium Monthly", 20, "declining", "unpaid", 0),
	("Off-Peak", 16, "regular", "paid", 1),
	("Off-Peak", 9, "casual", "paid", 0),
	("Off-Peak", 24, "absent", "paid", 0),
	("10-Visit Pack", 30, "casual", "paid", 0),
	("10-Visit Pack", 12, "regular", "paid", 0),
	("Monthly Standard", 70, "lost", "paid", 1),
	("Monthly Standard", 55, "lost", "paid", 0),
	("Premium Monthly", 45, "lost", "paid", 0),
	("Free Trial", 0, "new", "paid", 0),
	("Monthly Standard", 2, "regular", "paid", 0),
	(None, 0, "online", None, 0),
	(None, 0, "online", None, 0),
]

SCHEDULES = [
	# class, trainer, branch, studio, start, days, capacity
	("Spin Cycle", "Sofia Ramirez", MAIN, "Spin Room", "09:00", ("tuesday", "thursday", "saturday"), 20),
	("HIIT Blast", "Jordan Blake", MAIN, "Studio 1", "18:00", ("monday", "wednesday", "friday"), 18),
	("Power Yoga", "Maya Chen", MAIN, "Studio 1", "07:30", ("monday", "wednesday"), 20),
	("Body Pump", "Jordan Blake", MAIN, "Studio 1", "19:00", ("tuesday", "thursday"), 24),
	("Aqua Fit", "Sofia Ramirez", MAIN, "Pool Hall", "10:00", ("friday", "sunday"), 12),
	("Pilates Core", "Maya Chen", RIVERSIDE, "Riverside Studio", "10:00", ("tuesday", "thursday"), 16),
	("Zumba", "Sofia Ramirez", RIVERSIDE, "Riverside Studio", "11:00", ("saturday",), 18),
	("Boxing Fit", "Jordan Blake", RIVERSIDE, "Riverside Studio", "17:00", ("monday", "friday"), 16),
]

TRAINERS = [
	# name, specialities, availability rows, colour, pay
	(
		"Maya Chen",
		("Power Yoga", "Pilates Core"),
		[(d, "07:00", "13:00") for d in ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday")],
		"#16a34a",
		25,
	),
	(
		"Jordan Blake",
		("HIIT Blast", "Body Pump", "Boxing Fit"),
		[(d, "15:00", "21:00") for d in ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday")],
		"#dc2626",
		30,
	),
	(
		"Sofia Ramirez",
		("Spin Cycle", "Zumba", "Aqua Fit"),
		[(d, "08:00", "14:00") for d in ("Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")],
		"#2563eb",
		25,
	),
	(
		"Omar Haddad",
		(),
		[
			(d, f, t)
			for d in ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday")
			for f, t in (("06:00", "12:00"), ("16:00", "20:00"))
		],
		"#ea580c",
		0,
	),
]


def create_sample_gym():
	if frappe.db.count("Gym Member") or frappe.db.count("Gym Membership"):
		frappe.throw(_("Sample data can only be loaded into a gym without members."), title=_("Not Empty"))
	frappe.enqueue(
		"gym_pulse.utils.demo.build",
		queue="long",
		timeout=1800,
		enqueue_after_commit=True,
		now=bool(frappe.flags.in_test),
		notify_user=frappe.session.user,
	)
	return _(
		"The sample gym is being created in the background. You will get a notification when it is ready (about a minute)."
	)


def build(notify_user: str | None = None):
	frappe.flags.in_gym_demo = True
	try:
		summary = _build(random.Random(7), getdate(nowdate()))
		frappe.db.commit()
	except Exception:
		frappe.db.rollback()
		frappe.flags.in_gym_demo = False
		frappe.log_error(title="GymPulse: sample data failed")
		if notify_user:
			notify([notify_user], _("Sample data could not be created. See the Error Log."))
		raise
	frappe.flags.in_gym_demo = False
	if notify_user:
		notify(
			[notify_user],
			_(
				"Sample gym ready: {members} members, {sessions} class sessions, {check_ins} check-ins."
			).format(**summary),
			doctype="Gym Member",
		)
	return summary


def _build(rng: random.Random, today) -> dict:
	_setup()
	trainers = _trainers(today)
	_schedules(trainers)
	_promo_codes(today)
	members = _members(rng)
	plans_by_member = _memberships(rng, today, members)
	sessions_past = _past_classes(rng, today, members, plans_by_member)
	check_ins = _visits(rng, today, members, plans_by_member)
	created = classes.generate_sessions()["created"]
	_upcoming_bookings(rng, today, members)
	_coaching(rng, today, members, trainers)
	_closure(today)
	memberships.refresh_statuses(today)
	for member in members:
		memberships.update_member_summary(member)
	retention.update_churn_scores(today)
	return {"members": len(members), "sessions": sessions_past + created, "check_ins": check_ins}


# ---------------------------------------------------------------------------------------------- setup
def _setup():
	settings = frappe.get_single("GymPulse Settings")
	settings.update(
		{"gym_name": "Pulse Fitness Club", "phone": "+1 555 0100", "email": "hello@pulse.example"}
	)
	settings.flags.ignore_permissions = True
	settings.save()
	main = frappe.get_doc("Gym Branch", MAIN) if frappe.db.exists("Gym Branch", MAIN) else None
	if not main:
		frappe.throw(_("The default branch '{0}' is missing.").format(MAIN))
	if not frappe.db.exists("Gym Branch", RIVERSIDE):
		frappe.get_doc(
			{
				"doctype": "Gym Branch",
				"branch_name": RIVERSIDE,
				"branch_code": "RS",
				"city": "Riverside",
				"max_occupancy": 60,
				"opening_hours": [
					*[{"weekday": d, "opens": "06:30", "closes": "21:30"} for d in calc.WEEKDAYS[:5]],
					{"weekday": "Saturday", "opens": "08:00", "closes": "18:00"},
				],
			}
		).insert(ignore_permissions=True)
	for name, branch, capacity, zone in (
		("Studio 1", MAIN, 25, "Group Studio"),
		("Spin Room", MAIN, 20, "Group Studio"),
		("Pool Hall", MAIN, 15, "Swimming Pool"),
		("Riverside Studio", RIVERSIDE, 18, "Group Studio"),
	):
		if not frappe.db.exists("Gym Studio", name):
			frappe.get_doc(
				{
					"doctype": "Gym Studio",
					"studio_name": name,
					"branch": branch,
					"capacity": capacity,
					"zone": zone,
				}
			).insert(ignore_permissions=True)
	if frappe.db.get_value("Gym Membership Plan", "Off-Peak", "all_branches"):
		plan = frappe.get_doc("Gym Membership Plan", "Off-Peak")
		plan.all_branches = 0
		plan.set("branches", [{"branch": MAIN}])
		plan.save(ignore_permissions=True)


def _trainers(today) -> dict:
	names = {}
	for name, teaches, availability, colour, rate in TRAINERS:
		existing = frappe.db.get_value("Gym Trainer", {"trainer_name": name}, "name")
		if existing:
			names[name] = existing
			continue
		doc = frappe.get_doc(
			{
				"doctype": "Gym Trainer",
				"trainer_name": name,
				"status": "Active",
				"home_branch": MAIN,
				"color": colour,
				"bio": _("Certified coach with a passion for helping members reach their goals."),
				"specialities": [{"class_type": c} for c in teaches],
				"availability": [{"weekday": d, "from_time": f, "to_time": t} for d, f, t in availability],
				"certifications": [
					{
						"certification": "Level 3 Personal Trainer",
						"issued_by": "REPs",
						"valid_until": add_days(today, 700),
					},
					{
						"certification": "CPR and First Aid",
						"issued_by": "Red Cross",
						"valid_until": add_days(today, 20 if name == "Jordan Blake" else 300),
					},
				],
				"class_rate": rate,
				"pt_pay_type": "Percent of Session Value",
				"pt_pay_value": 50 if name == "Omar Haddad" else 40,
			}
		).insert(ignore_permissions=True)
		names[name] = doc.name
	return names


def _schedules(trainers: dict):
	for class_type, trainer, branch, studio, start, days, capacity in SCHEDULES:
		if frappe.db.exists(
			"Gym Class Schedule", {"class_type": class_type, "branch": branch, "start_time": start}
		):
			continue
		doc = frappe.get_doc(
			{
				"doctype": "Gym Class Schedule",
				"class_type": class_type,
				"trainer": trainers[trainer],
				"branch": branch,
				"studio": studio,
				"start_time": start,
				"capacity": capacity,
				"valid_from": add_days(nowdate(), -HISTORY_DAYS),
				"is_active": 0,  # sessions are created after the history is in place
				**{day: 1 for day in days},
			}
		)
		doc.insert(ignore_permissions=True)
		doc.db_set("is_active", 1)


def _promo_codes(today):
	for code, kind, value, extra in (
		(
			"SUMMER20",
			"Percent",
			20,
			{"description": "Summer offer: 20% off", "valid_until": add_days(today, 60)},
		),
		(
			"BRINGAFRIEND",
			"Amount",
			15,
			{"description": "Friend referral offer", "waive_joining_fee": 1, "new_members_only": 1},
		),
	):
		if not frappe.db.exists("Gym Promo Code", code):
			frappe.get_doc(
				{
					"doctype": "Gym Promo Code",
					"code": code,
					"discount_type": kind,
					"discount_value": value,
					**extra,
				}
			).insert(ignore_permissions=True)


# ---------------------------------------------------------------------------------------------- members
def _members(rng: random.Random) -> list[str]:
	names = []
	for index, (first, last, gender) in enumerate(PEOPLE):
		doc = frappe.get_doc(
			{
				"doctype": "Gym Member",
				"first_name": first,
				"last_name": last,
				"gender": gender,
				"date_of_birth": add_days(nowdate(), -rng.randint(18 * 365, 60 * 365)),
				"mobile": f"+1 555 {1000 + index:04d}",
				"email": f"{first.lower()}.{last.lower()}@example.com",
				"home_branch": RIVERSIDE if index % 4 == 3 else MAIN,
				"lead_source": rng.choice(["Walk-in", "Website", "Social Media", "Referral", "Corporate"]),
				"fitness_goal": rng.choice(
					["Weight Loss", "Muscle Gain", "General Fitness", "Endurance", "Strength"]
				),
				"experience_level": rng.choice(["Beginner", "Intermediate", "Advanced"]),
				"paper_waiver_signed": 1,
				"marketing_opt_in": 1,
				"emergency_contact_name": f"{rng.choice(['Alex', 'Sam', 'Jo', 'Robin'])} {last}",
				"emergency_contact_phone": f"+1 555 {9000 + index:04d}",
				"parq_joint_problem": 1 if index in (4, 17) else 0,
				"clearance_received": 1 if index == 4 else 0,
				"referred_by": names[0] if index == 27 else None,
			}
		)
		doc.insert(ignore_permissions=True)
		names.append(doc.name)
	return names


def _pay(membership, amount, day, mode="Card"):
	doc = frappe.get_doc(
		{
			"doctype": "Gym Payment",
			"member": membership.member,
			"posting_date": day,
			"payment_mode": mode,
			"reference_no": "DEMO" if mode != "Cash" else None,
			"paid_amount": calc.money(amount),
			"allocations": [
				{
					"reference_doctype": membership.doctype,
					"reference_name": membership.name,
					"allocated_amount": calc.money(amount),
				}
			],
		}
	)
	doc.insert(ignore_permissions=True)
	doc.submit()


def _membership(member, plan, start, **extra):
	doc = frappe.get_doc(
		{
			"doctype": "Gym Membership",
			"member": member,
			"plan": plan,
			"start_date": start,
			"branch": MAIN,
			**extra,
		}
	)
	doc.flags.system_pricing = True
	doc.insert(ignore_permissions=True)
	doc.submit()
	return doc


def _memberships(rng: random.Random, today, members: list[str]) -> dict:
	"""Builds each member's history; returns {member: [(start, end, plan, membership), ...]}."""
	for index, (member, (plan, days_ago, profile, payment, renewals)) in enumerate(
		zip(members, PROFILES, strict=True)
	):
		if profile == "online":
			doc = frappe.get_doc(
				{
					"doctype": "Gym Membership",
					"member": member,
					"plan": "Monthly Standard",
					"start_date": today,
					"source": "Online",
					"branch": MAIN,
				}
			)
			doc.flags.system_pricing = True
			doc.insert(ignore_permissions=True)
			continue
		first_start = getdate(add_days(today, -days_ago))
		for _i in range(renewals):
			first_start = calc.add_months(first_start, -1)
		chain = [
			_membership(
				member,
				plan,
				first_start,
				promo_code="SUMMER20" if index == 12 else None,
				auto_renew=1 if index in (5, 14) else 0,
			)
		]
		for _i in range(renewals):
			previous = chain[-1]
			chain.append(
				memberships.make_renewal(
					previous.name, start_date=add_days(previous.end_date, 1), submit=True
				)
			)
		for position, doc in enumerate(chain):
			if doc.grand_total <= 0:
				continue
			mode = rng.choice(["Card", "Cash", "Card", "Bank Transfer"])
			if position < len(chain) - 1 or payment == "paid":
				_pay(doc, doc.grand_total, doc.start_date, mode)
			elif payment == "part":
				_pay(doc, calc.money(doc.grand_total / 2), doc.start_date, "Cash")
	_special_cases(today, members)
	return {
		member: [
			(getdate(m.start_date), getdate(m.end_date), m.plan, m.name)
			for m in frappe.get_all(
				"Gym Membership",
				filters={"member": member, "docstatus": 1},
				fields=["name", "start_date", "end_date", "plan"],
				order_by="start_date asc",
			)
		]
		for member in members
	}


def _special_cases(today, members: list[str]):
	# 14: frozen right now (started three days ago, back in ten days)
	premium = memberships.running_membership(members[14])
	if premium:
		frappe.get_doc(
			{
				"doctype": "Gym Membership Freeze",
				"member": members[14],
				"membership": premium.name,
				"from_date": add_days(today, -3),
				"to_date": add_days(today, 10),
				"reason": "Travel",
				"details": "Work trip abroad",
			}
		).insert(ignore_permissions=True).submit()
	# 1: a freeze booked for next month
	annual = memberships.running_membership(members[1])
	if annual:
		frappe.get_doc(
			{
				"doctype": "Gym Membership Freeze",
				"member": members[1],
				"membership": annual.name,
				"from_date": add_days(today, 21),
				"to_date": add_days(today, 34),
				"reason": "Medical",
				"details": "Knee surgery recovery",
			}
		).insert(ignore_permissions=True).submit()
	# 7: upgrades to Premium today (credit for the unused days)
	standard = memberships.running_membership(members[7])
	if standard:
		new = memberships.change_plan(standard.name, "Premium Monthly")
		if new.grand_total > 0:
			_pay(new, new.grand_total, today)
	# 12: renewed ahead of time (a scheduled renewal)
	soon = memberships.running_membership(members[12])
	if soon:
		renewal = memberships.make_renewal(soon.name, submit=True)
		_pay(renewal, renewal.grand_total, today, "Card")


# ---------------------------------------------------------------------------------------------- history
def _covering(rows, day):
	for start, end, plan, name in rows:
		if start <= day <= end:
			return plan, name
	return None, None


def _past_classes(rng: random.Random, today, members, plans_by_member) -> int:
	count = 0
	schedules = frappe.get_all("Gym Class Schedule", fields=["*"])
	for offset in range(14, 0, -1):
		day = add_days(today, -offset)
		weekday = calc.WEEKDAY_FIELDS[getdate(day).weekday()]
		for schedule in schedules:
			if not schedule.get(weekday):
				continue
			session = frappe.get_doc(
				{
					"doctype": "Gym Class Session",
					"class_type": schedule.class_type,
					"trainer": schedule.trainer,
					"branch": schedule.branch,
					"studio": schedule.studio,
					"session_date": day,
					"start_time": schedule.start_time,
					"duration": schedule.duration,
					"capacity": schedule.capacity,
					"schedule": schedule.name,
					"status": "Completed",
				}
			)
			session.flags.from_schedule = True
			session.insert(ignore_permissions=True)
			count += 1
			eligible = []
			for member in members:
				plan, _membership_name = _covering(plans_by_member.get(member, []), getdate(day))
				if not plan:
					continue
				info = memberships.plan_dict(plan)
				if classes.class_allowed(info, schedule.class_type) and calc.branch_allowed(
					info, schedule.branch
				):
					eligible.append(member)
			rng.shuffle(eligible)
			for member in eligible[: rng.randint(int(schedule.capacity * 0.3), int(schedule.capacity * 0.8))]:
				booking = frappe.get_doc(
					{
						"doctype": "Gym Class Booking",
						"session": session.name,
						"member": member,
						"status": rng.choices(["Attended", "No Show", "Late Cancel"], weights=[82, 11, 7])[0],
					}
				)
				booking.flags.import_history = True
				booking.insert(ignore_permissions=True)
			classes.update_counts(session.name)
	return count


VISIT_TIMES = [(6, 30, 2.0), (7, 15, 1.5), (12, 15, 1.0), (17, 30, 2.5), (18, 30, 3.0), (19, 30, 2.0)]


def _visits(rng: random.Random, today, members, plans_by_member) -> int:
	count = 0
	for index, member in enumerate(members):
		profile = PROFILES[index][2]
		if profile in ("online", "new"):
			continue
		rows = plans_by_member.get(member, [])
		branch = frappe.db.get_value("Gym Member", member, "home_branch") or MAIN
		for offset in range(HISTORY_DAYS, 0, -1):
			day = getdate(add_days(today, -offset))
			plan, membership = _covering(rows, day)
			if not plan or (index == 14 and offset <= 3):  # member 14 is frozen since three days ago
				continue
			weekly = {
				"regular": 3.2,
				"casual": 1.2,
				"declining": 3.0 if offset > 21 else 0.4,
				"absent": 2.0 if offset > 25 else 0,
				"lost": 2.5,
			}[profile]
			if rng.random() > weekly / 7:
				continue
			info = memberships.plan_dict(plan)
			if info["access_from"]:
				at = datetime.combine(day, time(rng.randint(10, 14), rng.choice([0, 15, 30, 45])))
			elif day.weekday() >= 5:
				at = datetime.combine(day, time(rng.randint(9, 12), rng.choice([0, 20, 40])))
			else:
				hour, minute, _weight = rng.choices(VISIT_TIMES, weights=[w for _h, _m, w in VISIT_TIMES])[0]
				at = datetime.combine(day, time(hour, minute)) + timedelta(minutes=rng.randint(-25, 25))
			where = branch if calc.branch_allowed(info, branch) else MAIN
			if day.weekday() == 6 and where == RIVERSIDE:
				where = MAIN  # Riverside is closed on Sundays
			doc = frappe.get_doc(
				{
					"doctype": "Gym Check In",
					"member": member,
					"branch": where,
					"check_in_time": at,
					"check_out_time": at + timedelta(minutes=rng.randint(40, 105)),
					"method": rng.choice(["Kiosk Scan", "Kiosk Scan", "Door QR", "Front Desk"]),
				}
			)
			doc.flags.decided = {
				"decision": {
					"allowed": True,
					"counts_visit": info["plan_type"] == "Visit Pack",
					"message": "Welcome!",
					"args": (),
				},
				"membership": {"name": membership, "plan": plan},
			}
			doc.insert(ignore_permissions=True)
			count += 1
	# a lapsed member tries to come back without renewing
	lapsed = members[23]
	at = datetime.combine(getdate(add_days(today, -2)), time(18, 5))
	refused = frappe.get_doc(
		{
			"doctype": "Gym Check In",
			"member": lapsed,
			"branch": MAIN,
			"check_in_time": at,
			"method": "Kiosk Scan",
		}
	)
	refused.flags.decided = {
		"decision": {
			"allowed": False,
			"counts_visit": False,
			"message": "The membership ended on {0}.",
			"args": (plans_by_member[lapsed][-1][1],),
		},
		"membership": {"name": plans_by_member[lapsed][-1][3], "plan": plans_by_member[lapsed][-1][2]},
	}
	refused.insert(ignore_permissions=True)
	return count + 1


def _upcoming_bookings(rng: random.Random, today, members):
	sessions = frappe.get_all(
		"Gym Class Session",
		filters={
			"status": "Scheduled",
			"session_date": ("between", (add_days(today, 1), add_days(today, 7))),
		},
		fields=["name", "class_type", "capacity"],
		order_by="starts_at asc",
	)
	popular = next((s for s in sessions if s.class_type == "HIIT Blast"), None)
	if popular:
		# a small class that fills up, so the waitlist shows
		frappe.db.set_value("Gym Class Session", popular.name, {"capacity": 10, "spots_left": 10})
		popular.capacity = 10
	for session in sessions:
		wanted = (
			session.capacity + 2
			if popular and session.name == popular.name
			else rng.randint(2, max(3, session.capacity // 2))
		)
		pool = members[:]
		rng.shuffle(pool)
		booked = 0
		for member in pool:
			if booked >= wanted:
				break
			frappe.db.savepoint("gym_demo_booking")
			try:
				classes.book(session.name, member, source="Front Desk")
				booked += 1
			except frappe.ValidationError:
				frappe.db.rollback(save_point="gym_demo_booking")
				frappe.clear_messages()


def _coaching(rng: random.Random, today, members, trainers):
	omar, maya = trainers["Omar Haddad"], trainers["Maya Chen"]
	for member, trainer, package, start_offset, slot in (
		(members[0], omar, "Personal Training - 10 Sessions", 35, "07:00"),
		(members[13], maya, "Personal Training - 5 Sessions", 20, "11:30"),
	):
		sub = frappe.get_doc(
			{
				"doctype": "Gym PT Subscription",
				"member": member,
				"package": package,
				"trainer": trainer,
				"start_date": add_days(today, -start_offset),
			}
		)
		sub.insert(ignore_permissions=True)
		sub.submit()
		_pay(sub, sub.grand_total, sub.start_date)
		day, done = getdate(add_days(today, -start_offset + 1)), 0
		while day < getdate(today) and done < sub.sessions_total - 2:
			if day.weekday() in (0, 2, 4):
				status = "No Show" if done == 3 else "Completed"
				frappe.get_doc(
					{
						"doctype": "Gym PT Session",
						"member": member,
						"trainer": trainer,
						"subscription": sub.name,
						"session_date": day,
						"start_time": slot,
						"duration": 60,
						"branch": MAIN,
						"status": status,
						"focus": rng.choice(["Strength", "Technique", "Weight Loss", "Mobility"]),
						"session_notes": "Good form on the main lifts; add 2.5 kg next time."
						if status == "Completed"
						else "",
					}
				).insert(ignore_permissions=True)
				done += 1
			day += timedelta(days=1)
		upcoming, day = 0, getdate(add_days(today, 1))
		while upcoming < 2:
			if day.weekday() in (0, 2, 4):
				frappe.get_doc(
					{
						"doctype": "Gym PT Session",
						"member": member,
						"trainer": trainer,
						"subscription": sub.name,
						"session_date": day,
						"start_time": slot,
						"duration": 60,
						"branch": MAIN,
						"focus": "Strength",
					}
				).insert(ignore_permissions=True)
				upcoming += 1
			day += timedelta(days=1)
	# assessments every month for a few members, showing progress
	for member, start_weight, fat in (
		(members[0], 92.0, 28.0),
		(members[2], 68.0, 31.0),
		(members[5], 81.5, 22.0),
		(members[13], 74.0, 26.5),
	):
		for step, offset in enumerate((60, 30, 1)):
			frappe.get_doc(
				{
					"doctype": "Gym Body Assessment",
					"member": member,
					"trainer": omar if step % 2 == 0 else maya,
					"assessment_date": add_days(today, -offset),
					"height_cm": 178 if member != members[2] else 165,
					"weight_kg": round(start_weight - step * rng.uniform(1.2, 2.4), 1),
					"body_fat_percent": round(fat - step * rng.uniform(0.8, 1.6), 1),
					"muscle_mass_kg": round(start_weight * 0.42 + step * 0.4, 1),
					"waist_cm": round(96 - step * 2.5 if member != members[2] else 80 - step * 2, 1),
					"hip_cm": 102 if member != members[2] else 98,
					"resting_heart_rate": 72 - step * 3,
					"systolic_bp": 128 - step * 3,
					"diastolic_bp": 84 - step * 2,
					"pushups": 18 + step * 6,
					"plank_seconds": 60 + step * 25,
					"trainer_notes": "Great progress: keep the protein intake up and sleep 7+ hours.",
				}
			).insert(ignore_permissions=True)
	exercises = frappe.get_all("Gym Exercise", pluck="name")
	for member in (members[0], members[5], members[13]):
		frappe.get_doc(
			{
				"doctype": "Gym Workout Plan",
				"plan_title": "Strength Foundations",
				"member": member,
				"trainer": omar,
				"goal": "Strength",
				"status": "Active",
				"start_date": add_days(today, -14),
				"weeks": 6,
				"notes": "Warm up for 10 minutes first. Rest 90 seconds between heavy sets.",
				"exercises": [
					{
						"day": f"Day {d}",
						"exercise": exercise,
						"sets": 3 if d < 3 else 4,
						"reps": "8-10",
						"load": "Moderate",
						"rest_seconds": 90,
					}
					for d in (1, 2, 3)
					for exercise in rng.sample(exercises, 4)
				],
			}
		).insert(ignore_permissions=True)


def _closure(today):
	frappe.get_doc(
		{
			"doctype": "Gym Closure",
			"branch": RIVERSIDE,
			"reason": "Floor refurbishment",
			"from_date": add_days(today, 40),
			"to_date": add_days(today, 41),
		}
	).insert(ignore_permissions=True)
