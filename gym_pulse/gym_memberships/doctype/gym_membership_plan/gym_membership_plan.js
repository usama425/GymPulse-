// Copyright (c) 2026, Usama Abdullah and contributors
// For license information, please see license.txt

frappe.ui.form.on("Gym Membership Plan", {
	refresh(frm) {
		if (!frm.is_new() && frm.doc.available_online && frm.doc.is_active) {
			frm.add_custom_button(__("View on Website"), () => window.open(`/join?plan=${encodeURIComponent(frm.doc.name)}`));
		}
	},
	is_trial(frm) {
		if (frm.doc.is_trial) {
			frm.set_value({ price: 0, joining_fee: 0, plan_type: "Visit Pack", visits_included: 1, validity_days: 7 });
		}
	},
});
