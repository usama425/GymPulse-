from frappe import _


def get_data():
	return {
		"fieldname": "membership",
		"non_standard_fieldnames": {"Gym Payment": "reference_name"},
		"dynamic_links": {"reference_name": ["Gym Membership", "reference_doctype"]},
		"transactions": [
			{"label": _("Freezes and Payments"), "items": ["Gym Membership Freeze", "Gym Payment"]},
			{"label": _("Use"), "items": ["Gym Check In", "Gym Class Booking"]},
		],
	}
