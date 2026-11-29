// Copyright (c) 2026, Usama Abdullah and contributors
// For license information, please see license.txt

frappe.ui.form.on("Gym Payment", {
	setup(frm) {
		frm.set_query("reference_name", "allocations", () => ({ filters: { member: frm.doc.member, docstatus: 1 } }));
		frm.set_query("payment_mode", () => ({ filters: { is_active: 1 } }));
	},
	refresh(frm) {
		if (frm.doc.docstatus === 0 && frm.doc.member) {
			frm.add_custom_button(__("Get Amounts Due"), () => frm.trigger("get_amounts_due"));
		}
	},
	member(frm) {
		if (frm.doc.member && frm.doc.docstatus === 0) frm.trigger("get_amounts_due");
	},
	get_amounts_due(frm) {
		frappe.xcall("gym_pulse.api.amounts_due", { member: frm.doc.member }).then((dues) => {
			frm.clear_table("allocations");
			let left = flt(frm.doc.paid_amount) || dues.reduce((sum, d) => sum + d.outstanding_amount, 0);
			if (!frm.doc.paid_amount) frm.set_value("paid_amount", left);
			dues.forEach((due) => {
				if (left <= 0) return;
				const take = Math.min(left, due.outstanding_amount);
				frm.add_child("allocations", {
					reference_doctype: due.reference_doctype,
					reference_name: due.reference_name,
					description: due.description,
					outstanding_amount: due.outstanding_amount,
					allocated_amount: take,
				});
				left = flt(left - take, 2);
			});
			frm.refresh_field("allocations");
			if (!dues.length) frappe.show_alert({ message: __("Nothing is due."), indicator: "orange" });
		});
	},
});
