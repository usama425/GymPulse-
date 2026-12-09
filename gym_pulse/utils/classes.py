"""Class timetable and bookings.

Weekly Class Schedules create the dated Class Sessions a couple of weeks ahead. Booking a session locks
its row (``SELECT ... FOR UPDATE``) so two people cannot take the last place at the same moment; when the
class is full the booking joins the waitlist, and the first person on it moves up when someone cancels in
time. Late cancellations and no-shows count as strikes: too many and online booking pauses for a while.
"""

from datetime import timedelta

import frappe
from frappe import _
from frappe.utils import add_days, add_to_date, cint, get_datetime, getdate, now_datetime, nowdate

from gym_pulse.utils import calculations as calc
from gym_pulse.utils.memberships import freeze_windows, plan_dict
from gym_pulse.utils.messages import render, throw_problems
from gym_pulse.utils.notify import class_changed, notify_managers
from gym_pulse.utils.permissions import is_manager
from gym_pulse.utils.settings import get_settings, setting

SESSION, BOOKING, SCHEDULE = "Gym Class Session", "Gym Class Booking", "Gym Class Schedule"
ACTIVE_BOOKING = ("Booked", "Waitlisted")


# ---------------------------------------------------------------------------------------------- sessions
def session_times(doc):
	doc.end_time = calc.add_minutes(doc.start_time, doc.duration)
	doc.starts_at = calc.combine(doc.session_date, doc.start_time)
	doc.ends_at = doc.starts_at + timedelta(minutes=cint(doc.duration))
	doc.title = "{0} {1} {2}".format(
		doc.class_type, getdate(doc.session_date).strftime("%d %b"), calc.short_time(doc.start_time)
	)


def validate_session(doc):
	if not 5 <= cint(doc.duration) <= 600:
		frappe.throw(_("A class lasts between 5 and 600 minutes."))
	if cint(doc.capacity) <= 0:
		frappe.throw(_("Capacity must be at least 1."))
	session_times(doc)
	if doc.ends_at.date() != getdate(doc.session_date):
		frappe.throw(_("A class must end on the day it starts."))
	studio = frappe.get_cached_doc("Gym Studio", doc.studio)
	if studio.branch != doc.branch:
		frappe.throw(_("Studio {0} is at {1}, not {2}.").format(doc.studio, studio.branch, doc.branch))
	if cint(studio.capacity) and cint(doc.capacity) > cint(studio.capacity):
		frappe.throw(_("{0} holds {1} people at most.").format(doc.studio, studio.capacity))
	if not doc.is_new():
		before = doc.get_doc_before_save()
		if before and before.status != doc.status and not doc.flags.status_change:
			frappe.throw(_("Use the buttons to complete or cancel a class."))
		held = frappe.db.count(BOOKING, {"session": doc.name, "status": ("in", calc.HOLDS_A_PLACE)})
		if cint(doc.capacity) < held:
			frappe.throw(_("{0} people are already booked: capacity cannot go below that.").format(held))
	if doc.status != "Cancelled":
		clash = studio_or_trainer_clash(doc.studio, doc.trainer, doc.starts_at, doc.ends_at, doc.name)
		if clash:
			frappe.throw(clash, title=_("Timetable Clash"))
	doc.substitute = int(
		bool(doc.schedule) and frappe.db.get_value(SCHEDULE, doc.schedule, "trainer") != doc.trainer
	)
	if doc.is_new() and not doc.flags.from_schedule and closure_on(doc.branch, doc.session_date):
		frappe.msgprint(
			_("{0} is closed on {1}: {2}").format(
				doc.branch, frappe.format(doc.session_date, "Date"), closure_on(doc.branch, doc.session_date)
			),
			indicator="orange",
			alert=True,
		)


def studio_or_trainer_clash(studio, trainer, starts_at, ends_at, exclude=None, pt_exclude=None) -> str | None:
	exclude = exclude or ""
	row = frappe.db.sql(
		"""select name, title, studio, trainer_name from `tabGym Class Session`
		where status != 'Cancelled' and name != %(exclude)s and (studio = %(studio)s or trainer = %(trainer)s)
			and starts_at < %(ends)s and ends_at > %(starts)s
		limit 1""",
		{
			"exclude": exclude,
			"studio": studio or "",
			"trainer": trainer,
			"starts": starts_at,
			"ends": ends_at,
		},
		as_dict=True,
	)
	if row:
		row = row[0]
		if studio and row.studio == studio:
			return _("{0} is already used by {1}.").format(studio, row.title)
		return _("{0} already teaches {1} at that time.").format(row.trainer_name, row.title)
	pt = frappe.db.sql(
		"""select name, member_name from `tabGym PT Session`
		where trainer = %(trainer)s and status in ('Scheduled', 'Completed') and name != %(exclude)s
			and starts_at < %(ends)s and ends_at > %(starts)s
		limit 1""",
		{"trainer": trainer, "exclude": pt_exclude or "", "starts": starts_at, "ends": ends_at},
		as_dict=True,
	)
	if pt:
		return _("The trainer has a personal training session with {0} at that time.").format(
			pt[0].member_name
		)
	return None


def closure_on(branch, day) -> str | None:
	row = frappe.db.sql(
		"""select reason from `tabGym Closure`
		where docstatus = 1 and from_date <= %(day)s and to_date >= %(day)s
			and (coalesce(branch, '') = '' or branch = %(branch)s)
		limit 1""",
		{"day": getdate(day), "branch": branch},
	)
	return row[0][0] if row else None


def closed_days(branch, start, end) -> set:
	days = set()
	for row in frappe.db.sql(
		"""select from_date, to_date from `tabGym Closure`
		where docstatus = 1 and from_date <= %(end)s and to_date >= %(start)s
			and (coalesce(branch, '') = '' or branch = %(branch)s)""",
		{"start": start, "end": end, "branch": branch},
		as_dict=True,
	):
		day = max(getdate(row.from_date), getdate(start))
		while day <= min(getdate(row.to_date), getdate(end)):
			days.add(day)
			day = add_days(day, 1)
	return {getdate(d) for d in days}


def update_counts(session: str):
	counts = dict(
		frappe.db.sql(
			"select status, count(*) from `tabGym Class Booking` where session = %s group by status", session
		)
	)
	held = sum(cint(counts.get(status)) for status in calc.HOLDS_A_PLACE)
	capacity = cint(frappe.db.get_value(SESSION, session, "capacity"))
	frappe.db.set_value(
		SESSION,
		session,
		{
			"booked_count": held,
			"waitlist_count": cint(counts.get("Waitlisted")),
			"attended_count": cint(counts.get("Attended")),
			"no_show_count": cint(counts.get("No Show")),
			"spots_left": max(capacity - held, 0),
		},
		update_modified=False,
	)


def lock_session(session: str):
	frappe.db.sql("select name from `tabGym Class Session` where name = %s for update", session)


def set_session_status(session: str, status: str, reason: str | None = None):
	values = {"status": status}
	if reason is not None:
		values["cancellation_reason"] = reason
	frappe.db.set_value(SESSION, session, values)


# ---------------------------------------------------------------------------------------------- booking rules
def class_allowed(plan: dict, class_type: str) -> bool:
	access = plan.get("class_access") or "All Classes"
	if access == "No Classes":
		return False
	if access == "Selected Classes":
		return class_type in (plan.get("class_types") or [])
	return True


def membership_on(member: str, day):
	names = frappe.get_all(
		"Gym Membership",
		filters={
			"member": member,
			"docstatus": 1,
			"status": ("in", calc.OPEN_MEMBERSHIP_STATUSES),
			"start_date": ("<=", getdate(day)),
			"end_date": (">=", getdate(day)),
		},
		pluck="name",
		order_by="start_date asc",
	)
	return frappe.get_doc("Gym Membership", names[0]) if names else None


def member_strikes(member: str, since) -> list:
	statuses = ["No Show"] + (["Late Cancel"] if cint(setting("late_cancel_counts_as_no_show")) else [])
	return frappe.get_all(
		BOOKING,
		filters={"member": member, "status": ("in", statuses), "session_date": (">=", getdate(since))},
		pluck="session_date",
	)


def booking_ban(member: str, today=None):
	settings = get_settings()
	today = getdate(today or nowdate())
	window = cint(settings.no_show_window_days)
	return calc.booking_ban_until(
		member_strikes(member, add_days(today, -window)),
		today,
		cint(settings.no_show_limit),
		window,
		cint(settings.booking_ban_days),
	)


def rule_problems(member: str, session, staff: bool, exclude: str | None = None, promotion: bool = False):
	"""Everything except capacity. Returns (problems, membership)."""
	settings = get_settings()
	now = now_datetime()
	problems = []
	if session.status != "Scheduled":
		problems.append(("NOT_OPEN", "This class is {0}.", (_(session.status),)))
	if not promotion:
		window = calc.booking_window_problem(
			session.starts_at,
			now,
			cint(settings.booking_window_days),
			cint(settings.booking_closes_minutes),
			staff,
		)
		if window:
			problems.append(window)
	values = frappe.db.get_value("Gym Member", member, ["blocked", "block_reason"], as_dict=True)
	if values and values.blocked:
		problems.append(("BLOCKED", "Access blocked: {0}", (values.block_reason or "",)))
	membership = membership_on(member, session.session_date)
	if not membership:
		problems.append(("NO_MEMBERSHIP", "No membership covers {0}.", (getdate(session.session_date),)))
	else:
		plan = plan_dict(membership.plan)
		if calc.is_frozen_on(session.session_date, freeze_windows(membership.name)):
			problems.append(("FROZEN", "The membership is frozen on {0}.", (getdate(session.session_date),)))
		if not class_allowed(plan, session.class_type):
			problems.append(
				("PLAN", "The {0} plan does not include {1}.", (plan["name"], session.class_type))
			)
		if not calc.branch_allowed(plan, session.branch):
			problems.append(("BRANCH", "The plan is not valid at {0}.", (session.branch,)))
		limit = plan["classes_per_month"]
		if limit:
			first, last = calc.month_bounds(session.session_date)
			used = frappe.db.count(
				BOOKING,
				{
					"member": member,
					"status": ("in", calc.USES_A_CLASS),
					"session_date": ("between", (first, last)),
					"name": ("!=", exclude or ""),
				},
			)
			if used >= limit:
				problems.append(
					(
						"MONTHLY_LIMIT",
						"The plan includes {0} classes a month and all are used for {1}.",
						(limit, first.strftime("%B")),
					)
				)
	if not promotion and frappe.db.exists(
		BOOKING,
		{"session": session.name, "member": member, "status": ("in", ("Booked", "Waitlisted", "Attended"))},
	):
		problems.append(("DUPLICATE", "Already booked on this class.", ()))
	clash = frappe.db.sql(
		"""select s.title from `tabGym Class Booking` b join `tabGym Class Session` s on s.name = b.session
		where b.member = %(member)s and b.status = 'Booked' and b.name != %(exclude)s and s.name != %(session)s
			and s.starts_at < %(ends)s and s.ends_at > %(starts)s
		limit 1""",
		{
			"member": member,
			"exclude": exclude or "",
			"session": session.name,
			"starts": session.starts_at,
			"ends": session.ends_at,
		},
	)
	if clash:
		problems.append(("CLASH", "Already booked on {0} at the same time.", (clash[0][0],)))
	if not staff and not promotion:
		limit = cint(settings.max_open_bookings)
		if limit:
			upcoming = frappe.db.sql(
				"""select count(*) from `tabGym Class Booking` b join `tabGym Class Session` s on s.name = b.session
				where b.member = %s and b.status in ('Booked', 'Waitlisted') and s.starts_at > %s""",
				(member, now),
			)[0][0]
			if upcoming >= limit:
				problems.append(("TOO_MANY", "Members can hold {0} upcoming bookings at a time.", (limit,)))
		ban = booking_ban(member)
		if ban:
			problems.append(("BANNED", "Booking is paused until {0} after repeated no-shows.", (ban,)))
	return problems, membership


def prepare_booking(doc):
	"""Rules and capacity for a new Gym Class Booking, whoever creates it (desk, website, trainer)."""
	from gym_pulse.utils.permissions import has_any

	staff = doc.source != "Website" and has_any("Gym Front Desk", "Gym Trainer")
	lock_session(doc.session)
	session = frappe.get_doc(SESSION, doc.session)
	if doc.flags.import_history and frappe.flags.in_gym_demo:
		# sample data only: past classes are booked with their final status
		membership = membership_on(doc.member, session.session_date)
		doc.membership = membership.name if membership else None
		doc.status = doc.status or "Attended"
		doc.booked_on = doc.booked_on or add_to_date(session.starts_at, days=-2)
		return
	problems, membership = rule_problems(doc.member, session, staff, exclude=doc.name)
	throw_problems(problems, title=_("Cannot Book"))
	settings = get_settings()
	held = frappe.db.count(BOOKING, {"session": session.name, "status": ("in", calc.HOLDS_A_PLACE)})
	waiting = frappe.db.count(BOOKING, {"session": session.name, "status": "Waitlisted"})
	outcome = calc.booking_outcome(
		held, session.capacity, waiting, cint(settings.enable_waitlist), cint(settings.waitlist_size)
	)
	if not outcome:
		frappe.throw(_("{0} is full.").format(session.title), title=_("Class Full"))
	doc.status = outcome
	doc.waitlist_position = waiting + 1 if outcome == "Waitlisted" else 0
	doc.membership = membership.name
	doc.booked_on = now_datetime()


def after_booking(doc):
	update_counts(doc.session)
	class_changed(doc.session)
	from gym_pulse.utils import emails

	emails.send_booking_email(doc, "waitlisted" if doc.status == "Waitlisted" else "booked")


def set_status(doc, status: str, **values):
	doc.status = status
	doc.update(values)
	doc.flags.status_change = True
	doc.flags.ignore_permissions = True
	doc.save()


def book(session: str, member: str, source: str = "Front Desk"):
	doc = frappe.new_doc(BOOKING)
	doc.update({"session": session, "member": member, "source": source})
	doc.insert(ignore_permissions=source == "Website")
	return doc


def cancel_booking(name: str, staff: bool = False, note: str | None = None, waive: bool = False, member=None):
	doc = frappe.get_doc(BOOKING, name)
	if member and doc.member != member:
		frappe.throw(_("This is not your booking."), frappe.PermissionError)
	if doc.status not in ACTIVE_BOOKING:
		frappe.throw(
			_("Only booked or waitlisted places can be cancelled (this one is {0}).").format(_(doc.status))
		)
	lock_session(doc.session)
	session = frappe.get_doc(SESSION, doc.session)
	now = now_datetime()
	was_booked = doc.status == "Booked"
	if not was_booked or session.status == "Cancelled":
		outcome = "Cancelled"
	else:
		outcome = calc.cancellation_outcome(session.starts_at, now, cint(setting("cancel_cutoff_hours")))
		if not outcome:
			frappe.throw(_("The class has started: mark the member as attended or as a no-show instead."))
		if outcome == "Late Cancel" and staff and waive:
			outcome = "Cancelled"
	set_status(doc, outcome, cancelled_on=now, cancellation_note=(note or "")[:140], waitlist_position=0)
	reorder_waitlist(session.name)
	if was_booked and session.status == "Scheduled":
		promote_waitlist(session)
	update_counts(session.name)
	class_changed(session.name)
	if staff and note and not member:
		from gym_pulse.utils import emails

		emails.send_booking_email(doc, "cancelled", note=note)
	return doc


def reorder_waitlist(session: str):
	for position, name in enumerate(
		frappe.get_all(
			BOOKING,
			filters={"session": session, "status": "Waitlisted"},
			order_by="waitlist_position asc, booked_on asc",
			pluck="name",
		),
		start=1,
	):
		frappe.db.set_value(BOOKING, name, "waitlist_position", position, update_modified=False)


def promote_waitlist(session) -> list[str]:
	"""Move people up from the waitlist while there is room (and it is not too close to the class)."""
	settings = get_settings()
	now = now_datetime()
	if not cint(settings.enable_waitlist) or not calc.can_promote_waitlist(
		session.starts_at, now, cint(settings.waitlist_cutoff_minutes)
	):
		return []
	from gym_pulse.utils import emails

	promoted = []
	while frappe.db.count(BOOKING, {"session": session.name, "status": ("in", calc.HOLDS_A_PLACE)}) < cint(
		session.capacity
	):
		names = frappe.get_all(
			BOOKING,
			filters={"session": session.name, "status": "Waitlisted"},
			order_by="waitlist_position asc, booked_on asc",
			pluck="name",
			limit=1,
		)
		if not names:
			break
		doc = frappe.get_doc(BOOKING, names[0])
		problems, membership = rule_problems(doc.member, session, True, exclude=doc.name, promotion=True)
		if problems:
			set_status(
				doc,
				"Cancelled",
				cancelled_on=now,
				waitlist_position=0,
				cancellation_note=_("Could not move up: {0}").format(render(problems[0][1], problems[0][2]))[
					:140
				],
			)
			continue
		set_status(doc, "Booked", promoted_on=now, waitlist_position=0, membership=membership.name)
		emails.send_booking_email(doc, "promoted")
		promoted.append(doc.name)
	reorder_waitlist(session.name)
	return promoted


def set_attendance(name: str, status: str):
	if status not in ("Attended", "No Show"):
		frappe.throw(_("Mark a booking as Attended or No Show."))
	doc = frappe.get_doc(BOOKING, name)
	if doc.status not in ("Booked", "Attended", "No Show"):
		frappe.throw(_("Only booked places can be marked (this one is {0}).").format(_(doc.status)))
	starts_at = get_datetime(frappe.db.get_value(SESSION, doc.session, "starts_at"))
	if now_datetime() < starts_at - timedelta(hours=1):
		frappe.throw(_("Attendance can be taken from an hour before the class."))
	set_status(doc, status, attended_on=now_datetime() if status == "Attended" else None)
	update_counts(doc.session)
	class_changed(doc.session)
	return doc


def match_attendance(check_in) -> str | None:
	"""A member who checks in shortly before (or just after the start of) a booked class has attended it."""
	minutes = cint(setting("match_class_minutes", 30))
	if not minutes:
		return None
	at = get_datetime(check_in.check_in_time)
	row = frappe.db.sql(
		"""select b.name, b.session from `tabGym Class Booking` b join `tabGym Class Session` s on s.name = b.session
		where b.member = %(member)s and b.status = 'Booked' and s.branch = %(branch)s and s.status = 'Scheduled'
			and s.starts_at between %(earliest)s and %(latest)s
		order by s.starts_at limit 1""",
		{
			"member": check_in.member,
			"branch": check_in.branch,
			"earliest": at - timedelta(minutes=15),
			"latest": at + timedelta(minutes=minutes),
		},
		as_dict=True,
	)
	if not row:
		return None
	doc = frappe.get_doc(BOOKING, row[0].name)
	set_status(doc, "Attended", attended_on=at, check_in=check_in.name)
	check_in.db_set("class_booking", doc.name, update_modified=False)
	update_counts(row[0].session)
	class_changed(row[0].session)
	return doc.name


def cancel_member_bookings(member: str, from_date=None, to_date=None, membership=None, note=None) -> int:
	"""Cancel a member's upcoming bookings (freeze, termination, cancelled membership), free of charge."""
	conditions, values = (
		["b.member = %(member)s", "b.status in ('Booked', 'Waitlisted')", "s.starts_at > %(now)s"],
		{
			"member": member,
			"now": now_datetime(),
		},
	)
	if from_date:
		conditions.append("s.session_date >= %(from_date)s")
		values["from_date"] = getdate(from_date)
	if to_date:
		conditions.append("s.session_date <= %(to_date)s")
		values["to_date"] = getdate(to_date)
	if membership:
		conditions.append("b.membership = %(membership)s")
		values["membership"] = membership
	names = [
		r[0]
		for r in frappe.db.sql(
			"select b.name from `tabGym Class Booking` b join `tabGym Class Session` s on s.name = b.session where "
			+ " and ".join(conditions),
			values,
		)
	]
	for name in names:
		cancel_booking(name, staff=True, waive=True, note=note)
	return len(names)


# ---------------------------------------------------------------------------------------------- session actions
def complete_session(name: str, auto: bool = False):
	session = frappe.get_doc(SESSION, name)
	if session.status != "Scheduled":
		return session
	now = now_datetime()
	if not auto and now < get_datetime(session.starts_at):
		frappe.throw(_("The class has not started yet."))
	no_show = cint(setting("auto_no_show"))
	for booking in frappe.get_all(
		BOOKING, filters={"session": name, "status": ("in", ACTIVE_BOOKING)}, fields=["name", "status"]
	):
		doc = frappe.get_doc(BOOKING, booking.name)
		if booking.status == "Waitlisted":
			set_status(
				doc,
				"Cancelled",
				cancelled_on=now,
				waitlist_position=0,
				cancellation_note=_("The class has finished"),
			)
		elif no_show:
			set_status(doc, "No Show")
	set_session_status(name, "Completed")
	update_counts(name)
	class_changed(name)
	return session


def cancel_session(name: str, reason: str, notify_members: bool = True) -> int:
	session = frappe.get_doc(SESSION, name)
	if session.status != "Scheduled":
		frappe.throw(_("Only a scheduled class can be cancelled."))
	if not (reason or "").strip():
		frappe.throw(_("Give a reason: members see it."))
	now = now_datetime()
	from gym_pulse.utils import emails

	bookings = frappe.get_all(
		BOOKING, filters={"session": name, "status": ("in", ACTIVE_BOOKING)}, pluck="name"
	)
	set_session_status(name, "Cancelled", reason.strip()[:500])
	for booking in bookings:
		doc = frappe.get_doc(BOOKING, booking)
		set_status(
			doc,
			"Cancelled",
			cancelled_on=now,
			waitlist_position=0,
			cancellation_note=_("Class cancelled by the gym"),
		)
		if notify_members:
			emails.send_booking_email(doc, "class_cancelled", note=reason)
	update_counts(name)
	class_changed(name)
	return len(bookings)


# ---------------------------------------------------------------------------------------------- schedules
def schedule_weekdays(schedule) -> list[str]:
	return [day for day, field in zip(calc.WEEKDAYS, calc.WEEKDAY_FIELDS, strict=True) if schedule.get(field)]


def generate_sessions(schedule_name: str | None = None, until=None) -> dict:
	"""Create the dated sessions of active schedules up to the planning horizon (or ``until``)."""
	today = getdate(nowdate())
	until = getdate(until or add_days(today, cint(setting("schedule_horizon_days", 14))))
	now = now_datetime()
	filters = {"is_active": 1}
	if schedule_name:
		filters["name"] = schedule_name
	created, failed = 0, []
	for name in frappe.get_all(SCHEDULE, filters=filters, pluck="name"):
		schedule = frappe.get_doc(SCHEDULE, name)
		existing = {
			getdate(d)
			for d in frappe.get_all(
				SESSION,
				filters={"schedule": name, "session_date": ("between", (today, until))},
				pluck="session_date",
			)
		}
		for day in calc.schedule_dates(
			schedule_weekdays(schedule),
			schedule.valid_from,
			schedule.valid_until,
			today,
			until,
			closed_days(schedule.branch, today, until),
		):
			if day in existing or calc.combine(day, schedule.start_time) <= now:
				continue
			session = frappe.new_doc(SESSION)
			session.update(
				{
					"class_type": schedule.class_type,
					"trainer": schedule.trainer,
					"branch": schedule.branch,
					"studio": schedule.studio,
					"session_date": day,
					"start_time": schedule.start_time,
					"duration": schedule.duration,
					"capacity": schedule.capacity,
					"schedule": name,
				}
			)
			session.flags.from_schedule = True
			frappe.db.savepoint("gym_session")
			try:
				session.insert(ignore_permissions=True)
				created += 1
			except frappe.ValidationError as e:
				frappe.db.rollback(save_point="gym_session")
				frappe.clear_messages()
				failed.append(f"{schedule.title} {frappe.format(day, 'Date')}: {e}")
		schedule.db_set("sessions_created_until", until, update_modified=False)
	if failed:
		notify_managers(
			_("{0} class sessions could not be created").format(len(failed)),
			"<br>".join(failed[:20]),
			SCHEDULE,
		)
	return {"created": created, "failed": failed}


def update_future_sessions(schedule_name: str) -> dict:
	"""Push a schedule's new trainer, studio, time, length and capacity to its upcoming sessions; drop the
	ones on days it no longer runs (empty sessions are deleted, booked ones cancelled)."""
	schedule = frappe.get_doc(SCHEDULE, schedule_name)
	now = now_datetime()
	weekdays = set(schedule_weekdays(schedule))
	updated, removed, failed = 0, 0, []
	for name in frappe.get_all(
		SESSION,
		filters={"schedule": schedule_name, "status": "Scheduled", "starts_at": (">", now)},
		pluck="name",
	):
		session = frappe.get_doc(SESSION, name)
		day = getdate(session.session_date)
		runs = (
			schedule.is_active
			and calc.WEEKDAYS[day.weekday()] in weekdays
			and day >= getdate(schedule.valid_from)
			and (not schedule.valid_until or day <= getdate(schedule.valid_until))
		)
		if not runs:
			if not frappe.db.exists(BOOKING, {"session": name}):
				frappe.delete_doc(SESSION, name, ignore_permissions=True)
			else:
				cancel_session(name, _("This class no longer runs on this day."))
			removed += 1
			continue
		session.update(
			{
				"trainer": schedule.trainer,
				"studio": schedule.studio,
				"branch": schedule.branch,
				"start_time": schedule.start_time,
				"duration": schedule.duration,
				"capacity": max(cint(schedule.capacity), cint(session.booked_count)),
			}
		)
		if not (session.booked_count or session.waitlist_count):
			session.class_type = schedule.class_type
		frappe.db.savepoint("gym_session")
		try:
			session.save(ignore_permissions=True)
			updated += 1
		except frappe.ValidationError as e:
			frappe.db.rollback(save_point="gym_session")
			frappe.clear_messages()
			failed.append(f"{session.title}: {e}")
	result = generate_sessions(schedule_name) if schedule.is_active else {"created": 0, "failed": []}
	return {
		"updated": updated,
		"removed": removed,
		"created": result["created"],
		"failed": failed + result["failed"],
	}


def process_sessions() -> dict:
	"""Every 15 minutes: finish classes that have ended and send class reminders."""
	now = now_datetime()
	finished = frappe.get_all(SESSION, filters={"status": "Scheduled", "ends_at": ("<", now)}, pluck="name")
	for name in finished:
		complete_session(name, auto=True)
	reminded = 0
	hours = cint(setting("class_reminder_hours"))
	if hours and cint(setting("send_booking_emails")):
		from gym_pulse.utils import emails

		for name in [
			r[0]
			for r in frappe.db.sql(
				"""select b.name from `tabGym Class Booking` b join `tabGym Class Session` s on s.name = b.session
				where b.status = 'Booked' and b.reminder_sent = 0 and s.status = 'Scheduled'
					and s.starts_at > %s and s.starts_at <= %s""",
				(now, add_to_date(now, hours=hours)),
			)
		]:
			emails.send_booking_email(frappe.get_doc(BOOKING, name), "reminder")
			frappe.db.set_value(BOOKING, name, "reminder_sent", 1, update_modified=False)
			reminded += 1
	return {"finished": len(finished), "reminded": reminded}


# ---------------------------------------------------------------------------------------------- views
SESSION_FIELDS = [
	"name",
	"title",
	"class_type",
	"trainer",
	"trainer_name",
	"studio",
	"branch",
	"session_date",
	"start_time",
	"end_time",
	"duration",
	"capacity",
	"booked_count",
	"waitlist_count",
	"spots_left",
	"attended_count",
	"status",
	"color",
	"notes",
	"starts_at",
	"cancellation_reason",
	"substitute",
]


def timetable(
	start=None, days: int = 7, branch=None, class_type=None, trainer=None, member=None, include_cancelled=True
):
	start = getdate(start or nowdate())
	days = min(max(cint(days) or 7, 1), 31)
	filters = {"session_date": ("between", (start, add_days(start, days - 1)))}
	filters.update(
		{
			field: value
			for field, value in (("branch", branch), ("class_type", class_type), ("trainer", trainer))
			if value
		}
	)
	if not include_cancelled:
		filters["status"] = ("!=", "Cancelled")
	sessions = frappe.get_all(SESSION, filters=filters, fields=SESSION_FIELDS, order_by="starts_at asc")
	types = {
		row.name: row
		for row in frappe.get_all(
			"Gym Class Type", fields=["name", "category", "intensity", "color", "description", "calories"]
		)
	}
	mine = {}
	if member and sessions:
		for row in frappe.get_all(
			BOOKING,
			filters={
				"member": member,
				"session": ("in", [s.name for s in sessions]),
				"status": ("not in", ("Cancelled",)),
			},
			fields=["name", "session", "status", "waitlist_position"],
		):
			mine[row.session] = row
	for session in sessions:
		kind = types.get(session.class_type) or {}
		session.update(
			{
				"start_label": calc.short_time(session.start_time),
				"end_label": calc.short_time(session.end_time),
				"color": session.color or kind.get("color") or "#2563eb",
				"category": kind.get("category"),
				"intensity": kind.get("intensity"),
				"description": kind.get("description"),
				"session_date": str(session.session_date),
				"starts_at": str(session.starts_at),
				"start_time": calc.short_time(session.start_time),
				"end_time": calc.short_time(session.end_time),
			}
		)
		if member:
			booking = mine.get(session.name)
			session["my_booking"] = booking.name if booking else None
			session["my_status"] = booking.status if booking else None
			session["my_position"] = booking.waitlist_position if booking else None
	return sessions


def roster(session_name: str) -> dict:
	session = frappe.get_doc(SESSION, session_name)
	order = {
		status: i
		for i, status in enumerate(
			("Attended", "Booked", "No Show", "Waitlisted", "Late Cancel", "Cancelled")
		)
	}
	bookings = sorted(
		frappe.get_all(
			BOOKING,
			filters={"session": session_name},
			fields=[
				"name",
				"member",
				"member_name",
				"status",
				"waitlist_position",
				"booked_on",
				"source",
				"attended_on",
				"cancellation_note",
			],
			order_by="booked_on asc",
		),
		key=lambda b: (order.get(b.status, 9), cint(b.waitlist_position)),
	)
	members = {
		row.name: row
		for row in frappe.get_all(
			"Gym Member",
			filters={"name": ("in", [b.member for b in bookings] or [""])},
			fields=["name", "photo", "health_flag", "total_visits"],
		)
	}
	for booking in bookings:
		info = members.get(booking.member) or {}
		booking.photo = info.get("photo")
		booking.health_flag = info.get("health_flag")
		booking.first_class = not frappe.db.exists(
			BOOKING, {"member": booking.member, "status": "Attended", "name": ("!=", booking.name)}
		)
	return {
		"session": {field: session.get(field) for field in SESSION_FIELDS}
		| {"start_time": calc.short_time(session.start_time), "end_time": calc.short_time(session.end_time)},
		"bookings": bookings,
		"can_mark": now_datetime() >= get_datetime(session.starts_at) - timedelta(hours=1),
		"is_manager": is_manager(),
	}
