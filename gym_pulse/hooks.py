app_name = "gym_pulse"
app_title = "GymPulse"
app_publisher = "Usama Abdullah"
app_description = "Fitness club management on Frappe: memberships with freeze, upgrade and renewal, QR code check-in (kiosk and rotating door code), class timetable with capacity and waitlists, personal training, body assessments, member portal and churn analytics (ERPNext optional)"
app_email = "uabdullah425@gmail.com"
app_license = "MIT"
required_apps = ["frappe"]

add_to_apps_screen = [
	{
		"name": "gym_pulse",
		"logo": "/assets/gym_pulse/images/gympulse-logo.svg",
		"title": "GymPulse",
		"route": "/desk/gympulse",
		"has_permission": "gym_pulse.utils.permissions.has_app_permission",
	}
]

# Assets
app_include_css = "/assets/gym_pulse/css/gym_pulse.css"
app_include_js = "/assets/gym_pulse/js/gym_pulse.js"
web_include_css = "/assets/gym_pulse/css/gym_pulse_web.css"

# Installation
after_install = "gym_pulse.install.after_install"
after_migrate = "gym_pulse.install.after_migrate"
before_uninstall = "gym_pulse.install.before_uninstall"
before_tests = "gym_pulse.install.before_tests"

# Website: members land in their member area after logging in
role_home_page = {"Gym Member": "my-gym"}
portal_menu_items = [
	{"title": "My Gym", "route": "/my-gym", "role": "Gym Member"},
	{"title": "Class Timetable", "route": "/gym-classes", "role": "Gym Member"},
]

calendars = ["Gym Class Session", "Gym PT Session"]

# A trainer without a wider role only sees their own personal training sessions and workout plans
permission_query_conditions = {
	"Gym PT Session": "gym_pulse.utils.permissions.pt_session_query",
	"Gym Workout Plan": "gym_pulse.utils.permissions.workout_plan_query",
}
has_permission = {
	"Gym PT Session": "gym_pulse.utils.permissions.own_trainer_permission",
	"Gym Workout Plan": "gym_pulse.utils.permissions.own_trainer_permission",
}

# Optional ERPNext accounting: a cancelled / deleted Journal Entry frees its Gym Payment
doc_events = {
	"Journal Entry": {
		"on_cancel": "gym_pulse.utils.accounting.on_journal_entry_cancel",
		"on_trash": "gym_pulse.utils.accounting.on_journal_entry_trash",
	},
}

scheduler_events = {
	"cron": {
		# finish classes that have ended (no-shows, waitlists) and send class reminders
		"*/15 * * * *": ["gym_pulse.tasks.process_class_sessions"],
	},
	"hourly": [
		"gym_pulse.tasks.auto_check_out",
	],
	"daily": [
		# statuses, renewals, reminders, timetable, churn scores and greetings, in that order
		"gym_pulse.tasks.daily_maintenance",
	],
}

jinja = {
	"methods": [
		"gym_pulse.utils.jinja.gym_settings",
		"gym_pulse.utils.jinja.member_qr",
		"gym_pulse.utils.jinja.money_in_words",
		"gym_pulse.utils.jinja.short_time",
		"gym_pulse.utils.jinja.plan_terms",
		"gym_pulse.utils.jinja.workout_days",
		"gym_pulse.utils.jinja.assessment_rows",
	],
}
