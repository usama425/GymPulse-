// Copyright (c) 2026, Usama Abdullah and contributors
// For license information, please see license.txt

frappe.ui.form.on("Gym Membership", {
	setup(frm) {
		frm.set_query("plan", () => ({ filters: { is_active: 1 } }));
		frm.set_query("promo_code", () => ({ filters: { is_active: 1 } }));
	},
	refresh(frm) {
		const doc = frm.doc;
		if (doc.docstatus === 0 && doc.source === "Online") {
			frm.dashboard.set_headline_alert(__("Online sign-up: submit it when the member pays, or use Activate and Take Payment."));
			frm.add_custom_button(__("Activate and Take Payment"), () => frm.trigger("activate"));
		}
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
		if (["Active", "Frozen"].includes(doc.status) || (doc.status === "Expired" && !doc.renewal)) {
			if (!doc.renewal) frm.add_custom_button(__("Renew"), () => gym.renew(doc.name), __("Actions"));
		}
		if (doc.status === "Active") {
			frm.add_custom_button(__("Upgrade / Change Plan"), () => gym.change_plan_dialog(frm), __("Actions"));
		}
		if (["Active", "Scheduled", "Frozen"].includes(doc.status) && frappe.model.can_create("Gym Membership Freeze")) {
			frm.add_custom_button(__("Freeze"), () => gym.freeze_dialog(doc, () => frm.reload_doc()), __("Actions"));
		}
		if (gym.can()) {
			if (["Active", "Frozen"].includes(doc.status)) {
				frm.add_custom_button(__("Terminate"), () => gym.terminate_dialog(frm), __("Actions"));
			}
			if (["Active", "Frozen", "Scheduled"].includes(doc.status)) {
				frm.add_custom_button(__("Add Days"), () => gym.add_days_dialog(frm), __("Actions"));
			}
		}
		frm.add_custom_button(__("Membership Card"), () => gym.qr_dialog(doc.member, doc.member_name));
		frm.trigger("show_summary");
	},
	show_summary(frm) {
		const doc = frm.doc;
		const left = frappe.datetime.get_day_diff(doc.end_date, frappe.datetime.get_today());
		const parts = [];
		if (["Active", "Frozen"].includes(doc.status)) {
			parts.push(left >= 0 ? __("{0} days left", [left]) : "");
		}
		if (doc.plan_type === "Visit Pack") parts.push(__("{0} of {1} visits left", [doc.visits_remaining, doc.visits_included]));
		if (doc.extension_days) parts.push(__("{0} extra days", [doc.extension_days]));
		if (doc.renewal) parts.push(__("renewed by {0}", [doc.renewal]));
		if (parts.filter(Boolean).length) frm.dashboard.add_comment(parts.filter(Boolean).join(" · "), "blue", true);
	},
	activate(frm) {
		frappe.db.get_list("Gym Payment Mode", { filters: { is_active: 1 }, fields: ["name"], order_by: "sort_order asc" }).then((rows) => {
			const modes = rows.map((r) => r.name);
			frappe.prompt(
				[
					{ fieldname: "amount", fieldtype: "Currency", label: __("Amount Paid"), default: frm.doc.grand_total },
					{ fieldname: "payment_mode", fieldtype: "Select", label: __("Paid By"), options: modes, default: modes[0] },
					{ fieldname: "reference_no", fieldtype: "Data", label: __("Reference No.") },
				],
				(values) => {
					frappe
						.xcall("gym_pulse.api.activate_membership", {
							membership: frm.doc.name,
							payment_mode: values.payment_mode,
							amount: flt(values.amount),
							reference_no: values.reference_no || null,
						})
						.then(() => frm.reload_doc());
				},
				__("Activate Membership"),
				__("Activate")
			);
		});
	},
});
