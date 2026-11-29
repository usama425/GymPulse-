// Copyright (c) 2026, Usama Abdullah and contributors
// For license information, please see license.txt

frappe.ui.form.on("Gym Check In", {
	refresh(frm) {
		if (!frm.is_new() && frm.doc.result === "Allowed" && !frm.doc.check_out_time) {
			frm.add_custom_button(__("Check Out"), () =>
				frappe.xcall("gym_pulse.api.check_out", { check_in: frm.doc.name }).then(() => frm.reload_doc())
			);
		}
		if (frm.is_new()) {
			frm.set_intro(__("The check-in rules apply: a member who may not come in now cannot be checked in. Most check-ins come from the Check-In Kiosk."));
		}
	},
});
