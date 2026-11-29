from frappe import _


def get_data():
	return {
		"fieldname": "schedule",
		"transactions": [{"label": _("Sessions"), "items": ["Gym Class Session"]}],
	}
