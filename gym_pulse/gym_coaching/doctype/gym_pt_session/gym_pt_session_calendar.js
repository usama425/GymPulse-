// Copyright (c) 2026, Usama Abdullah and contributors
// For license information, please see license.txt

frappe.views.calendar["Gym PT Session"] = {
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
		{ fieldtype: "Link", fieldname: "trainer", options: "Gym Trainer", label: __("Trainer") },
		{ fieldtype: "Link", fieldname: "member", options: "Gym Member", label: __("Member") },
	],
	update_event_method: "gym_pulse.api.move_pt_session",
	get_events_method: "frappe.desk.calendar.get_events",
};
