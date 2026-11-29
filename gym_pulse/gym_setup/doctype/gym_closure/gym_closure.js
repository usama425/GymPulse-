// Copyright (c) 2026, Usama Abdullah and contributors
// For license information, please see license.txt

frappe.ui.form.on("Gym Closure", {
	refresh(frm) {
		if (frm.doc.docstatus === 0) {
			frm.set_intro(__("On submit, the classes in this period are cancelled (members are emailed) and the closed days are added to running memberships."));
		}
	},
});
