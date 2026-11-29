// Copyright (c) 2026, Usama Abdullah and contributors
// For license information, please see license.txt

frappe.listview_settings["Gym Class Session"] = {
	add_fields: ["status", "spots_left", "waitlist_count"],
	get_indicator(doc) {
		if (doc.status === "Scheduled" && doc.spots_left === 0) return [__("Full"), "orange", "spots_left,=,0"];
		return gym.indicator(doc.status);
	},
};
