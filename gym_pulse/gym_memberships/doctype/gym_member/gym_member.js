// Copyright (c) 2026, Usama Abdullah and contributors
// For license information, please see license.txt

frappe.ui.form.on("Gym Member", {
	refresh(frm) {
		if (frm.is_new()) return;
		const doc = frm.doc;
		if (doc.blocked) {
			frm.dashboard.set_headline_alert(`<div class="text-danger">${__("Access blocked: {0}", [gym.escape(doc.block_reason || "")])}</div>`);
		} else if (doc.health_flag === "Clearance Needed") {
			frm.dashboard.set_headline_alert(`<div class="text-warning">${__("A doctor's clearance is needed before training.")}</div>`);
		}
		if (doc.churn_risk === "High") {
			frm.dashboard.add_comment(
				__("High churn risk: {0}", [gym.escape((doc.churn_reasons || "").replace(/\n/g, " · "))]),
				"red",
				true
			);
		}
		frm.add_custom_button(__("Check In"), () => gym.check_in_dialog(doc.name, doc.full_name));
		frm.add_custom_button(__("Membership Card"), () => gym.qr_dialog(doc.name, doc.full_name));
		if (frappe.model.can_create("Gym Membership")) {
			frm.add_custom_button(
				__("Membership"),
				() => frappe.new_doc("Gym Membership", { member: doc.name, branch: doc.home_branch }),
				__("New")
			);
		}
		if (doc.current_membership && ["Active", "Frozen"].includes(doc.status)) {
			frm.add_custom_button(__("Renew"), () => gym.renew(doc.current_membership), __("Membership"));
			frm.add_custom_button(
				__("Freeze"),
				() => gym.freeze_dialog({ name: doc.current_membership }, () => frm.reload_doc()),
				__("Membership")
			);
		}
		if (doc.outstanding_amount > 0 && frappe.model.can_create("Gym Payment")) {
			frm.add_custom_button(
				__("Take Payment"),
				() => gym.payment_dialog({ member: doc.name, member_name: doc.full_name, amount: doc.outstanding_amount, after: () => frm.reload_doc() }),
				__("Membership")
			);
		}
		if (frappe.model.can_create("Gym Class Booking")) {
			frm.add_custom_button(__("Class Booking"), () => gym.book_class_dialog(doc.name, doc.full_name), __("New"));
		}
		if (frappe.model.can_create("Gym Body Assessment")) {
			frm.add_custom_button(
				__("Body Assessment"),
				() => frappe.new_doc("Gym Body Assessment", { member: doc.name }),
				__("New")
			);
		}
		if (frappe.model.can_create("Gym PT Subscription")) {
			frm.add_custom_button(
				__("Training Package"),
				() => frappe.new_doc("Gym PT Subscription", { member: doc.name }),
				__("New")
			);
		}
		if (frm.perm[0] && frm.perm[0].write) {
			frm.add_custom_button(
				__("Replace Card QR Code"),
				() =>
					frappe.confirm(__("The old card stops working at once. Continue?"), () =>
						frm.call("reset_qr_code").then(() => frm.trigger("render_qr"))
					),
				__("Membership")
			);
		}
		frm.trigger("render_qr");
		frm.trigger("render_progress");
	},
	render_qr(frm) {
		const field = frm.get_field("qr_preview");
		if (!field || frm.is_new()) return;
		frm.call("get_qr_svg").then((r) => {
			field.$wrapper.html(`<div class="gym-qr-form">${r.message || ""}</div>
				<p class="text-muted small">${__("Members can also show this code from their member area at /my-gym.")}</p>`);
		});
	},
	render_progress(frm) {
		if (!frappe.model.can_read("Gym Body Assessment")) return;
		frappe.xcall("gym_pulse.api.member_progress", { member: frm.doc.name }).then((rows) => {
			if (!rows || rows.length < 2) return;
			const wrapper = $('<div class="gym-progress-chart"></div>');
			frm.dashboard.add_section(wrapper, __("Progress"));
			frm.dashboard.show();
			new frappe.Chart(wrapper[0], {
				type: "line",
				height: 220,
				data: {
					labels: rows.map((r) => frappe.datetime.str_to_user(r.assessment_date)),
					datasets: [
						{ name: __("Weight (kg)"), values: rows.map((r) => r.weight_kg || 0) },
						{ name: __("Body Fat (%)"), values: rows.map((r) => r.body_fat_percent || 0) },
					],
				},
				colors: ["#2563eb", "#f97316"],
				lineOptions: { regionFill: 0, dotSize: 5 },
			});
		});
	},
});
