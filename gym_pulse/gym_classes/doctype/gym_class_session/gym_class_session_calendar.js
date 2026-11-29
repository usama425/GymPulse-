// Copyright (c) 2026, Usama Abdullah and contributors
// For license information, please see license.txt

frappe.views.calendar["Gym Class Session"] = {
	field_map: {
		start: "starts_at",
		end: "ends_at",
		id: "name",
		title: "title",
		color: "color",
	},
	gantt: false,
	order_by: "starts_at",
	filters: [
		{ fieldtype: "Link", fieldname: "branch", options: "Gym Branch", label: __("Branch") },
		{ fieldtype: "Link", fieldname: "trainer", options: "Gym Trainer", label: __("Trainer") },
		{ fieldtype: "Link", fieldname: "class_type", options: "Gym Class Type", label: __("Class") },
	],
	update_event_method: "gym_pulse.api.move_session",
	get_events_method: "frappe.desk.calendar.get_events",
};
