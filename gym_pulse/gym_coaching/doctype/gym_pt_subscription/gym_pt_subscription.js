// Copyright (c) 2026, Usama Abdullah and contributors
// For license information, please see license.txt

frappe.ui.form.on("Gym PT Subscription", {
	setup(frm) {
		frm.set_query("package", () => ({ filters: { is_active: 1 } }));
		frm.set_query("trainer", () => ({ filters: { status: "Active" } }));
	},
	refresh(frm) {
		const doc = frm.doc;
		if (doc.docstatus !== 1) return;
		if (doc.outstanding_amount > 0 && frappe.model.can_create("Gym Payment")) {
			frm.add_custom_button(__("Take Payment"), () =>
				gym.payment_dialog({
					member: doc.member,
					member_name: doc.member_name,
					reference_doctype: doc.doctype,
					reference_name: doc.name,
					amount: doc.outstanding_amount,
					after: () => frm.reload_doc(),
				})
			);
		}
		if (doc.status === "Active" && doc.sessions_remaining > 0) {
			frm.add_custom_button(__("Book a Session"), () =>
				frappe.new_doc("Gym PT Session", { member: doc.member, trainer: doc.trainer, subscription: doc.name })
			);
		}
		frm.dashboard.add_comment(
			__("{0} used, {1} booked ahead, {2} left to book", [doc.sessions_used, doc.sessions_booked, doc.sessions_remaining]),
			"blue",
			true
		);
	},
});
