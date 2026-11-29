import frappe
from frappe import _
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from gym_pulse.utils.settings import erpnext_installed

ROLES = (("Gym Manager", 1), ("Gym Front Desk", 1), ("Gym Trainer", 1), ("Gym Member", 0))

BRANCH, BRANCH_CODE = "Main Branch", "MB"
WEEKDAY_HOURS = [
	(day, "06:00:00", "22:00:00") for day in ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday")
]
WEEKEND_HOURS = [("Saturday", "08:00:00", "20:00:00"), ("Sunday", "08:00:00", "18:00:00")]

ZONES = [
	# name, open to every plan, description
	("Gym Floor", 1, "Cardio machines, free weights and strength equipment."),
	("Group Studio", 1, "Group classes."),
	("Swimming Pool", 0, "25 m pool. Premium plans only."),
	("Spa and Sauna", 0, "Sauna, steam room and jacuzzi. Premium plans only."),
]

PAYMENT_MODES = [
	("Cash", "Cash", 0, 1),
	("Card", "Card", 1, 2),
	("Bank Transfer", "Bank Transfer", 1, 3),
	("Online", "Online", 1, 4),
]

CLASS_TYPES = [
	# name, category, intensity, minutes, capacity, colour, calories, description
	(
		"Spin Cycle",
		"Cycling",
		"High",
		45,
		20,
		"#2563eb",
		500,
		"Indoor cycling to music: hills, sprints and intervals.",
	),
	(
		"HIIT Blast",
		"HIIT",
		"Very High",
		30,
		18,
		"#dc2626",
		400,
		"Short, sharp intervals that get your heart rate up.",
	),
	(
		"Power Yoga",
		"Mind and Body",
		"Moderate",
		60,
		20,
		"#16a34a",
		250,
		"Flowing yoga for strength, balance and flexibility.",
	),
	(
		"Pilates Core",
		"Mind and Body",
		"Moderate",
		45,
		16,
		"#9333ea",
		220,
		"Mat Pilates focused on the core and posture.",
	),
	(
		"Body Pump",
		"Strength",
		"High",
		55,
		24,
		"#ea580c",
		450,
		"Barbell workout for every major muscle group.",
	),
	("Zumba", "Dance", "Moderate", 50, 25, "#db2777", 400, "Latin-inspired dance fitness party."),
	(
		"Boxing Fit",
		"Martial Arts",
		"High",
		45,
		16,
		"#475569",
		500,
		"Pads, gloves and bag work for fitness, no sparring.",
	),
	("Aqua Fit", "Aquatics", "Low", 45, 15, "#0891b2", 300, "Low-impact workout in the pool."),
]

PLANS = [
	{
		"plan_name": "Monthly Standard",
		"price": 50,
		"joining_fee": 25,
		"duration_value": 1,
		"duration_unit": "Months",
		"class_access": "All Classes",
		"classes_per_month": 8,
		"color": "#2563eb",
		"sort_order": 2,
		"description": "Full gym access with 8 group classes a month.",
		"features": "Gym floor, 6am to 10pm\n8 group classes a month\nFree fitness assessment",
	},
	{
		"plan_name": "Premium Monthly",
		"price": 85,
		"joining_fee": 25,
		"duration_value": 1,
		"duration_unit": "Months",
		"class_access": "All Classes",
		"color": "#7c3aed",
		"sort_order": 3,
		"extra_zones": ["Swimming Pool", "Spa and Sauna"],
		"description": "Everything, including the pool and spa, with unlimited classes.",
		"features": "Unlimited group classes\nSwimming pool\nSpa and sauna\nFree fitness assessment",
	},
	{
		"plan_name": "Off-Peak",
		"price": 35,
		"joining_fee": 25,
		"duration_value": 1,
		"duration_unit": "Months",
		"access_from": "10:00:00",
		"access_to": "16:00:00",
		"max_visits_per_day": 1,
		"class_access": "No Classes",
		"color": "#0d9488",
		"sort_order": 4,
		"description": "Daytime gym access at a lower price.",
		"features": "Gym floor, 10am to 4pm\nOne visit a day",
	},
	{
		"plan_name": "Annual Standard",
		"price": 500,
		"joining_fee": 0,
		"duration_value": 1,
		"duration_unit": "Years",
		"class_access": "All Classes",
		"classes_per_month": 8,
		"max_freezes": 3,
		"max_freeze_days": 90,
		"color": "#1d4ed8",
		"sort_order": 5,
		"description": "Twelve months for the price of ten, no joining fee.",
		"features": "Everything in Monthly Standard\nNo joining fee\nFreeze up to 90 days",
	},
	{
		"plan_name": "10-Visit Pack",
		"plan_type": "Visit Pack",
		"price": 80,
		"visits_included": 10,
		"validity_days": 90,
		"max_visits_per_day": 1,
		"class_access": "No Classes",
		"allow_freeze": 0,
		"color": "#ca8a04",
		"sort_order": 6,
		"description": "Ten gym visits to use within 90 days.",
		"features": "10 visits\nValid 90 days\nNo commitment",
	},
	{
		"plan_name": "Free Trial",
		"plan_type": "Visit Pack",
		"price": 0,
		"visits_included": 1,
		"validity_days": 7,
		"is_trial": 1,
		"class_access": "All Classes",
		"classes_per_month": 1,
		"allow_freeze": 0,
		"color": "#16a34a",
		"sort_order": 1,
		"description": "Try us free: one visit and one class within a week.",
		"features": "One gym visit\nOne group class\nNo payment needed",
	},
]

PT_PACKAGES = [
	("Personal Training - 5 Sessions", 5, 60, 200),
	("Personal Training - 10 Sessions", 10, 90, 380),
]

EXERCISES = [
	("Barbell Back Squat", "Legs", "Barbell", "Intermediate"),
	("Goblet Squat", "Legs", "Kettlebell", "Beginner"),
	("Romanian Deadlift", "Legs", "Barbell", "Intermediate"),
	("Walking Lunge", "Legs", "Dumbbells", "Beginner"),
	("Leg Press", "Legs", "Machine", "Beginner"),
	("Hip Thrust", "Glutes", "Barbell", "Intermediate"),
	("Bench Press", "Chest", "Barbell", "Intermediate"),
	("Push-up", "Chest", "Bodyweight", "Beginner"),
	("Dumbbell Fly", "Chest", "Dumbbells", "Beginner"),
	("Lat Pulldown", "Back", "Cable", "Beginner"),
	("Seated Cable Row", "Back", "Cable", "Beginner"),
	("Pull-up", "Back", "Bodyweight", "Advanced"),
	("Overhead Press", "Shoulders", "Barbell", "Intermediate"),
	("Lateral Raise", "Shoulders", "Dumbbells", "Beginner"),
	("Biceps Curl", "Arms", "Dumbbells", "Beginner"),
	("Triceps Pushdown", "Arms", "Cable", "Beginner"),
	("Plank", "Core", "Bodyweight", "Beginner"),
	("Dead Bug", "Core", "Bodyweight", "Beginner"),
	("Kettlebell Swing", "Full Body", "Kettlebell", "Intermediate"),
	("Burpee", "Full Body", "Bodyweight", "Intermediate"),
	("Rowing Machine Intervals", "Cardio", "Cardio Machine", "Beginner"),
	("Treadmill Incline Walk", "Cardio", "Cardio Machine", "Beginner"),
]

WAIVER = """<p><b>Assumption of risk.</b> I understand that exercise involves a risk of injury. I confirm that I am in good health and will tell the staff about any medical condition, injury or medication that could affect my training.</p>
<p><b>Rules.</b> I will follow the staff's instructions and the gym rules, use the equipment safely and wipe it down after use, and bring my membership card or QR code on every visit. My membership is personal and cannot be shared.</p>
<p><b>Release.</b> I release the gym, its owners and staff from liability for injury or loss, except where it is caused by their negligence.</p>
<p><b>Payments and cancellation.</b> Membership fees are due on the start date. Freezes, renewals and plan changes follow the terms of my plan.</p>"""


def get_custom_fields() -> dict:
	"""Accounting fields added to GymPulse's own DocTypes when ERPNext is installed."""

	def account(fieldname, label, after, description=None):
		field = {
			"fieldname": fieldname,
			"fieldtype": "Link",
			"label": label,
			"options": "Account",
			"insert_after": after,
		}
		if description:
			field["description"] = description
		return field

	return {
		"GymPulse Settings": [
			{
				"fieldname": "accounting_tab",
				"fieldtype": "Tab Break",
				"label": "Accounting",
				"insert_after": "send_payment_receipts",
			},
			{
				"fieldname": "accounting_section",
				"fieldtype": "Section Break",
				"label": "ERPNext",
				"insert_after": "accounting_tab",
				"description": "Each submitted Gym Payment becomes a draft Journal Entry for your accountant to review.",
			},
			{
				"fieldname": "post_payments_to_erpnext",
				"fieldtype": "Check",
				"label": "Post Payments to ERPNext",
				"insert_after": "accounting_section",
			},
			{
				"fieldname": "company",
				"fieldtype": "Link",
				"label": "Company",
				"options": "Company",
				"insert_after": "post_payments_to_erpnext",
			},
			{
				"fieldname": "cost_center",
				"fieldtype": "Link",
				"label": "Cost Center",
				"options": "Cost Center",
				"insert_after": "company",
			},
			{"fieldname": "accounting_column", "fieldtype": "Column Break", "insert_after": "cost_center"},
			account("membership_income_account", "Membership Income Account", "accounting_column"),
			account("pt_income_account", "Personal Training Income Account", "membership_income_account"),
			account(
				"tax_account",
				"Tax Account",
				"pt_income_account",
				"Credited with the tax inside each payment.",
			),
		],
		"Gym Payment Mode": [
			account(
				"account",
				"Account",
				"requires_reference",
				"Debited with payments taken this way (cash, bank, card clearing).",
			)
		],
		"Gym Payment": [
			{
				"fieldname": "journal_entry",
				"fieldtype": "Link",
				"label": "Journal Entry",
				"options": "Journal Entry",
				"insert_after": "received_by",
				"read_only": 1,
				"no_copy": 1,
				"allow_on_submit": 1,
			}
		],
	}


def sync_custom_fields():
	if erpnext_installed():
		create_custom_fields(get_custom_fields(), update=True)


def after_install():
	create_roles()
	create_masters()
	setup_settings()
	sync_custom_fields()
	frappe.db.commit()
	print(_("GymPulse installed. Open /desk/gympulse to get started."))


def after_migrate():
	# ERPNext may be installed after GymPulse, so (re)apply the accounting fields on every migrate.
	sync_custom_fields()


def before_tests():
	frappe.clear_cache()
	after_install()


def before_uninstall():
	for doctype, fields in get_custom_fields().items():
		for field in fields:
			frappe.db.delete("Custom Field", {"dt": doctype, "fieldname": field["fieldname"]})


def create_roles():
	for role, desk_access in ROLES:
		if not frappe.db.exists("Role", role):
			frappe.get_doc({"doctype": "Role", "role_name": role, "desk_access": desk_access}).insert(
				ignore_permissions=True
			)


def _insert(doctype: str, name: str, values: dict):
	if not frappe.db.exists(doctype, name):
		frappe.get_doc({"doctype": doctype, **values}).insert(ignore_permissions=True)


def create_masters():
	if not frappe.db.count("Gym Branch"):
		_insert(
			"Gym Branch",
			BRANCH,
			{
				"branch_name": BRANCH,
				"branch_code": BRANCH_CODE,
				"max_occupancy": 120,
				"opening_hours": [
					{"weekday": d, "opens": o, "closes": c} for d, o, c in WEEKDAY_HOURS + WEEKEND_HOURS
				],
			},
		)
		_insert(
			"Gym Studio",
			"Studio 1",
			{"studio_name": "Studio 1", "branch": BRANCH, "capacity": 25, "zone": None},
		)
	for name, open_to_all, description in ZONES:
		_insert(
			"Gym Zone",
			name,
			{"zone_name": name, "open_to_all_plans": open_to_all, "description": description},
		)
	for name, mode_type, reference, order in PAYMENT_MODES:
		_insert(
			"Gym Payment Mode",
			name,
			{"mode_name": name, "mode_type": mode_type, "requires_reference": reference, "sort_order": order},
		)
	for name, category, intensity, minutes, capacity, colour, calories, description in CLASS_TYPES:
		_insert(
			"Gym Class Type",
			name,
			{
				"class_name": name,
				"category": category,
				"intensity": intensity,
				"default_duration": minutes,
				"default_capacity": capacity,
				"color": colour,
				"calories": calories,
				"description": description,
			},
		)
	for plan in PLANS:
		values = {key: value for key, value in plan.items() if key != "extra_zones"}
		values["extra_zones"] = [{"zone": zone} for zone in plan.get("extra_zones", [])]
		_insert("Gym Membership Plan", plan["plan_name"], values)
	for name, sessions, days, price in PT_PACKAGES:
		_insert(
			"Gym PT Package",
			name,
			{
				"package_name": name,
				"sessions": sessions,
				"validity_days": days,
				"price": price,
				"session_minutes": 60,
			},
		)
	for name, muscle, equipment, level in EXERCISES:
		_insert(
			"Gym Exercise",
			name,
			{"exercise_name": name, "muscle_group": muscle, "equipment": equipment, "level": level},
		)


def setup_settings():
	settings = frappe.get_single("GymPulse Settings")
	for df in settings.meta.fields:
		if (
			df.default
			and df.fieldtype not in ("Section Break", "Column Break", "Tab Break", "Check")
			and settings.get(df.fieldname) in (None, "", 0)
		):
			settings.set(df.fieldname, df.default)
	if not settings.default_branch:
		settings.default_branch = frappe.db.get_value(
			"Gym Branch", {"is_active": 1}, "name", order_by="creation asc"
		)
	if not settings.waiver_text:
		settings.waiver_text = WAIVER
	settings.flags.ignore_mandatory = True
	settings.flags.ignore_permissions = True
	settings.save()
