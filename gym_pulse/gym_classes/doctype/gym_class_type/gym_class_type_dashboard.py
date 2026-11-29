from frappe import _


def get_data():
	return {
		"fieldname": "class_type",
		"transactions": [
			{
				"label": _("Timetable"),
				"items": ["Gym Class Schedule", "Gym Class Session", "Gym Class Booking"],
			}
		],
	}
