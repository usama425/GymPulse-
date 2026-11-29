// Copyright (c) 2026, Usama Abdullah and contributors
// For license information, please see license.txt

frappe.ui.form.on("Gym Workout Plan", {
	refresh(frm) {
		if (!frm.is_new() && frm.doc.status === "Draft") {
			frm.add_custom_button(__("Make Active"), () => {
				frm.set_value("status", "Active");
				frm.save();
			});
		}
	},
});
