// Copyright (c) 2026, Usama Abdullah and contributors
// For license information, please see license.txt

frappe.ui.form.on("Gym Class Session", {
	setup(frm) {
		frm.set_query("studio", () => ({ filters: { branch: frm.doc.branch, is_active: 1 } }));
		frm.set_query("trainer", () => ({ filters: { status: "Active" } }));
	},
	class_type(frm) {
		if (!frm.doc.class_type || !frm.is_new()) return;
		frappe.db.get_value("Gym Class Type", frm.doc.class_type, ["default_duration", "default_capacity"]).then(({ message }) => {
			if (!frm.doc.duration) frm.set_value("duration", message.default_duration);
			if (!frm.doc.capacity) frm.set_value("capacity", message.default_capacity);
		});
	},
	refresh(frm) {
		if (frm.is_new()) return;
		const doc = frm.doc;
		if (doc.status === "Scheduled") {
			if (frappe.model.can_create("Gym Class Booking")) {
				frm.add_custom_button(__("Book a Member"), () => frm.trigger("book_member"));
			}
			frm.add_custom_button(__("Cancel Class"), () => {
				frappe.prompt(
					[
						{ fieldname: "reason", fieldtype: "Small Text", label: __("Reason (members see it)"), reqd: 1 },
						{ fieldname: "notify", fieldtype: "Check", label: __("Email the booked members"), default: 1 },
					],
					(values) =>
						frappe
							.xcall("gym_pulse.api.cancel_session", { session: doc.name, reason: values.reason, notify: cint(values.notify) })
							.then((count) => {
								frappe.show_alert({ message: __("Class cancelled, {0} bookings cancelled", [count]), indicator: "red" });
								frm.reload_doc();
							}),
					__("Cancel Class"),
					__("Cancel Class")
				);
			}, __("Actions"));
			if (frappe.datetime.now_datetime() >= doc.starts_at) {
				frm.add_custom_button(__("Complete Class"), () =>
					frappe.xcall("gym_pulse.api.complete_session", { session: doc.name }).then(() => frm.reload_doc()),
				__("Actions"));
			}
		}
		frm.trigger("render_roster");
		if (frm._gym_listener) frappe.realtime.off("gym_class_update", frm._gym_listener);
		frm._gym_listener = (data) => {
			if (data.session === frm.doc.name && !frm.is_dirty()) frm.reload_doc();
		};
		frappe.realtime.on("gym_class_update", frm._gym_listener);
	},
	book_member(frm) {
		frappe.prompt(
			{ fieldname: "member", fieldtype: "Link", options: "Gym Member", label: __("Member"), reqd: 1, filters: { status: "Active" } },
			(values) =>
				frappe.xcall("gym_pulse.api.book_member", { session: frm.doc.name, member: values.member }).then((r) => {
					frappe.show_alert({
						message: r.status === "Waitlisted" ? __("On the waitlist (position {0})", [r.position]) : __("Booked"),
						indicator: r.status === "Waitlisted" ? "orange" : "green",
					});
					frm.reload_doc();
				}),
			__("Book a Member"),
			__("Book")
		);
	},
	render_roster(frm) {
		const field = frm.get_field("roster_html");
		if (!field) return;
		frappe.xcall("gym_pulse.api.session_roster", { session: frm.doc.name }).then((data) => {
			field.$wrapper.html(gym.roster_html(data));
			gym.bind_roster(field.$wrapper, data, () => frm.reload_doc());
		});
	},
});
