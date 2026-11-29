// Copyright (c) 2026, Usama Abdullah and contributors
// For license information, please see license.txt

frappe.ui.form.on("GymPulse Settings", {
	refresh(frm) {
		frm.add_custom_button(__("Load Sample Data"), () => {
			frappe.confirm(
				__("Create a sample two-branch gym with 30 members, six weeks of check-ins, classes, personal training and payments? This only works while there are no members."),
				() => frappe.xcall("gym_pulse.api.load_sample_data").then((message) => frappe.msgprint(message))
			);
		});
		frm.add_custom_button(__("Reset Door Code Secret"), () =>
			frappe.confirm(__("Every door code shown so far stops working at once. Continue?"), () =>
				frm.call("reset_door_secret").then(() => frappe.show_alert({ message: __("New secret saved"), indicator: "green" }))
			)
		);
		frm.add_custom_button(__("Open Website Plans"), () => window.open("/gym-plans"));
	},
});
