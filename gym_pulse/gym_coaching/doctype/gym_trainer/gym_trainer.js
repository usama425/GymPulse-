// Copyright (c) 2026, Usama Abdullah and contributors
// For license information, please see license.txt

frappe.ui.form.on("Gym Trainer", {
	refresh(frm) {
		if (frm.is_new()) return;
		frm.add_custom_button(__("Personal Training Calendar"), () =>
			frappe.set_route("List", "Gym PT Session", "Calendar", { trainer: frm.doc.name })
		);
		frm.add_custom_button(__("Classes"), () => frappe.set_route("gym-class-timetable", { trainer: frm.doc.name }));
		const soon = (frm.doc.certifications || []).filter(
			(c) => c.valid_until && frappe.datetime.get_day_diff(c.valid_until, frappe.datetime.get_today()) <= 30
		);
		if (soon.length) {
			frm.dashboard.set_headline_alert(
				`<div class="text-warning">${__("Certificate expiring: {0}", [soon.map((c) => gym.escape(c.certification)).join(", ")])}</div>`
			);
		}
	},
});
