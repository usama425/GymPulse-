from frappe import _


def get_data():
	return {
		"fieldname": "branch",
		"transactions": [
			{"label": _("Setup"), "items": ["Gym Studio", "Gym Class Schedule"]},
			{"label": _("Activity"), "items": ["Gym Class Session", "Gym Check In", "Gym Membership"]},
		],
	}
