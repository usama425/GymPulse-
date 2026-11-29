from frappe import _


def get_data():
	return {
		"fieldname": "plan",
		"non_standard_fieldnames": {"Gym Member": "current_plan"},
		"transactions": [{"label": _("Sales"), "items": ["Gym Membership", "Gym Member"]}],
	}
