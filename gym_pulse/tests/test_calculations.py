"""Pure-logic tests: no database needed."""

from datetime import date, datetime, time, timedelta

try:
	from frappe.tests import UnitTestCase
except ImportError:  # Frappe 14 and 15
	from frappe.tests.utils import FrappeTestCase as UnitTestCase

from typing import ClassVar

from gym_pulse.utils.calculations import (
	allocate_oldest_first,
	blood_pressure_category,
	bmi,
	bmi_category,
	bmr,
	body_composition,
	booking_ban_until,
	booking_outcome,
	booking_window_problem,
	branch_allowed,
	can_promote_waitlist,
	cancellation_outcome,
	change,
	check_in_alerts,
	check_in_decision,
	churn_by_month,
	churn_risk,
	door_token,
	door_token_valid,
	door_window,
	freeze_problems,
	freeze_status,
	freeze_window,
	frozen_until,
	hour_label,
	is_downgrade,
	is_frozen_on,
	is_open,
	is_repeat_scan,
	member_status,
	membership_amounts,
	membership_status,
	merge_intervals,
	money,
	month_bounds,
	next_opening,
	parse_day_list,
	parse_scan,
	payment_state,
	plan_change_credit,
	promo_discount,
	pt_pay,
	pt_subscription_status,
	ratio,
	reminder_due,
	renewal_start,
	schedule_dates,
	split_tax,
	term_end,
	to_time,
	trainer_available,
	weekly_streak,
	within_access_hours,
	zone_allowed,
)

D = date(2026, 3, 10)  # a Tuesday
PLAN = {"all_branches": 1, "branches": [], "extra_zones": [], "max_visits_per_day": 0}
ACTIVE = {
	"status": "Active",
	"start_date": date(2026, 3, 1),
	"end_date": date(2026, 3, 31),
	"plan_type": "Time Based",
	"outstanding": 0,
}
HOURS = [(day, "06:00", "22:00") for day in ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday")] + [
	("Saturday", "08:00", "18:00")
]


def ctx(**overrides):
	base = {
		"now": datetime(2026, 3, 10, 9, 0),
		"branch": "Downtown",
		"membership": dict(ACTIVE),
		"plan": dict(PLAN),
		"enforce_hours": 1,
		"hours": HOURS,
		"waiver_signed": 1,
		"require_waiver": 1,
		"block_overdue": 1,
	}
	base.update(overrides)
	return base


class TestMoneyAndDates(UnitTestCase):
	def test_money_rounds_half_up(self):
		self.assertEqual(money(2.675), 2.68)
		self.assertEqual(money(None), 0.0)

	def test_time_from_database_timedelta(self):
		self.assertEqual(to_time(timedelta(hours=7, minutes=30)), time(7, 30))
		self.assertEqual(to_time("18:05"), time(18, 5))

	def test_term_end(self):
		self.assertEqual(term_end(date(2026, 1, 15), "Time Based", 1, "Months"), date(2026, 2, 14))
		self.assertEqual(term_end(date(2026, 1, 31), "Time Based", 1, "Months"), date(2026, 2, 27))
		self.assertEqual(term_end(date(2026, 1, 1), "Time Based", 1, "Years"), date(2026, 12, 31))
		self.assertEqual(term_end(date(2026, 1, 1), "Time Based", 2, "Weeks"), date(2026, 1, 14))
		self.assertEqual(term_end(date(2026, 1, 1), "Visit Pack", validity_days=30), date(2026, 1, 30))

	def test_parse_day_list(self):
		self.assertEqual(parse_day_list("1, 7,3 ,7"), [7, 3, 1])
		self.assertEqual(parse_day_list(""), [])


class TestPricing(UnitTestCase):
	def test_tax_inclusive_and_exclusive(self):
		self.assertEqual(split_tax(115, 15, True), (15.0, 100.0, 115.0))
		self.assertEqual(split_tax(100, 15, False), (15.0, 100.0, 115.0))
		self.assertEqual(split_tax(100, 0, True), (0.0, 100.0, 100.0))

	def test_promo_never_exceeds_price(self):
		self.assertEqual(promo_discount(50, "Amount", 80), 50.0)
		self.assertEqual(promo_discount(80, "Percent", 25), 20.0)

	def test_membership_amounts_order(self):
		# 100 - 20 promo = 80, minus 10% = 72, minus 30 credit = 42, plus 25 joining fee = 67
		amounts = membership_amounts(100, 25, 20, 10, 30, 0, True)
		self.assertEqual(amounts["discount_amount"], 28.0)
		self.assertEqual(amounts["grand_total"], 67.0)

	def test_credit_is_capped_at_the_discounted_price(self):
		amounts = membership_amounts(40, 0, 0, 0, 100, 0, True)
		self.assertEqual(amounts["credit_from_previous"], 40.0)
		self.assertEqual(amounts["grand_total"], 0.0)

	def test_payment_state(self):
		self.assertEqual(payment_state(100, 0), (100.0, "Unpaid"))
		self.assertEqual(payment_state(100, 40), (60.0, "Partly Paid"))
		self.assertEqual(payment_state(100, 100), (0.0, "Paid"))
		self.assertEqual(payment_state(0, 0), (0.0, "Paid"))

	def test_allocate_oldest_first(self):
		self.assertEqual(allocate_oldest_first(100, [("a", 60), ("b", 70)]), [("a", 60.0), ("b", 40.0)])


class TestMemberships(UnitTestCase):
	def test_status(self):
		start, end = date(2026, 3, 1), date(2026, 3, 31)
		self.assertEqual(membership_status(1, start, end, date(2026, 2, 20)), "Scheduled")
		self.assertEqual(membership_status(1, start, end, D), "Active")
		self.assertEqual(membership_status(1, start, end, D, frozen=True), "Frozen")
		self.assertEqual(membership_status(1, start, end, date(2026, 4, 1)), "Expired")
		self.assertEqual(membership_status(1, start, end, D, changed=True), "Plan Changed")
		self.assertEqual(
			membership_status(1, start, end, D, plan_type="Visit Pack", visits_remaining=0), "Expired"
		)
		self.assertEqual(membership_status(0, start, end, D), "Draft")

	def test_member_status(self):
		self.assertEqual(member_status(["Expired", "Active"]), "Active")
		self.assertEqual(member_status(["Scheduled"]), "Prospect")
		self.assertEqual(member_status(["Plan Changed", "Expired"]), "Expired")

	def test_reminders_are_sent_once_and_late_ones_still_go(self):
		self.assertEqual(reminder_due(5, [7, 3, 1], 0), 7)
		self.assertIsNone(reminder_due(4, [7, 3, 1], 7))
		self.assertEqual(reminder_due(3, [7, 3, 1], 7), 3)
		self.assertIsNone(reminder_due(10, [7, 3, 1], 0))

	def test_renewal_start(self):
		self.assertEqual(renewal_start(date(2026, 3, 31), D), date(2026, 4, 1))
		self.assertEqual(renewal_start(date(2026, 1, 31), D), D)

	def test_plan_change_credit(self):
		# 31-day membership, 22 days left on 10 March
		self.assertEqual(plan_change_credit(62, "Time Based", date(2026, 3, 1), date(2026, 3, 31), D), 44.0)
		self.assertEqual(
			plan_change_credit(100, "Visit Pack", D, D, D, visits_included=10, visits_remaining=4), 40.0
		)
		self.assertEqual(
			plan_change_credit(62, "Time Based", date(2026, 3, 1), date(2026, 3, 31), date(2026, 5, 1)), 0.0
		)


class TestFreezes(UnitTestCase):
	plan = {"allow_freeze": 1, "max_freezes": 2, "min_freeze_days": 7, "max_freeze_days": 30}

	def problems(self, first, last, earlier=(), status="Active"):
		return [
			p[0]
			for p in freeze_problems(
				plan=self.plan,
				membership_status=status,
				membership_start=date(2026, 3, 1),
				membership_end=date(2026, 5, 31),
				first=first,
				last=last,
				today=D,
				earlier=list(earlier),
			)
		]

	def test_valid_freeze(self):
		self.assertEqual(self.problems(date(2026, 3, 15), date(2026, 3, 28)), [])

	def test_rules(self):
		self.assertIn("TOO_SHORT", self.problems(date(2026, 3, 15), date(2026, 3, 17)))
		self.assertIn("PAST", self.problems(date(2026, 3, 5), date(2026, 3, 20)))
		self.assertIn("OUTSIDE", self.problems(date(2026, 6, 5), date(2026, 6, 20)))
		earlier = [(date(2026, 4, 1), date(2026, 4, 20))]
		self.assertIn("TOO_LONG", self.problems(date(2026, 3, 15), date(2026, 3, 28), earlier))
		self.assertIn(
			"OVERLAP",
			self.problems(date(2026, 4, 10), date(2026, 4, 16), [(date(2026, 4, 12), date(2026, 4, 13))]),
		)
		self.assertIn(
			"TOO_MANY",
			self.problems(date(2026, 3, 15), date(2026, 3, 21), [(date(2026, 4, 1), date(2026, 4, 1))] * 2),
		)
		self.assertIn("STATUS", self.problems(date(2026, 3, 15), date(2026, 3, 28), status="Expired"))

	def test_window_and_status(self):
		self.assertEqual(
			freeze_window(date(2026, 3, 1), date(2026, 3, 20), date(2026, 3, 11)),
			(date(2026, 3, 1), date(2026, 3, 10)),
		)
		self.assertIsNone(freeze_window(date(2026, 3, 15), date(2026, 3, 20), date(2026, 3, 15)))
		self.assertEqual(freeze_status(1, date(2026, 3, 15), date(2026, 3, 20), D), "Scheduled")
		self.assertEqual(freeze_status(1, date(2026, 3, 1), date(2026, 3, 20), D), "Active")
		self.assertEqual(freeze_status(1, date(2026, 3, 1), date(2026, 3, 5), D), "Completed")


class TestCheckIn(UnitTestCase):
	def code(self, **overrides):
		return check_in_decision(ctx(**overrides))["code"]

	def test_allowed(self):
		result = check_in_decision(ctx())
		self.assertTrue(result["allowed"])
		self.assertFalse(result["counts_visit"])

	def test_opening_hours(self):
		self.assertEqual(self.code(now=datetime(2026, 3, 10, 23, 0)), "CLOSED_NOW")
		self.assertEqual(self.code(now=datetime(2026, 3, 15, 10, 0)), "CLOSED_NOW")  # Sunday
		self.assertTrue(is_open([], 0, datetime(2026, 3, 15, 3, 0)))
		self.assertEqual(next_opening(HOURS, 0, datetime(2026, 3, 14, 19, 0)), datetime(2026, 3, 16, 6, 0))

	def test_membership_states(self):
		self.assertEqual(self.code(membership=None), "NO_MEMBERSHIP")
		self.assertEqual(self.code(membership={**ACTIVE, "status": "Frozen"}), "FROZEN")
		self.assertEqual(self.code(membership={**ACTIVE, "status": "Expired"}), "EXPIRED")
		self.assertEqual(self.code(membership={**ACTIVE, "status": "Draft"}), "AWAITING_PAYMENT")
		visits_gone = {**ACTIVE, "status": "Expired", "plan_type": "Visit Pack", "visits_remaining": 0}
		self.assertEqual(self.code(membership=visits_gone), "NO_VISITS")

	def test_rules_in_order(self):
		self.assertEqual(self.code(blocked=1, closure="Holiday"), "BLOCKED")
		self.assertEqual(self.code(waiver_signed=0), "WAIVER")
		overdue = {**ACTIVE, "outstanding": 50, "payment_due_date": date(2026, 3, 8)}
		self.assertEqual(self.code(membership=overdue), "OVERDUE")
		self.assertEqual(self.code(membership={**overdue, "payment_due_date": date(2026, 3, 12)}), "OK")
		self.assertEqual(self.code(plan={**PLAN, "all_branches": 0, "branches": ["Uptown"]}), "BRANCH")
		self.assertEqual(self.code(zone="Spa", zone_open_to_all=0), "ZONE")
		self.assertEqual(
			self.code(zone="Spa", zone_open_to_all=0, plan={**PLAN, "extra_zones": ["Spa"]}), "OK"
		)
		self.assertEqual(self.code(plan={**PLAN, "access_from": "10:00", "access_to": "16:00"}), "HOURS")
		self.assertEqual(self.code(plan={**PLAN, "max_visits_per_day": 1}, visits_today=1), "DAILY_LIMIT")
		self.assertEqual(self.code(enforce_occupancy=1, inside=50, max_occupancy=50), "FULL")

	def test_access_hours_over_midnight(self):
		self.assertTrue(within_access_hours("22:00", "06:00", "23:30"))
		self.assertFalse(within_access_hours("22:00", "06:00", "12:00"))

	def test_alerts(self):
		codes = [
			a[0]
			for a in check_in_alerts(
				{
					"now": datetime(2026, 3, 27, 9, 0),
					"membership": ACTIVE,
					"outstanding": 20,
					"date_of_birth": date(1990, 3, 27),
					"health_flag": "Clearance Needed",
				}
			)
		]
		self.assertEqual(codes, ["EXPIRING", "DUE", "BIRTHDAY", "HEALTH"])

	def test_parse_scan(self):
		token = "0123456789abcdef0123456789abcdef"
		self.assertEqual(parse_scan("GYMPULSE:" + token.upper()), ("token", token))
		self.assertEqual(parse_scan("https://gym.example/x?m=" + token), ("token", token))
		self.assertEqual(parse_scan("mem-00012"), ("member", "MEM-00012"))
		self.assertEqual(parse_scan("+92 300 1234567"), ("phone", "923001234567"))
		self.assertEqual(parse_scan("Ali"), ("search", "Ali"))

	def test_door_token_rotates_and_expires(self):
		secret, now = "s3cret", 1_800_000_000
		token = door_token(secret, "DT", None, now // 30)
		self.assertTrue(door_token_valid(secret, "DT", None, token, now + 60, 30))
		self.assertFalse(door_token_valid(secret, "DT", None, token, now + 600, 30))
		self.assertFalse(door_token_valid(secret, "UP", None, token, now, 30))
		self.assertFalse(door_token_valid("other", "DT", None, token, now, 30))


class TestClasses(UnitTestCase):
	def test_schedule_dates(self):
		days = schedule_dates(
			["Monday", "Wednesday"], date(2026, 3, 1), None, D, date(2026, 3, 20), [date(2026, 3, 16)]
		)
		self.assertEqual(days, [date(2026, 3, 11), date(2026, 3, 18)])

	def test_booking_window(self):
		now = datetime(2026, 3, 10, 9, 0)
		self.assertEqual(booking_window_problem(now - timedelta(minutes=1), now, 7, 15)[0], "STARTED")
		self.assertEqual(booking_window_problem(now + timedelta(minutes=10), now, 7, 15)[0], "CLOSED")
		self.assertIsNone(booking_window_problem(now + timedelta(minutes=10), now, 7, 15, staff=True))
		self.assertEqual(booking_window_problem(now + timedelta(days=9), now, 7, 15)[0], "TOO_EARLY")
		self.assertIsNone(booking_window_problem(now + timedelta(days=2), now, 7, 15))

	def test_capacity_and_waitlist(self):
		self.assertEqual(booking_outcome(9, 10, 0, 1, 3), "Booked")
		self.assertEqual(booking_outcome(10, 10, 2, 1, 3), "Waitlisted")
		self.assertIsNone(booking_outcome(10, 10, 3, 1, 3))
		self.assertIsNone(booking_outcome(10, 10, 0, 0, 3))

	def test_cancellation_and_promotion(self):
		start = datetime(2026, 3, 10, 18, 0)
		self.assertEqual(cancellation_outcome(start, datetime(2026, 3, 10, 12, 0), 2), "Cancelled")
		self.assertEqual(cancellation_outcome(start, datetime(2026, 3, 10, 17, 0), 2), "Late Cancel")
		self.assertIsNone(cancellation_outcome(start, datetime(2026, 3, 10, 18, 5), 2))
		self.assertTrue(can_promote_waitlist(start, datetime(2026, 3, 10, 16, 0), 60))
		self.assertFalse(can_promote_waitlist(start, datetime(2026, 3, 10, 17, 30), 60))

	def test_no_show_ban(self):
		strikes = [date(2026, 3, 1), date(2026, 3, 4), date(2026, 3, 8)]
		self.assertEqual(booking_ban_until(strikes, D, 3, 30, 7), date(2026, 3, 15))
		self.assertIsNone(booking_ban_until(strikes[:2], D, 3, 30, 7))
		self.assertIsNone(booking_ban_until(strikes, date(2026, 3, 20), 3, 30, 7))
		self.assertIsNone(booking_ban_until(strikes, D, 0, 30, 7))


class TestCoaching(UnitTestCase):
	def test_trainer_hours(self):
		rows = [("Tuesday", "07:00", "12:00")]
		self.assertTrue(trainer_available(rows, D, "08:00", "09:00"))
		self.assertFalse(trainer_available(rows, D, "11:30", "12:30"))
		self.assertFalse(trainer_available(rows, D + timedelta(days=1), "08:00", "09:00"))
		self.assertTrue(trainer_available([], D, "05:00", "06:00"))

	def test_pt_subscription_and_pay(self):
		self.assertEqual(pt_subscription_status(1, 10, 10, D, D), "Used Up")
		self.assertEqual(pt_subscription_status(1, 10, 3, date(2026, 3, 9), D), "Expired")
		self.assertEqual(pt_subscription_status(1, 10, 3, D, D), "Active")
		self.assertEqual(pt_pay(50, "Percent of Session Value", 40), 20.0)
		self.assertEqual(pt_pay(50, "Fixed per Session", 15), 15.0)

	def test_body_metrics(self):
		self.assertEqual(bmi(80, 180), 24.7)
		self.assertEqual(bmi_category(24.7), "Healthy Weight")
		self.assertEqual(bmi_category(31), "Obese")
		self.assertEqual(bmr(80, 180, 30, "Male"), 1780)
		self.assertEqual(blood_pressure_category(118, 76), "Normal")
		self.assertEqual(blood_pressure_category(135, 70), "High (Stage 1)")
		self.assertEqual(blood_pressure_category(150, 95), "High (Stage 2)")


class TestRetention(UnitTestCase):
	def test_churn_risk(self):
		args = {
			"member_days": 200,
			"visits_recent": 8,
			"visits_before": 8,
			"days_left": 60,
			"renewed": False,
			"auto_renew": False,
			"frozen": False,
			"overdue": False,
			"no_shows": 0,
		}
		self.assertEqual(churn_risk(days_since_visit=1, **args)[1], "Low")
		self.assertEqual(churn_risk(days_since_visit=12, **args)[1], "Medium")
		score, level, reasons = churn_risk(
			days_since_visit=25, **{**args, "visits_recent": 1, "days_left": 5}
		)
		self.assertEqual((score, level), (80, "High"))
		self.assertEqual([r[0] for r in reasons], ["ABSENT", "DROP", "EXPIRING"])

	def test_merge_intervals(self):
		rows = [(date(2026, 1, 1), date(2026, 1, 31)), (date(2026, 2, 10), date(2026, 3, 9))]
		self.assertEqual(len(merge_intervals(rows, 0)), 2)
		self.assertEqual(merge_intervals(rows, 14), [(date(2026, 1, 1), date(2026, 3, 9))])

	def test_churn_by_month(self):
		members = {
			"stays": [(date(2025, 12, 1), date(2026, 3, 31))],
			"leaves": [(date(2025, 12, 1), date(2026, 1, 31))],
			"renews_late": [(date(2025, 12, 1), date(2026, 1, 15)), (date(2026, 1, 25), date(2026, 3, 31))],
			"joins": [(date(2026, 1, 10), date(2026, 2, 9))],
		}
		january = churn_by_month(members, [date(2026, 1, 1)], 14, D)[0]
		self.assertEqual((january["active_start"], january["new"], january["churned"]), (3, 1, 1))
		self.assertEqual(january["churn_rate"], 25.0)
		february = churn_by_month(members, [date(2026, 2, 1)], 14, D)[0]
		self.assertEqual(february["churned"], 1)  # "joins" ended on 9 February

	def test_weekly_streak(self):
		visits = [D, D - timedelta(days=7), D - timedelta(days=14), D - timedelta(days=35)]
		self.assertEqual(weekly_streak(visits, D), 3)
		self.assertEqual(weekly_streak([D - timedelta(days=7)], D), 1)
		self.assertEqual(weekly_streak([], D), 0)


class TestAccessAndProgress(UnitTestCase):
	WINDOWS: ClassVar[list] = [(date(2026, 3, 1), date(2026, 3, 15)), (date(2026, 3, 10), date(2026, 3, 31))]

	def test_month_bounds(self):
		self.assertEqual(month_bounds(date(2028, 2, 10)), (date(2028, 2, 1), date(2028, 2, 29)))

	def test_downgrade(self):
		self.assertTrue(is_downgrade(100, 80))
		self.assertFalse(is_downgrade(100, 100))

	def test_freeze_windows(self):
		self.assertTrue(is_frozen_on(date(2026, 3, 12), self.WINDOWS))
		self.assertFalse(is_frozen_on(date(2026, 4, 1), self.WINDOWS))
		self.assertEqual(frozen_until(date(2026, 3, 12), self.WINDOWS), date(2026, 3, 31))
		self.assertIsNone(frozen_until(date(2026, 2, 1), self.WINDOWS))

	def test_branch_and_zone_rules(self):
		self.assertTrue(branch_allowed({"all_branches": 1}, "North"))
		self.assertTrue(branch_allowed({"branches": ["North"]}, "North"))
		self.assertFalse(branch_allowed({"branches": ["South"]}, "North"))
		self.assertTrue(zone_allowed({}, None, False))
		self.assertTrue(zone_allowed({}, "Pool", True))
		self.assertTrue(zone_allowed({"extra_zones": ["Pool"]}, "Pool", False))
		self.assertFalse(zone_allowed({}, "Pool", False))

	def test_repeat_scans_and_door_codes(self):
		last = datetime(2026, 5, 1, 7, 0)
		self.assertTrue(is_repeat_scan(last, datetime(2026, 5, 1, 7, 4), 5))
		self.assertFalse(is_repeat_scan(last, datetime(2026, 5, 1, 7, 6), 5))
		self.assertFalse(is_repeat_scan(None, last, 5))
		self.assertEqual(door_window(95, 30), 3)
		self.assertEqual(door_window(95, 1), 19)  # rotation is at least 5 seconds

	def test_body_and_progress_figures(self):
		self.assertEqual(body_composition(80, 25), (20.0, 60.0))
		self.assertEqual(body_composition(80, None), (None, None))
		self.assertEqual(ratio(3, 4), 0.75)
		self.assertIsNone(ratio(3, 0))
		self.assertEqual(change(78.4, 80), -1.6)
		self.assertIsNone(change(None, 80))
		self.assertEqual(hour_label(7), "07:00")
