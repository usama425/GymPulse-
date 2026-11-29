// Copyright (c) 2026, Usama Abdullah and contributors
// For license information, please see license.txt

frappe.listview_settings["Gym Member"] = {
	add_fields: ["status", "blocked", "churn_risk"],
	get_indicator(doc) {
		if (doc.blocked) return [__("Blocked"), "red", "blocked,=,1"];
		return gym.indicator(doc.status);
	},
};
