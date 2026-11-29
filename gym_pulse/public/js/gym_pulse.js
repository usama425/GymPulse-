// Shared desk helpers for GymPulse (loaded on every desk page through app_include_js): status colours and the
// dialogs used by the member and membership forms, the Front Desk, the Check-In Kiosk and the Class Timetable:
// take a payment, renew, change plan (upgrade), freeze, terminate, book a class, check in, show the QR card.
frappe.provide("gym");

gym.STATUS_COLORS = {
	Prospect: "gray",
	Active: "green",
	Frozen: "blue",
	Expired: "red",
	Draft: "orange",
	Scheduled: "orange",
	"Plan Changed": "purple",
	Terminated: "red",
	Cancelled: "red",
	Completed: "green",
	"Ended Early": "blue",
	Unpaid: "red",
	"Partly Paid": "orange",
	Paid: "green",
	Allowed: "green",
	Denied: "red",
	Booked: "blue",
	Waitlisted: "orange",
	Attended: "green",
	"No Show": "red",
	"Late Cancel": "purple",
	"Used Up": "gray",
	Archived: "gray",
	Low: "green",
	Medium: "orange",
	High: "red",
	"On Leave": "orange",
	Left: "gray",
};

gym.indicator = function (status, field = "status") {
	return [__(status), gym.STATUS_COLORS[status] || "gray", `${field},=,${status}`];
};

gym.pill = function (text, color) {
	return `<span class="indicator-pill ${color || gym.STATUS_COLORS[text] || "gray"}">${gym.escape(__(text || ""))}</span>`;
};

gym.escape = (value) => frappe.utils.escape_html(value == null ? "" : String(value));
gym.money = (value) => format_currency(value || 0);
gym.date = (value) => (value ? frappe.datetime.str_to_user(value) : "");
gym.time = (value) => (value ? String(value).slice(11, 16) || String(value).slice(0, 5) : "");
gym.can = (...roles) => frappe.user.has_role(["System Manager", "Gym Manager", ...roles]);
gym.avatar = (name, photo, size = "md") =>
	frappe.avatar(null, `avatar-${size}`, name, photo ? encodeURI(photo) : null);

// ---------------------------------------------------------------- payments
gym.payment_dialog = function ({ member, member_name, reference_doctype, reference_name, amount, after }) {
	frappe.db.get_list("Gym Payment Mode", { filters: { is_active: 1 }, fields: ["name", "requires_reference"], order_by: "sort_order asc" }).then((modes) => {
		const needs_ref = Object.fromEntries(modes.map((m) => [m.name, m.requires_reference]));
		const d = new frappe.ui.Dialog({
			title: __("Take a Payment from {0}", [member_name || member]),
			fields: [
				{ fieldname: "amount", fieldtype: "Currency", label: __("Amount"), reqd: 1, default: amount || 0 },
				{
					fieldname: "payment_mode",
					fieldtype: "Select",
					label: __("Paid By"),
					options: modes.map((m) => m.name),
					default: modes.length ? modes[0].name : null,
					reqd: 1,
				},
				{ fieldname: "reference_no", fieldtype: "Data", label: __("Reference No.") },
				{
					fieldname: "note",
					fieldtype: "HTML",
					options: reference_name
						? `<p class="text-muted small">${__("Goes to {0}.", [gym.escape(reference_name)])}</p>`
						: `<p class="text-muted small">${__("Shared over the open memberships and training packages, oldest first.")}</p>`,
				},
			],
			primary_action_label: __("Record Payment"),
			primary_action(values) {
				if (needs_ref[values.payment_mode] && !values.reference_no) {
					frappe.msgprint(__("Enter the reference number for {0} payments.", [values.payment_mode]));
					return;
				}
				frappe
					.xcall("gym_pulse.api.record_payment", {
						member,
						amount: flt(values.amount),
						payment_mode: values.payment_mode,
						reference_no: values.reference_no || null,
						reference_doctype: reference_doctype || null,
						reference_name: reference_name || null,
					})
					.then((name) => {
						d.hide();
						frappe.show_alert({ message: __("Payment {0} recorded", [name]), indicator: "green" });
						after && after(name);
					});
			},
		});
		d.show();
	});
};

// ---------------------------------------------------------------- memberships
gym.renew = function (membership) {
	frappe.db.get_list("Gym Membership Plan", { filters: { is_active: 1, is_trial: 0 }, fields: ["name", "price"], order_by: "sort_order asc" }).then((plans) => {
		frappe.db.get_value("Gym Membership", membership, "plan").then(({ message }) => {
			const d = new frappe.ui.Dialog({
				title: __("Renew Membership"),
				fields: [
					{
						fieldname: "plan",
						fieldtype: "Select",
						label: __("Plan"),
						options: plans.map((p) => ({ value: p.name, label: `${p.name} · ${gym.money(p.price)}` })),
						default: message.plan,
						reqd: 1,
					},
					{
						fieldname: "help",
						fieldtype: "HTML",
						options: `<p class="text-muted small">${__("The renewal starts the day after this membership ends. It opens as a draft so you can add a discount, then submit it.")}</p>`,
					},
				],
				primary_action_label: __("Create Renewal"),
				primary_action(values) {
					frappe.xcall("gym_pulse.api.renew_membership", { membership, plan: values.plan }).then((name) => {
						d.hide();
						frappe.set_route("Form", "Gym Membership", name);
					});
				},
			});
			d.show();
		});
	});
};

gym.change_plan_dialog = function (frm) {
	const d = new frappe.ui.Dialog({
		title: __("Upgrade or Change Plan"),
		fields: [
			{
				fieldname: "new_plan",
				fieldtype: "Link",
				options: "Gym Membership Plan",
				label: __("New Plan"),
				reqd: 1,
				get_query: () => ({ filters: { is_active: 1, is_trial: 0, name: ["!=", frm.doc.plan] } }),
				onchange() {
					const plan = d.get_value("new_plan");
					if (!plan) return;
					frappe.xcall("gym_pulse.api.plan_change_preview", { membership: frm.doc.name, new_plan: plan }).then((p) => {
						const lost = p.credit_lost
							? `<div class="text-danger">${__("{0} of the credit is more than the new price and is not used.", [gym.money(p.credit_lost)])}</div>`
							: "";
						d.fields_dict.preview.$wrapper.html(`
							<table class="table table-sm gym-preview">
								<tr><td>${__("{0} ends", [gym.escape(p.current_plan)])}</td><td class="text-right">${gym.date(p.old_ends)}</td></tr>
								<tr><td>${__("{0} runs", [gym.escape(p.new_plan)])}</td><td class="text-right">${gym.date(p.new_starts)} → ${gym.date(p.new_ends)}</td></tr>
								<tr><td>${__("New plan price")}</td><td class="text-right">${gym.money(p.new_price)}</td></tr>
								<tr><td>${__("Credit for the unused days")}</td><td class="text-right">− ${gym.money(p.credit_used)}</td></tr>
								${p.fee ? `<tr><td>${__("Plan change fee")}</td><td class="text-right">${gym.money(p.fee)}</td></tr>` : ""}
								<tr class="gym-preview__total"><td>${__("To pay")}</td><td class="text-right">${gym.money(p.total)}</td></tr>
							</table>${lost}
							${p.is_downgrade ? `<div class="text-warning">${__("This is a cheaper plan (a downgrade).")}</div>` : ""}`);
					});
				},
			},
			{ fieldname: "discount_percent", fieldtype: "Percent", label: __("Extra Discount (%)") },
			{ fieldname: "preview", fieldtype: "HTML" },
		],
		primary_action_label: __("Change Plan"),
		primary_action(values) {
			frappe
				.xcall("gym_pulse.api.change_plan", {
					membership: frm.doc.name,
					new_plan: values.new_plan,
					discount_percent: flt(values.discount_percent),
				})
				.then((name) => {
					d.hide();
					frappe.show_alert({ message: __("New membership {0} started", [name]), indicator: "green" });
					frappe.set_route("Form", "Gym Membership", name);
				});
		},
	});
	d.show();
};

gym.freeze_dialog = function (membership, after) {
	const d = new frappe.ui.Dialog({
		title: __("Freeze Membership"),
		fields: [
			{ fieldname: "from_date", fieldtype: "Date", label: __("Frozen From"), reqd: 1, default: frappe.datetime.add_days(frappe.datetime.get_today(), 1) },
			{ fieldname: "to_date", fieldtype: "Date", label: __("Frozen Until"), reqd: 1, default: frappe.datetime.add_days(frappe.datetime.get_today(), 14) },
			{ fieldname: "reason", fieldtype: "Select", label: __("Reason"), options: ["Medical", "Travel", "Work", "Personal", "Other"], default: "Personal", reqd: 1 },
			{ fieldname: "details", fieldtype: "Small Text", label: __("Details") },
			{ fieldname: "preview", fieldtype: "HTML" },
		],
		primary_action_label: __("Freeze"),
		primary_action(values) {
			frappe.xcall("gym_pulse.api.create_freeze", { membership: membership.name, ...values }).then((name) => {
				d.hide();
				frappe.show_alert({ message: __("Freeze {0} confirmed", [name]), indicator: "blue" });
				after && after(name);
			});
		},
	});
	const preview = () => {
		const v = d.get_values(true);
		if (!v.from_date || !v.to_date) return;
		frappe.xcall("gym_pulse.api.freeze_preview", { membership: membership.name, from_date: v.from_date, to_date: v.to_date }).then((p) => {
			const problems = p.problems.length
				? `<div class="alert alert-warning small">${p.problems.map(gym.escape).join("<br>")}</div>`
				: "";
			d.fields_dict.preview.$wrapper.html(`${problems}
				<p class="small">${__("{0} days frozen. The membership will end on {1}.", [p.days, gym.date(p.new_end)])}
				${p.fee ? " " + __("Freeze fee: {0}.", [gym.money(p.fee)]) : ""}</p>`);
		});
	};
	d.fields_dict.from_date.df.onchange = preview;
	d.fields_dict.to_date.df.onchange = preview;
	d.show();
	preview();
};

gym.terminate_dialog = function (frm) {
	frappe.prompt(
		[
			{ fieldname: "last_day", fieldtype: "Date", label: __("Last Day"), reqd: 1, default: frappe.datetime.get_today() },
			{ fieldname: "reason", fieldtype: "Small Text", label: __("Reason"), reqd: 1 },
		],
		(values) => {
			frappe.xcall("gym_pulse.api.terminate_membership", { membership: frm.doc.name, ...values }).then(() => frm.reload_doc());
		},
		__("Terminate Membership"),
		__("Terminate")
	);
};

gym.add_days_dialog = function (frm) {
	frappe.prompt(
		[
			{ fieldname: "days", fieldtype: "Int", label: __("Days to Add"), reqd: 1, default: 7 },
			{ fieldname: "reason", fieldtype: "Select", label: __("Reason"), options: ["Compensation", "Other"], default: "Compensation" },
			{ fieldname: "note", fieldtype: "Data", label: __("Note") },
		],
		(values) => {
			frappe
				.xcall("gym_pulse.api.add_membership_days", { membership: frm.doc.name, days: cint(values.days), reason: values.reason, note: values.note })
				.then((end) => {
					frappe.show_alert({ message: __("Now ends on {0}", [gym.date(end)]), indicator: "green" });
					frm.reload_doc();
				});
		},
		__("Add Days"),
		__("Add")
	);
};

// ---------------------------------------------------------------- members
gym.qr_dialog = function (member, title) {
	frappe.xcall("gym_pulse.api.member_qr", { member }).then((svg) => {
		const d = new frappe.ui.Dialog({ title: title || __("Membership Card"), fields: [{ fieldname: "qr", fieldtype: "HTML" }] });
		d.fields_dict.qr.$wrapper.html(`<div class="gym-qr-large">${svg}</div>
			<p class="text-center text-muted small">${__("Scan this code at the Check-In Kiosk.")}</p>`);
		d.show();
	});
};

gym.check_in_dialog = function (member, member_name) {
	frappe.xcall("gym_pulse.api.kiosk_status").then((status) => {
		const d = new frappe.ui.Dialog({
			title: __("Check In {0}", [member_name || member]),
			fields: [
				{ fieldname: "branch", fieldtype: "Select", label: __("Branch"), options: status.branches, default: status.branch && status.branch.name, reqd: 1 },
				{ fieldname: "zone", fieldtype: "Select", label: __("Zone"), options: ["", ...(status.zones || []).map((z) => z.name)] },
			],
			primary_action_label: __("Check In"),
			primary_action(values) {
				frappe.xcall("gym_pulse.api.check_in_member", { member, branch: values.branch, zone: values.zone || null }).then((result) => {
					d.hide();
					gym.show_check_in(result);
				});
			},
		});
		d.show();
	});
};

gym.show_check_in = function (result) {
	const alerts = (result.alerts || []).map((a) => `<li>${gym.escape(a)}</li>`).join("");
	frappe.msgprint({
		title: result.allowed ? __("Checked In") : __("Check-in Refused"),
		indicator: result.allowed ? "green" : "red",
		message: `<p><b>${gym.escape(result.message)}</b></p>${alerts ? `<ul>${alerts}</ul>` : ""}`,
	});
};

gym.book_class_dialog = function (member, member_name, after) {
	frappe.xcall("gym_pulse.api.timetable", { start: frappe.datetime.get_today(), days: 7 }).then(({ sessions }) => {
		const open = sessions.filter((s) => s.status === "Scheduled" && s.starts_at > frappe.datetime.now_datetime());
		if (!open.length) {
			frappe.msgprint(__("There are no classes in the next 7 days."));
			return;
		}
		const options = open.map((s) => ({
			value: s.name,
			label: `${frappe.datetime.str_to_user(s.session_date)} ${s.start_label} · ${s.class_type} · ${s.trainer_name} · ${
				s.spots_left > 0 ? __("{0} places", [s.spots_left]) : __("full, waitlist")
			}`,
		}));
		const d = new frappe.ui.Dialog({
			title: __("Book a Class for {0}", [member_name || member]),
			fields: [{ fieldname: "session", fieldtype: "Select", label: __("Class"), options, reqd: 1 }],
			primary_action_label: __("Book"),
			primary_action(values) {
				frappe.xcall("gym_pulse.api.book_member", { session: values.session, member }).then((r) => {
					d.hide();
					frappe.show_alert({
						message: r.status === "Waitlisted" ? __("On the waitlist (position {0})", [r.position]) : __("Booked"),
						indicator: r.status === "Waitlisted" ? "orange" : "green",
					});
					after && after(r);
				});
			},
		});
		d.show();
	});
};

// ---------------------------------------------------------------- class roster (session form and timetable page)
gym.roster_html = function (data) {
	if (!data.bookings.length) return `<p class="text-muted">${__("Nobody has booked yet.")}</p>`;
	const rows = data.bookings
		.map((b) => {
			const actions = [];
			if (data.can_mark && ["Booked", "Attended", "No Show"].includes(b.status)) {
				if (b.status !== "Attended") actions.push(`<button class="btn btn-xs btn-default" data-action="Attended" data-name="${b.name}">${__("Attended")}</button>`);
				if (b.status !== "No Show") actions.push(`<button class="btn btn-xs btn-default" data-action="No Show" data-name="${b.name}">${__("No Show")}</button>`);
			}
			if (["Booked", "Waitlisted"].includes(b.status)) {
				actions.push(`<button class="btn btn-xs btn-default" data-action="cancel" data-name="${b.name}">${__("Cancel")}</button>`);
			}
			const badges = [
				b.first_class ? gym.pill(__("First class"), "blue") : "",
				b.health_flag === "Clearance Needed" ? gym.pill(__("Health check"), "orange") : "",
				b.status === "Waitlisted" ? `<span class="text-muted small">#${b.waitlist_position}</span>` : "",
			].join(" ");
			return `<tr>
				<td>${gym.avatar(b.member_name, b.photo, "sm")} <a href="/desk/gym-member/${encodeURIComponent(b.member)}">${gym.escape(b.member_name)}</a> ${badges}</td>
				<td>${gym.pill(b.status)}</td>
				<td class="text-right">${actions.join(" ")}</td>
			</tr>`;
		})
		.join("");
	return `<table class="table table-sm gym-roster"><tbody>${rows}</tbody></table>`;
};

gym.bind_roster = function ($wrapper, data, after) {
	$wrapper.find("button[data-action]").on("click", function () {
		const name = $(this).data("name");
		const action = $(this).data("action");
		if (action === "cancel") {
			frappe.confirm(__("Cancel this booking? Late cancellations are free when you cancel from the desk."), () =>
				frappe.xcall("gym_pulse.api.cancel_booking", { booking: name, waive: 1 }).then(after)
			);
		} else {
			frappe.xcall("gym_pulse.api.mark_attendance", { booking: name, status: action }).then(after);
		}
	});
};

gym.roster_dialog = function (session, after) {
	frappe.xcall("gym_pulse.api.session_roster", { session }).then((data) => {
		const s = data.session;
		const d = new frappe.ui.Dialog({
			title: `${s.class_type} · ${gym.date(s.session_date)} ${s.start_time}`,
			size: "large",
			fields: [{ fieldname: "roster", fieldtype: "HTML" }],
			secondary_action_label: __("Open Class"),
			secondary_action: () => frappe.set_route("Form", "Gym Class Session", session),
		});
		const render = () =>
			frappe.xcall("gym_pulse.api.session_roster", { session }).then((fresh) => {
				const wrapper = d.fields_dict.roster.$wrapper;
				wrapper.html(`<p class="text-muted">${gym.escape(fresh.session.trainer_name)} · ${gym.escape(fresh.session.studio)} ·
					${__("{0} of {1} places taken", [fresh.session.booked_count, fresh.session.capacity])}</p>` + gym.roster_html(fresh));
				gym.bind_roster(wrapper, fresh, () => {
					render();
					after && after();
				});
			});
		if (s.status === "Scheduled" && frappe.model.can_create("Gym Class Booking")) {
			d.set_primary_action(__("Book a Member"), () => {
				frappe.prompt(
					{ fieldname: "member", fieldtype: "Link", options: "Gym Member", label: __("Member"), reqd: 1 },
					(values) =>
						frappe.xcall("gym_pulse.api.book_member", { session, member: values.member }).then(() => {
							render();
							after && after();
						}),
					__("Book a Member"),
					__("Book")
				);
			});
		}
		d.show();
		render();
	});
};

// ---------------------------------------------------------------- live alerts
$(document).on("app_ready", () => {
	frappe.realtime.on("gym_alert", (data) => {
		frappe.show_alert({ message: gym.escape(data.subject), indicator: "blue" }, 8);
	});
});
