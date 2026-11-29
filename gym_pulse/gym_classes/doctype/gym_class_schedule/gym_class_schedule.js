// Copyright (c) 2026, Usama Abdullah and contributors
// For license information, please see license.txt

frappe.ui.form.on("Gym Class Schedule", {
	setup(frm) {
		frm.set_query("studio", () => ({ filters: { branch: frm.doc.branch, is_active: 1 } }));
		frm.set_query("trainer", () => ({ filters: { status: "Active" } }));
	},
	class_type(frm) {
		if (!frm.doc.class_type) return;
		frappe.db.get_value("Gym Class Type", frm.doc.class_type, ["default_duration", "default_capacity"]).then(({ message }) => {
			if (!frm.doc.duration) frm.set_value("duration", message.default_duration);
			if (!frm.doc.capacity) frm.set_value("capacity", message.default_capacity);
		});
	},
	refresh(frm) {
		if (frm.is_new()) return;
		frm.add_custom_button(__("Update Upcoming Sessions"), () =>
			frm.call("update_upcoming_sessions").then(({ message }) => {
				const failed = message.failed.length ? `<br><br>${message.failed.map(gym.escape).join("<br>")}` : "";
				frappe.msgprint(
					__("{0} updated, {1} removed, {2} created.", [message.updated, message.removed, message.created]) + failed,
					__("Upcoming Sessions")
				);
			})
		);
		frm.add_custom_button(__("Create Sessions Now"), () =>
			frm.call("create_sessions").then(({ message }) =>
				frappe.show_alert({ message: __("{0} sessions created", [message.created]), indicator: "green" })
			)
		);
		frm.add_custom_button(__("Timetable"), () => frappe.set_route("gym-class-timetable"));
	},
});
