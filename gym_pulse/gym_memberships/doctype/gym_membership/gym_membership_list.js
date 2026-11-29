// Copyright (c) 2026, Usama Abdullah and contributors
// For license information, please see license.txt

frappe.listview_settings["Gym Membership"] = {
	add_fields: ["status", "payment_status", "docstatus"],
	get_indicator(doc) {
		return gym.indicator(doc.status);
	},
};
