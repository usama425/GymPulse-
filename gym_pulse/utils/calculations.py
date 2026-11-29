"""GymPulse business rules as pure functions.

Nothing here touches the database or Frappe, so every rule can be unit-tested on its own (see
tests/test_calculations.py). Rules that can refuse something return ``(code, message, args)`` tuples: the
code is stable for tests and callers, the message is an English template that the Frappe layer translates
with ``_(message).format(*args)``.
"""

import calendar
import hashlib
import hmac
import re
from datetime import date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal
from urllib.parse import parse_qs, urlparse

WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
WEEKDAY_FIELDS = tuple(day.lower() for day in WEEKDAYS)

# Memberships that still give (or will give) access
OPEN_MEMBERSHIP_STATUSES = ("Scheduled", "Active", "Frozen")
# Class bookings that hold a place in the class
HOLDS_A_PLACE = ("Booked", "Attended", "No Show")
# Class bookings that use up one of the plan's monthly classes
USES_A_CLASS = ("Booked", "Attended", "No Show", "Late Cancel")

CARD_PREFIX = "GYMPULSE:"


# ---------------------------------------------------------------------------------------------- basics
def money(value) -> float:
	"""Round half up to 2 decimals (what a cashier expects, unlike Python's banker's rounding)."""
	return float(Decimal(str(value or 0)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def pct(part, whole, digits: int = 1) -> float:
	return round(100.0 * float(part or 0) / float(whole), digits) if whole else 0.0


def to_date(value) -> date | None:
	if value in (None, ""):
		return None
	if isinstance(value, datetime):
		return value.date()
	if isinstance(value, date):
		return value
	return date.fromisoformat(str(value)[:10])


def to_datetime(value) -> datetime | None:
	if value in (None, ""):
		return None
	if isinstance(value, datetime):
		return value
	if isinstance(value, date):
		return datetime(value.year, value.month, value.day)
	text = str(value).replace("T", " ")
	return datetime.fromisoformat(text.split(".")[0])


def to_time(value) -> time | None:
	"""Time fields come back as ``timedelta`` from the database, as ``str`` from forms."""
	if value in (None, ""):
		return None
	if isinstance(value, time):
		return value
	if isinstance(value, datetime):
		return value.time()
	if isinstance(value, timedelta):
		seconds = int(value.total_seconds()) % 86400
		return time(seconds // 3600, (seconds % 3600) // 60, seconds % 60)
	parts = [int(float(p)) for p in str(value).split(":")]
	parts += [0] * (3 - len(parts))
	return time(parts[0] % 24, parts[1], parts[2])


def short_time(value) -> str:
	value = to_time(value)
	return value.strftime("%H:%M") if value else ""


def combine(day, at) -> datetime:
	return datetime.combine(to_date(day), to_time(at) or time(0, 0))


def add_minutes(at, minutes: int) -> time:
	return (combine(date(2000, 1, 1), at) + timedelta(minutes=int(minutes or 0))).time()


def add_months(day, months: int) -> date:
	day = to_date(day)
	index = day.month - 1 + int(months)
	year, month = day.year + index // 12, index % 12 + 1
	return date(year, month, min(day.day, calendar.monthrange(year, month)[1]))


def month_bounds(day) -> tuple[date, date]:
	day = to_date(day)
	return day.replace(day=1), day.replace(day=calendar.monthrange(day.year, day.month)[1])


def overlaps(a_start, a_end, b_start, b_end) -> bool:
	"""Half-open ranges [start, end): back-to-back sessions do not overlap."""
	return a_start < b_end and b_start < a_end


def days_between(first, last) -> int:
	"""Inclusive number of days from first to last (0 when last is before first)."""
	return max((to_date(last) - to_date(first)).days + 1, 0)


def parse_day_list(text) -> list[int]:
	"""'7, 3,1' -> [7, 3, 1]: unique positive whole numbers, largest first."""
	values = {int(p) for p in re.findall(r"\d+", str(text or "")) if int(p) > 0}
	return sorted(values, reverse=True)


# ---------------------------------------------------------------------------------------------- memberships
def term_end(
	start, plan_type="Time Based", duration_value=1, duration_unit="Months", validity_days=0
) -> date:
	"""Last day of a plan bought on ``start`` (one month from 15 Jan runs to 14 Feb)."""
	start = to_date(start)
	if plan_type == "Visit Pack":
		return start + timedelta(days=max(int(validity_days or 0), 1) - 1)
	value = max(int(duration_value or 0), 1)
	if duration_unit == "Days":
		end = start + timedelta(days=value)
	elif duration_unit == "Weeks":
		end = start + timedelta(weeks=value)
	elif duration_unit == "Years":
		end = add_months(start, 12 * value)
	else:
		end = add_months(start, value)
	return end - timedelta(days=1)


def split_tax(amount, rate, inclusive: bool) -> tuple[float, float, float]:
	"""(tax, net, gross) for an amount that does or does not include tax already."""
	amount, rate = money(amount), float(rate or 0)
	if rate <= 0:
		return 0.0, amount, amount
	if inclusive:
		net = money(amount / (1 + rate / 100))
		return money(amount - net), net, amount
	tax = money(amount * rate / 100)
	return tax, amount, money(amount + tax)


def promo_discount(price, discount_type, value) -> float:
	price = money(price)
	if not discount_type or not value or price <= 0:
		return 0.0
	value = max(float(value), 0)
	if discount_type == "Percent":
		return money(price * min(value, 100) / 100)
	return money(min(value, price))


def membership_amounts(
	plan_price,
	joining_fee=0,
	promo_amount=0,
	discount_percent=0,
	credit=0,
	tax_rate=0,
	prices_include_tax=True,
) -> dict:
	"""Price build-up: promo first, then the extra discount on what is left, then the credit carried over
	from a plan change (never more than the discounted price); the joining fee is added last."""
	price = money(plan_price)
	promo = min(money(promo_amount), price)
	manual = money((price - promo) * min(max(float(discount_percent or 0), 0), 100) / 100)
	discount = money(promo + manual)
	after_discount = money(price - discount)
	credit = min(max(money(credit), 0), after_discount)
	subtotal = money(after_discount - credit + max(money(joining_fee), 0))
	tax, net, gross = split_tax(subtotal, tax_rate, prices_include_tax)
	return {
		"discount_amount": discount,
		"credit_from_previous": credit,
		"net_total": net,
		"tax_amount": tax,
		"grand_total": gross,
	}


def payment_state(total_due, paid) -> tuple[float, str]:
	"""(outstanding, status). Overpaid documents show a negative outstanding and count as paid."""
	total_due, paid = money(total_due), money(paid)
	outstanding = money(total_due - paid)
	if outstanding <= 0:
		return outstanding, "Paid"
	return outstanding, "Partly Paid" if paid > 0 else "Unpaid"


def membership_status(
	docstatus,
	start,
	end,
	today,
	*,
	frozen=False,
	changed=False,
	terminated=False,
	plan_type="Time Based",
	visits_remaining=None,
) -> str:
	if docstatus == 0:
		return "Draft"
	if docstatus == 2:
		return "Cancelled"
	if terminated:
		return "Terminated"
	if changed:
		return "Plan Changed"
	start, end, today = to_date(start), to_date(end), to_date(today)
	if today < start:
		return "Scheduled"
	if today > end:
		return "Expired"
	if plan_type == "Visit Pack" and visits_remaining is not None and visits_remaining <= 0:
		return "Expired"
	return "Frozen" if frozen else "Active"


def member_status(statuses) -> str:
	"""A member's status from the statuses of their submitted memberships."""
	statuses = set(statuses)
	if "Active" in statuses:
		return "Active"
	if "Frozen" in statuses:
		return "Frozen"
	if statuses & {"Expired", "Plan Changed", "Terminated"}:
		return "Expired"
	return "Prospect"


def reminder_due(days_left: int, reminder_days, last_sent: int = 0) -> int | None:
	"""Which renewal reminder (days before expiry) to send now, if any.

	Reminders are sent at most once each and never again for a larger number of days, so a missed
	scheduler run sends the late reminder once instead of skipping it."""
	days = (
		parse_day_list(reminder_days)
		if isinstance(reminder_days, str)
		else sorted(reminder_days, reverse=True)
	)
	if days_left < 0 or not days:
		return None
	due = [d for d in days if d >= days_left]
	if not due:
		return None
	pick = min(due)
	if last_sent and last_sent <= pick:
		return None
	return pick


def renewal_start(current_end, today) -> date:
	"""A renewal follows on from the current membership, or starts today when that one is long over."""
	current_end, today = to_date(current_end), to_date(today)
	return max(current_end + timedelta(days=1), today)


def is_downgrade(old_price, new_price) -> bool:
	return money(new_price) < money(old_price)


def plan_change_credit(value, plan_type, start, end, today, visits_included=0, visits_remaining=0) -> float:
	"""Unused share of the current membership, credited to the new plan.

	``value`` is what the plan was sold for (price after discounts, no joining fee). Time-based plans credit
	the share of the membership period still to come (today counts as unused); visit packs credit the
	visits left."""
	value = money(value)
	if value <= 0:
		return 0.0
	if plan_type == "Visit Pack":
		if not visits_included:
			return 0.0
		return money(value * min(max(int(visits_remaining or 0), 0), visits_included) / visits_included)
	start, end, today = to_date(start), to_date(end), to_date(today)
	total = days_between(start, end)
	if not total:
		return 0.0
	unused = min(days_between(max(today, start), end), total)
	return money(value * unused / total)


def allocate_oldest_first(amount, dues) -> list[tuple]:
	"""Share a payment over ``[(key, outstanding), ...]`` in the order given (oldest first)."""
	left, result = money(amount), []
	for key, outstanding in dues:
		if left <= 0:
			break
		take = min(money(outstanding), left)
		if take > 0:
			result.append((key, take))
			left = money(left - take)
	return result


# ---------------------------------------------------------------------------------------------- freezes
def freeze_window(first, last, resumed_on=None) -> tuple[date, date] | None:
	"""The days actually frozen, or None when the member came back before the freeze began."""
	first, last = to_date(first), to_date(last)
	if resumed_on:
		last = min(last, to_date(resumed_on) - timedelta(days=1))
	return (first, last) if last >= first else None


def is_frozen_on(day, windows) -> bool:
	day = to_date(day)
	return any(start <= day <= end for start, end in windows)


def frozen_until(day, windows) -> date | None:
	day = to_date(day)
	ends = [end for start, end in windows if start <= day <= end]
	return max(ends) if ends else None


def freeze_status(docstatus, first, last, today, resumed_on=None) -> str:
	if docstatus == 0:
		return "Draft"
	if docstatus == 2:
		return "Cancelled"
	if resumed_on:
		return "Ended Early"
	first, last, today = to_date(first), to_date(last), to_date(today)
	if today < first:
		return "Scheduled"
	return "Active" if today <= last else "Completed"


def freeze_problems(
	*,
	plan,
	membership_status,
	membership_start,
	membership_end,
	first,
	last,
	today,
	earlier,
	earliest_start=None,
) -> list[tuple]:
	"""Why a freeze cannot be accepted (an empty list means it is fine).

	``plan`` holds allow_freeze, max_freezes, min_freeze_days and max_freeze_days; ``earlier`` lists the
	``(first, last)`` days actually frozen by the membership's other freezes."""
	if not plan.get("allow_freeze"):
		return [("NOT_ALLOWED", "The {0} plan cannot be frozen.", (plan.get("name") or "",))]
	problems = []
	first, last, today = to_date(first), to_date(last), to_date(today)
	start, end = to_date(membership_start), to_date(membership_end)
	if membership_status not in ("Scheduled", "Active", "Frozen"):
		problems.append(
			("STATUS", "Only a running membership can be frozen (this one is {0}).", (membership_status,))
		)
	if last < first:
		return [*problems, ("DATES", "The freeze ends before it starts.", ())]
	if first < (to_date(earliest_start) or today):
		problems.append(("PAST", "A freeze cannot start before {0}.", (to_date(earliest_start) or today,)))
	if first < start or first > end:
		problems.append(
			("OUTSIDE", "The freeze must start while the membership runs ({0} to {1}).", (start, end))
		)
	days = days_between(first, last)
	minimum = int(plan.get("min_freeze_days") or 0)
	if minimum and days < minimum:
		problems.append(("TOO_SHORT", "A freeze lasts at least {0} days.", (minimum,)))
	used = sum(days_between(s, e) for s, e in earlier)
	maximum = int(plan.get("max_freeze_days") or 0)
	if maximum and used + days > maximum:
		problems.append(
			(
				"TOO_LONG",
				"This plan allows {0} frozen days in total; {1} are left.",
				(maximum, max(maximum - used, 0)),
			)
		)
	count = int(plan.get("max_freezes") or 0)
	if count and len(earlier) >= count:
		problems.append(("TOO_MANY", "This plan allows {0} freezes per membership.", (count,)))
	for s, e in earlier:
		if first <= e and s <= last:
			problems.append(("OVERLAP", "It overlaps another freeze ({0} to {1}).", (s, e)))
			break
	return problems


# ---------------------------------------------------------------------------------------------- check-in
def is_open(hours, open_24_hours, when) -> bool:
	"""``hours`` = [(weekday, opens, closes), ...]. A branch without any rows has no opening hours set."""
	if open_24_hours or not hours:
		return True
	when = to_datetime(when)
	day, at = WEEKDAYS[when.weekday()], when.time()
	return any(day == weekday and to_time(opens) <= at < to_time(closes) for weekday, opens, closes in hours)


def next_opening(hours, open_24_hours, when) -> datetime | None:
	if open_24_hours or not hours:
		return None
	when = to_datetime(when)
	for offset in range(8):
		day = when.date() + timedelta(days=offset)
		starts = sorted(
			combine(day, opens) for weekday, opens, _closes in hours if weekday == WEEKDAYS[day.weekday()]
		)
		for start in starts:
			if start > when:
				return start
	return None


def within_access_hours(access_from, access_to, at) -> bool:
	"""Plan access hours (off-peak plans); a window like 22:00-06:00 runs over midnight."""
	if not access_from and not access_to:
		return True
	at = to_time(at)
	start = to_time(access_from) or time(0, 0)
	end = to_time(access_to) or time(23, 59, 59)
	if start <= end:
		return start <= at <= end
	return at >= start or at <= end


def branch_allowed(plan, branch) -> bool:
	return bool(plan.get("all_branches")) or branch in (plan.get("branches") or ())


def zone_allowed(plan, zone, zone_open_to_all) -> bool:
	return not zone or bool(zone_open_to_all) or zone in (plan.get("extra_zones") or ())


def is_repeat_scan(last_check_in, now, cooldown_minutes) -> bool:
	if not last_check_in or not cooldown_minutes:
		return False
	return to_datetime(now) - to_datetime(last_check_in) < timedelta(minutes=int(cooldown_minutes))


def check_in_decision(ctx: dict) -> dict:
	"""Decide one check-in. ``ctx`` keys (all optional unless stated):

	now (datetime, required), blocked, block_reason, closure (reason the branch is closed today),
	enforce_hours, hours, open_24_hours, branch (name), zone, zone_open_to_all, membership (dict: status,
	start_date, end_date, plan_type, visits_remaining, outstanding, payment_due_date, frozen_until),
	plan (dict: all_branches, branches, extra_zones, access_from, access_to, max_visits_per_day),
	require_waiver, waiver_signed, block_overdue, visits_today, enforce_occupancy, inside, max_occupancy.

	Returns {"allowed", "code", "message", "args", "counts_visit"}."""
	now = to_datetime(ctx["now"])
	today = now.date()

	def refuse(code, message, *args):
		return {"allowed": False, "code": code, "message": message, "args": args, "counts_visit": False}

	if ctx.get("blocked"):
		return refuse("BLOCKED", "Access blocked: {0}", ctx.get("block_reason") or "see the front desk")
	if ctx.get("closure"):
		return refuse("CLOSED_TODAY", "{0} is closed today: {1}", ctx.get("branch"), ctx["closure"])
	if ctx.get("enforce_hours") and not is_open(ctx.get("hours"), ctx.get("open_24_hours"), now):
		opening = next_opening(ctx.get("hours"), ctx.get("open_24_hours"), now)
		if opening:
			return refuse("CLOSED_NOW", "{0} is closed now. It opens {1}.", ctx.get("branch"), opening)
		return refuse("CLOSED_NOW", "{0} is closed now.", ctx.get("branch"))
	membership = ctx.get("membership")
	if not membership:
		return refuse("NO_MEMBERSHIP", "No membership. Please see the front desk.")
	status = membership.get("status")
	if status == "Draft":
		return refuse("AWAITING_PAYMENT", "The membership starts once it is paid at the front desk.")
	if status == "Scheduled":
		return refuse("NOT_STARTED", "The membership starts on {0}.", to_date(membership.get("start_date")))
	if status == "Frozen":
		return refuse(
			"FROZEN", "The membership is frozen until {0}.", to_date(membership.get("frozen_until"))
		)
	if status != "Active":
		if membership.get("plan_type") == "Visit Pack" and (membership.get("visits_remaining") or 0) <= 0:
			return refuse("NO_VISITS", "All the visits in the pack have been used.")
		return refuse("EXPIRED", "The membership ended on {0}.", to_date(membership.get("end_date")))
	if ctx.get("require_waiver") and not ctx.get("waiver_signed"):
		return refuse("WAIVER", "The waiver has not been signed yet.")
	due = to_date(membership.get("payment_due_date"))
	if ctx.get("block_overdue") and money(membership.get("outstanding")) > 0 and due and today > due:
		return refuse(
			"OVERDUE", "A payment of {0} was due on {1}.", money(membership.get("outstanding")), due
		)
	plan = ctx.get("plan") or {}
	if not branch_allowed(plan, ctx.get("branch")):
		return refuse("BRANCH", "The plan is not valid at {0}.", ctx.get("branch"))
	if not zone_allowed(plan, ctx.get("zone"), ctx.get("zone_open_to_all", True)):
		return refuse("ZONE", "The plan does not include {0}.", ctx.get("zone"))
	if not within_access_hours(plan.get("access_from"), plan.get("access_to"), now):
		return refuse(
			"HOURS",
			"The plan gives access from {0} to {1}.",
			short_time(plan.get("access_from")) or "00:00",
			short_time(plan.get("access_to")) or "23:59",
		)
	limit = int(plan.get("max_visits_per_day") or 0)
	if limit and int(ctx.get("visits_today") or 0) >= limit:
		return refuse("DAILY_LIMIT", "The plan allows {0} visit(s) a day.", limit)
	capacity = int(ctx.get("max_occupancy") or 0)
	if ctx.get("enforce_occupancy") and capacity and int(ctx.get("inside") or 0) >= capacity:
		return refuse("FULL", "{0} is full right now ({1} inside).", ctx.get("branch"), capacity)
	return {
		"allowed": True,
		"code": "OK",
		"message": "Welcome!",
		"args": (),
		"counts_visit": membership.get("plan_type") == "Visit Pack",
	}


def check_in_alerts(ctx: dict) -> list[tuple]:
	"""Things the front desk should mention to a member who is let in."""
	alerts = []
	today = to_datetime(ctx["now"]).date()
	membership = ctx.get("membership") or {}
	end = to_date(membership.get("end_date"))
	if end and not ctx.get("renewed") and 0 <= (end - today).days <= 7:
		alerts.append(("EXPIRING", "The membership ends on {0}.", (end,)))
	if membership.get("plan_type") == "Visit Pack" and membership.get("visits_remaining") is not None:
		left = int(membership["visits_remaining"])
		if left <= 2:
			alerts.append(("LOW_VISITS", "{0} visit(s) left in the pack.", (left,)))
	if money(ctx.get("outstanding")) > 0:
		alerts.append(("DUE", "Amount due: {0}.", (money(ctx.get("outstanding")),)))
	dob = to_date(ctx.get("date_of_birth"))
	if dob and (dob.month, dob.day) == (today.month, today.day):
		alerts.append(("BIRTHDAY", "It's their birthday today!", ()))
	if ctx.get("health_flag") == "Clearance Needed":
		alerts.append(("HEALTH", "A doctor's clearance is still needed.", ()))
	if ctx.get("class_title"):
		alerts.append(("CLASS", "Booked for {0}: marked as attended.", (ctx["class_title"],)))
	return alerts


def parse_scan(text) -> tuple[str, str]:
	"""What a scanned or typed code refers to: ('token', ...), ('member', ...), ('phone', ...) or
	('search', ...)."""
	text = str(text or "").strip()
	if text.upper().startswith(CARD_PREFIX):
		return "token", text[len(CARD_PREFIX) :].strip().lower()
	if re.fullmatch(r"[0-9a-fA-F]{32}", text):
		return "token", text.lower()
	if "://" in text:
		token = (parse_qs(urlparse(text).query).get("m") or [""])[0]
		if re.fullmatch(r"[0-9a-fA-F]{32}", token):
			return "token", token.lower()
	if re.fullmatch(r"MEM-\d+", text, re.IGNORECASE):
		return "member", text.upper()
	digits = re.sub(r"\D", "", text)
	if len(digits) >= 7 and len(digits) >= len(text.replace(" ", "")) - 2:
		return "phone", digits
	return "search", text


def door_window(timestamp: float, rotation_seconds: int) -> int:
	return int(float(timestamp) // max(int(rotation_seconds or 30), 5))


def door_token(secret: str, branch: str, zone: str | None, window: int) -> str:
	message = f"{branch}|{zone or ''}|{window}".encode()
	return hmac.new(str(secret).encode(), message, hashlib.sha256).hexdigest()[:20]


def door_token_valid(
	secret, branch, zone, token, timestamp, rotation_seconds, max_age_seconds: int = 180
) -> bool:
	"""Accept the code on the screen now and the ones shown in the last few minutes (time to log in)."""
	if not token or not secret:
		return False
	rotation = max(int(rotation_seconds or 30), 5)
	current = door_window(timestamp, rotation)
	windows = max(max_age_seconds // rotation, 1) + 1
	return any(
		hmac.compare_digest(door_token(secret, branch, zone, current - offset), str(token))
		for offset in range(windows)
	)


# ---------------------------------------------------------------------------------------------- classes
def schedule_dates(weekdays, valid_from, valid_until, start, end, closed=()) -> list[date]:
	"""Dates in [start, end] on the schedule's weekdays, inside its validity, skipping closed days."""
	start = max(to_date(start), to_date(valid_from) or to_date(start))
	end = min(to_date(end), to_date(valid_until) or to_date(end))
	wanted = {WEEKDAYS.index(day) for day in weekdays}
	closed = {to_date(day) for day in closed}
	days, day = [], start
	while day <= end:
		if day.weekday() in wanted and day not in closed:
			days.append(day)
		day += timedelta(days=1)
	return days


def booking_window_problem(starts_at, now, window_days, closes_minutes, staff=False) -> tuple | None:
	starts_at, now = to_datetime(starts_at), to_datetime(now)
	if starts_at <= now:
		return ("STARTED", "This class has already started.", ())
	if staff:
		return None
	if closes_minutes and starts_at - now < timedelta(minutes=int(closes_minutes)):
		return ("CLOSED", "Online booking closes {0} minutes before the class.", (int(closes_minutes),))
	if window_days and starts_at.date() > now.date() + timedelta(days=int(window_days)):
		return ("TOO_EARLY", "Classes can be booked up to {0} days ahead.", (int(window_days),))
	return None


def booking_outcome(booked, capacity, waitlisted, waitlist_enabled, waitlist_size) -> str | None:
	"""Booked while there is room, then Waitlisted while the waitlist has places, else None (full)."""
	if int(booked or 0) < int(capacity or 0):
		return "Booked"
	if waitlist_enabled and (not waitlist_size or int(waitlisted or 0) < int(waitlist_size)):
		return "Waitlisted"
	return None


def cancellation_outcome(starts_at, now, cutoff_hours) -> str | None:
	"""Cancelled in time, Late Cancel after the cutoff, None once the class has started."""
	starts_at, now = to_datetime(starts_at), to_datetime(now)
	if now >= starts_at:
		return None
	if cutoff_hours and starts_at - now < timedelta(hours=int(cutoff_hours)):
		return "Late Cancel"
	return "Cancelled"


def can_promote_waitlist(starts_at, now, cutoff_minutes) -> bool:
	starts_at, now = to_datetime(starts_at), to_datetime(now)
	return starts_at - now >= timedelta(minutes=int(cutoff_minutes or 0))


def booking_ban_until(strikes, today, limit, window_days, ban_days) -> date | None:
	"""Booking is paused for ``ban_days`` after the strike that reaches ``limit`` no-shows within
	``window_days``."""
	if not limit:
		return None
	today = to_date(today)
	window_start = today - timedelta(days=int(window_days or 0))
	recent = sorted(to_date(day) for day in strikes if to_date(day) >= window_start)
	if len(recent) < int(limit):
		return None
	until = recent[-1] + timedelta(days=int(ban_days or 0))
	return until if until >= today else None


# ---------------------------------------------------------------------------------------------- coaching
def trainer_available(availability, day, start, end) -> bool:
	"""``availability`` = [(weekday, from, to), ...]; a trainer without rows has no hours set."""
	if not availability:
		return True
	weekday = WEEKDAYS[to_date(day).weekday()]
	start, end = to_time(start), to_time(end)
	return any(
		weekday == row_day and to_time(row_from) <= start and end <= to_time(row_to)
		for row_day, row_from, row_to in availability
	)


def pt_subscription_status(docstatus, sessions_total, sessions_used, expiry, today) -> str:
	if docstatus == 0:
		return "Draft"
	if docstatus == 2:
		return "Cancelled"
	if sessions_total and sessions_used >= sessions_total:
		return "Used Up"
	if to_date(today) > to_date(expiry):
		return "Expired"
	return "Active"


def pt_pay(session_value, pay_type, pay_value) -> float:
	if pay_type == "Fixed per Session":
		return money(pay_value)
	return money(float(session_value or 0) * float(pay_value or 0) / 100)


def age_on(date_of_birth, day) -> int | None:
	dob, day = to_date(date_of_birth), to_date(day)
	if not dob or not day or dob > day:
		return None
	return day.year - dob.year - ((day.month, day.day) < (dob.month, dob.day))


def bmi(weight_kg, height_cm) -> float | None:
	weight, height = float(weight_kg or 0), float(height_cm or 0) / 100
	return round(weight / (height * height), 1) if weight > 0 and height > 0 else None


def bmi_category(value) -> str:
	if not value:
		return ""
	if value < 18.5:
		return "Underweight"
	if value < 25:
		return "Healthy Weight"
	if value < 30:
		return "Overweight"
	return "Obese"


def bmr(weight_kg, height_cm, age, gender) -> int | None:
	"""Mifflin-St Jeor resting energy use (kcal a day)."""
	if not weight_kg or not height_cm or not age:
		return None
	base = 10 * float(weight_kg) + 6.25 * float(height_cm) - 5 * int(age)
	offset = {"Male": 5, "Female": -161}.get(gender, -78)
	return round(base + offset)


def blood_pressure_category(systolic, diastolic) -> str:
	"""American Heart Association categories."""
	sys_, dia = int(systolic or 0), int(diastolic or 0)
	if not sys_ or not dia:
		return ""
	if sys_ > 180 or dia > 120:
		return "Hypertensive Crisis"
	if sys_ >= 140 or dia >= 90:
		return "High (Stage 2)"
	if sys_ >= 130 or dia >= 80:
		return "High (Stage 1)"
	if sys_ >= 120:
		return "Elevated"
	return "Normal"


def body_composition(weight_kg, body_fat_percent) -> tuple[float | None, float | None]:
	"""(fat mass, lean mass) in kg."""
	if not weight_kg or not body_fat_percent:
		return None, None
	fat = round(float(weight_kg) * float(body_fat_percent) / 100, 1)
	return fat, round(float(weight_kg) - fat, 1)


def ratio(a, b, digits: int = 2) -> float | None:
	return round(float(a) / float(b), digits) if a and b else None


def change(current, previous, digits: int = 1) -> float | None:
	if current in (None, "", 0) or previous in (None, "", 0):
		return None
	return round(float(current) - float(previous), digits)


# ---------------------------------------------------------------------------------------------- retention
def churn_risk(
	*,
	days_since_visit,
	member_days,
	visits_recent,
	visits_before,
	days_left,
	renewed,
	auto_renew,
	frozen,
	overdue,
	no_shows,
	medium_days=10,
	high_days=21,
	expiry_days=14,
) -> tuple[int, str, list[tuple]]:
	"""(score 0-100, Low/Medium/High, reasons) for a member with a running membership.

	Absence matters most, then a falling visit rate, an unrenewed membership about to end, overdue
	payments, a freeze and repeated class no-shows."""
	score, reasons = 0, []
	if days_since_visit is None:
		if member_days >= 7:
			score += 35
			reasons.append(("NEVER", "Has not visited since joining {0} days ago.", (member_days,)))
	elif days_since_visit >= high_days:
		score += 40
		reasons.append(("ABSENT", "No visit for {0} days.", (days_since_visit,)))
	elif days_since_visit >= medium_days:
		score += 25
		reasons.append(("ABSENT", "No visit for {0} days.", (days_since_visit,)))
	elif days_since_visit >= max(medium_days // 2, 1):
		score += 10
	if visits_before >= 4 and visits_recent <= visits_before * 0.5:
		score += 20
		reasons.append(
			("DROP", "Visits fell from {0} to {1} (last 4 weeks).", (visits_before, visits_recent))
		)
	elif visits_before >= 4 and visits_recent <= visits_before * 0.75:
		score += 10
		reasons.append(
			("DROP", "Visits fell from {0} to {1} (last 4 weeks).", (visits_before, visits_recent))
		)
	if days_left is not None and 0 <= days_left <= expiry_days and not renewed and not auto_renew:
		score += 20
		reasons.append(("EXPIRING", "Membership ends in {0} days and is not renewed.", (days_left,)))
	if overdue:
		score += 10
		reasons.append(("OVERDUE", "Payment overdue.", ()))
	if frozen:
		score += 5
		reasons.append(("FROZEN", "Membership frozen.", ()))
	if no_shows >= 2:
		score += 5
		reasons.append(("NO_SHOWS", "{0} class no-shows in 30 days.", (no_shows,)))
	score = min(score, 100)
	level = "High" if score >= 50 else "Medium" if score >= 25 else "Low"
	return score, level, reasons


def merge_intervals(intervals, grace_days: int = 0) -> list[tuple[date, date]]:
	"""Join membership periods that touch, overlap or are at most ``grace_days`` apart."""
	merged = []
	for start, end in sorted(
		(to_date(s), to_date(e)) for s, e in intervals if s and e and to_date(e) >= to_date(s)
	):
		if merged and (start - merged[-1][1]).days <= grace_days + 1:
			merged[-1] = (merged[-1][0], max(merged[-1][1], end))
		else:
			merged.append((start, end))
	return merged


def churn_by_month(intervals_by_member: dict, months, grace_days: int, today) -> list[dict]:
	"""Monthly retention from each member's membership periods.

	A member churns in the month their (merged) membership ends, once ``grace_days`` have passed without a
	new membership. Churn rate = churned / (members at the start of the month + new members)."""
	today = to_date(today)
	segments = {member: merge_intervals(rows, grace_days) for member, rows in intervals_by_member.items()}
	result = []
	for month in months:
		first, last = month_bounds(month)
		snapshot_end = min(last, today)
		active_start = new = churned = active_end = 0
		for parts in segments.values():
			if not parts:
				continue
			if any(s <= first <= e for s, e in parts):
				active_start += 1
			if first <= parts[0][0] <= last:
				new += 1
			if any(first <= e <= last and (today - e).days > grace_days for s, e in parts):
				churned += 1
			if snapshot_end >= first and any(s <= snapshot_end <= e for s, e in parts):
				active_end += 1
		base = active_start + new
		rate = pct(churned, base)
		result.append(
			{
				"month": first,
				"active_start": active_start,
				"new": new,
				"churned": churned,
				"active_end": active_end,
				"churn_rate": rate,
				"retention_rate": round(100 - rate, 1) if base else 0.0,
			}
		)
	return result


def weekly_streak(visit_days, today) -> int:
	"""Weeks in a row (Monday to Sunday) with at least one visit, counting back from this week (or
	last week, when there is no visit yet this week)."""
	today = to_date(today)
	weeks = {to_date(day) - timedelta(days=to_date(day).weekday()) for day in visit_days}
	week = today - timedelta(days=today.weekday())
	if week not in weeks:
		week -= timedelta(days=7)
	streak = 0
	while week in weeks:
		streak += 1
		week -= timedelta(days=7)
	return streak


def hour_label(hour: int) -> str:
	return f"{int(hour):02d}:00"
