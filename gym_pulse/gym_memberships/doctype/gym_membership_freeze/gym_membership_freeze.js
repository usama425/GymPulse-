// Copyright (c) 2026, Usama Abdullah and contributors
// For license information, please see license.txt

frappe.ui.form.on("Gym Membership Freeze", {
	setup(frm) {
		frm.set_query("membership", () => ({
			filters: { member: frm.doc.member, docstatus: 1, status: ["in", ["Active", "Scheduled", "Frozen"]] },
		}));
	},
	member(frm) {
		if (!frm.doc.member) return;
		frappe.db.get_value("Gym Member", frm.doc.member, "current_membership").then(({ message }) => {
			if (message && message.current_membership) frm.set_value("membership", message.current_membership);
		});
	},
	refresh(frm) {
		if (frm.doc.docstatus === 1 && frm.doc.status === "Active") {
			frm.add_custom_button(__("Back Early"), () => {
				frappe.prompt(
					{ fieldname: "resume_date", fieldtype: "Date", label: __("Back On"), default: frappe.datetime.get_today(), reqd: 1 },
					(values) => frm.call("end_early", values).then((r) => {
						frappe.show_alert({ message: __("{0} days were frozen; the rest are given back.", [r.message]), indicator: "green" });
						frm.reload_doc();
					}),
					__("Member Is Back"),
					__("Confirm")
				);
			});
		}
	},
});
