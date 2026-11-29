from frappe import _


def get_data():
	return {
		"fieldname": "trainer",
		"transactions": [
			{"label": _("Classes"), "items": ["Gym Class Schedule", "Gym Class Session"]},
			{"label": _("Personal Training"), "items": ["Gym PT Subscription", "Gym PT Session"]},
			{"label": _("Members"), "items": ["Gym Body Assessment", "Gym Workout Plan"]},
		],
	}
