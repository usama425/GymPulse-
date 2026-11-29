// Copyright (c) 2026, Usama Abdullah and contributors
// For license information, please see license.txt

frappe.listview_settings["Gym Check In"] = {
	add_fields: ["result", "check_out_time"],
	get_indicator(doc) {
		if (doc.result === "Denied") return [__("Denied"), "red", "result,=,Denied"];
		return doc.check_out_time ? [__("Left"), "gray", "result,=,Allowed"] : [__("Inside"), "green", "result,=,Allowed"];
	},
	onload(listview) {
		listview.page.add_inner_button(__("Check-In Kiosk"), () => frappe.set_route("gym-check-in-kiosk"));
	},
};
