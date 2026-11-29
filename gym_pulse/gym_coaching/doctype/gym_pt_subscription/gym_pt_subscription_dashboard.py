from frappe import _


def get_data():
	return {
		"fieldname": "subscription",
		"non_standard_fieldnames": {"Gym Payment": "reference_name"},
		"dynamic_links": {"reference_name": ["Gym PT Subscription", "reference_doctype"]},
		"transactions": [{"label": _("Use and Payments"), "items": ["Gym PT Session", "Gym Payment"]}],
	}
