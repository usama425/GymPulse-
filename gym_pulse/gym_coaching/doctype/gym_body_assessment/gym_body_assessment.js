// Copyright (c) 2026, Usama Abdullah and contributors
// For license information, please see license.txt

frappe.ui.form.on("Gym Body Assessment", {
	member(frm) {
		if (!frm.doc.member || frm.doc.height_cm) return;
		frappe.db
			.get_list("Gym Body Assessment", { filters: { member: frm.doc.member }, fields: ["height_cm"], order_by: "assessment_date desc", limit: 1 })
			.then((rows) => rows.length && frm.set_value("height_cm", rows[0].height_cm));
	},
	weight_kg: (frm) => frm.trigger("show_bmi"),
	height_cm: (frm) => frm.trigger("show_bmi"),
	show_bmi(frm) {
		const h = flt(frm.doc.height_cm) / 100;
		if (h > 0 && frm.doc.weight_kg) frm.set_value("bmi", flt(frm.doc.weight_kg / (h * h), 1));
	},
	refresh(frm) {
		if (!frm.is_new() && frm.doc.previous_assessment) {
			const sign = (v) => (v > 0 ? "+" : "") + v;
			const parts = [];
			if (frm.doc.weight_change) parts.push(__("Weight {0} kg", [sign(frm.doc.weight_change)]));
			if (frm.doc.body_fat_change) parts.push(__("Body fat {0} points", [sign(frm.doc.body_fat_change)]));
			if (frm.doc.waist_change) parts.push(__("Waist {0} cm", [sign(frm.doc.waist_change)]));
			if (parts.length) frm.dashboard.add_comment(__("Since the last assessment: {0}", [parts.join(" · ")]), "green", true);
		}
	},
});
