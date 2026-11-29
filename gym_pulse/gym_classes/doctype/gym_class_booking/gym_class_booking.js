// Copyright (c) 2026, Usama Abdullah and contributors
// For license information, please see license.txt

frappe.ui.form.on("Gym Class Booking", {
	setup(frm) {
		frm.set_query("session", () => ({ filters: { status: "Scheduled" } }));
	},
	refresh(frm) {
		if (frm.is_new()) {
			frm.set_intro(__("The booking rules decide whether the member is booked or waitlisted."));
			return;
		}
		const doc = frm.doc;
		if (["Booked", "Waitlisted"].includes(doc.status)) {
			frm.add_custom_button(__("Cancel Booking"), () => {
				frappe.prompt(
					[
						{ fieldname: "waive", fieldtype: "Check", label: __("No late-cancellation strike"), default: 0 },
						{ fieldname: "note", fieldtype: "Data", label: __("Note") },
					],
					(values) =>
						frappe
							.xcall("gym_pulse.api.cancel_booking", { booking: doc.name, waive: cint(values.waive), note: values.note || null })
							.then(() => frm.reload_doc()),
					__("Cancel Booking"),
					__("Cancel Booking")
				);
			});
		}
		if (["Booked", "No Show"].includes(doc.status)) {
			frm.add_custom_button(__("Attended"), () =>
				frappe.xcall("gym_pulse.api.mark_attendance", { booking: doc.name, status: "Attended" }).then(() => frm.reload_doc()),
			__("Attendance"));
		}
		if (["Booked", "Attended"].includes(doc.status)) {
			frm.add_custom_button(__("No Show"), () =>
				frappe.xcall("gym_pulse.api.mark_attendance", { booking: doc.name, status: "No Show" }).then(() => frm.reload_doc()),
			__("Attendance"));
		}
	},
});
