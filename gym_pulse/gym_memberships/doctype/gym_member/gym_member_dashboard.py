from frappe import _


def get_data():
	return {
		"fieldname": "member",
		"non_standard_fieldnames": {"Gym Member": "referred_by"},
		"transactions": [
			{"label": _("Membership"), "items": ["Gym Membership", "Gym Membership Freeze", "Gym Payment"]},
			{"label": _("Visits and Classes"), "items": ["Gym Check In", "Gym Class Booking"]},
			{
				"label": _("Coaching"),
				"items": ["Gym PT Subscription", "Gym PT Session", "Gym Body Assessment", "Gym Workout Plan"],
			},
			{"label": _("Referred"), "items": ["Gym Member"]},
		],
	}
