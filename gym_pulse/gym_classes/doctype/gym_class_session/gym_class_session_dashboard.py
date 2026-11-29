from frappe import _


def get_data():
	return {
		"fieldname": "session",
		"transactions": [{"label": _("Bookings"), "items": ["Gym Class Booking"]}],
	}
