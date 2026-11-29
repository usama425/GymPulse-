// Copyright (c) 2026, Usama Abdullah and contributors
// For license information, please see license.txt

frappe.ui.form.on("Gym PT Session", {
	setup(frm) {
		frm.set_query("subscription", () => ({ filters: { member: frm.doc.member, docstatus: 1, status: "Active" } }));
		frm.set_query("trainer", () => ({ filters: { status: "Active" } }));
	},
	member(frm) {
		if (!frm.doc.member) return;
		frappe.xcall("gym_pulse.api.subscriptions_for", { member: frm.doc.member }).then((subs) => {
			if (subs.length === 1) {
				frm.set_value("subscription", subs[0].name);
				if (!frm.doc.trainer && subs[0].trainer) frm.set_value("trainer", subs[0].trainer);
			}
		});
	},
	refresh(frm) {
		if (frm.is_new() || frm.doc.status !== "Scheduled") return;
		const set = (status) =>
			frappe.xcall("gym_pulse.api.set_pt_status", { session: frm.doc.name, status }).then(() => frm.reload_doc());
		if (frappe.datetime.now_datetime() >= frm.doc.starts_at) {
			frm.add_custom_button(__("Completed"), () => set("Completed"), __("Mark As"));
			frm.add_custom_button(__("No Show"), () => set("No Show"), __("Mark As"));
		}
		frm.add_custom_button(__("Cancelled"), () => set("Cancelled"), __("Mark As"));
	},
});
