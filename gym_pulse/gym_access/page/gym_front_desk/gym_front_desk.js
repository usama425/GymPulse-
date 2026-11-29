// Gym Front Desk: who is inside right now (live), today's classes and the work waiting for the desk: memberships
// ending this week, overdue payments, online sign-ups to activate, birthdays and members at risk of leaving.
frappe.pages["gym-front-desk"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Gym Front Desk"), single_column: true });
	wrapper.desk = new gym.FrontDesk(page);
};

frappe.pages["gym-front-desk"].on_page_show = function (wrapper) {
	wrapper.desk && wrapper.desk.load();
};

gym.FrontDesk = class FrontDesk {
	constructor(page) {
		this.page = page;
		this.branch = localStorage.getItem("gym_desk_branch") || "";
		this.make();
		frappe.realtime.on("gym_check_in", (data) => {
			if (data.branch === this.branch) this.load_soon();
		});
		frappe.realtime.on("gym_class_update", () => this.load_soon());
		setInterval(() => frappe.get_route()[0] === "gym-front-desk" && this.load(), 60000);
	}

	make() {
		const page = this.page;
		this.branch_field = page.add_field({
			fieldtype: "Link",
			fieldname: "branch",
			options: "Gym Branch",
			label: __("Branch"),
			default: this.branch,
			change: () => {
				this.branch = this.branch_field.get_value() || "";
				localStorage.setItem("gym_desk_branch", this.branch);
				this.load();
			},
		});
		page.set_primary_action(__("Check-In Kiosk"), () => frappe.set_route("gym-check-in-kiosk"));
		page.add_inner_button(__("New Member"), () => frappe.new_doc("Gym Member"));
		page.add_inner_button(__("Class Timetable"), () => frappe.set_route("gym-class-timetable"));
		this.$body = $(`<div class="gym-desk"></div>`).appendTo(page.body);
		this.$body.on("click", "[data-action]", (e) => this.act($(e.currentTarget)));
	}

	load_soon() {
		clearTimeout(this.timer);
		this.timer = setTimeout(() => this.load(), 800);
	}

	load() {
		frappe.xcall("gym_pulse.api.front_desk", { branch: this.branch || null }).then((data) => {
			if (!this.branch && data.branch) {
				this.branch = data.branch;
				this.branch_field.set_value(this.branch);
			}
			this.data = data;
			this.render(data);
		});
	}

	render(d) {
		if (!d.branch) {
			this.$body.html(`<div class="text-muted">${__("Create a Gym Branch first.")}</div>`);
			return;
		}
		const pct = d.max_occupancy ? Math.min(100, Math.round((100 * d.inside) / d.max_occupancy)) : 0;
		const kpi = (value, label, extra = "") => `<div class="gym-kpi"><div class="gym-kpi__value">${value}</div><div class="gym-kpi__label">${label}</div>${extra}</div>`;
		const list = (title, rows, empty) => `
			<div class="gym-panel">
				<div class="gym-panel__title">${title} <span class="gym-panel__count">${rows.length}</span></div>
				${rows.length ? rows.join("") : `<div class="text-muted small">${empty}</div>`}
			</div>`;
		const link = (doctype, name, label) => `<a href="/desk/${frappe.router.slug(doctype)}/${encodeURIComponent(name)}">${gym.escape(label || name)}</a>`;

		const feed = d.recent.map(
			(r) => `<div class="gym-feed__row">${gym.avatar(r.member_name, r.photo, "sm")}
				<div class="gym-feed__text">${link("Gym Member", r.member, r.member_name)}
					<div class="text-muted small">${gym.time(r.check_in_time)} · ${__(r.method)}${r.denial_reason ? " · " + gym.escape(r.denial_reason) : ""}</div></div>
				${gym.pill(r.result === "Denied" ? "Denied" : r.check_out_time ? "Left" : "Inside", r.result === "Denied" ? "red" : r.check_out_time ? "gray" : "green")}
			</div>`
		);
		const classes = d.classes.map((s) => {
			const fill = s.capacity ? Math.min(100, Math.round((100 * s.booked_count) / s.capacity)) : 0;
			return `<div class="gym-class-row ${s.status === "Cancelled" ? "gym-class-row--cancelled" : ""}" data-action="roster" data-name="${s.name}" style="border-left-color:${s.color}">
				<div class="gym-class-row__time">${s.start_label}</div>
				<div class="gym-class-row__main"><b>${gym.escape(s.class_type)}</b><div class="text-muted small">${gym.escape(s.trainer_name)} · ${gym.escape(s.studio)}</div>
					<div class="gym-bar"><div class="gym-bar__fill ${fill >= 100 ? "gym-bar__fill--hot" : ""}" style="width:${fill}%"></div></div></div>
				<div class="gym-class-row__count">${s.booked_count}/${s.capacity}${s.waitlist_count ? `<div class="small text-warning">+${s.waitlist_count}</div>` : ""}</div>
			</div>`;
		});
		const expiring = d.expiring.map(
			(m) => `<div class="gym-task">${link("Gym Member", m.member, m.member_name)} <span class="text-muted small">${gym.escape(m.plan)} · ${gym.date(m.end_date)} · ${gym.escape(m.mobile || "")}</span>
				<button class="btn btn-xs btn-default" data-action="renew" data-name="${m.name}">${__("Renew")}</button></div>`
		);
		const overdue = d.overdue.map(
			(m) => `<div class="gym-task">${link("Gym Member", m.member, m.member_name)} <span class="text-danger small">${gym.money(m.outstanding_amount)} · ${__("due {0}", [gym.date(m.payment_due_date)])}</span>
				<button class="btn btn-xs btn-default" data-action="pay" data-name="${m.name}" data-member="${m.member}" data-member-name="${gym.escape(m.member_name)}" data-amount="${m.outstanding_amount}">${__("Take Payment")}</button></div>`
		);
		const signups = d.awaiting_payment.map(
			(m) => `<div class="gym-task">${link("Gym Membership", m.name, m.member_name)} <span class="text-muted small">${gym.escape(m.plan)} · ${gym.money(m.grand_total)}</span></div>`
		);
		const birthdays = d.birthdays.map((m) => `<div class="gym-task">${gym.avatar(m.full_name, m.photo, "sm")} ${link("Gym Member", m.name, m.full_name)} 🎂</div>`);
		const risk = d.at_risk.map(
			(m) => `<div class="gym-task">${link("Gym Member", m.name, m.full_name)} ${gym.pill(String(m.churn_score), "red")}
				<div class="text-muted small">${gym.escape((m.churn_reasons || "").replace(/\n/g, " · "))}</div></div>`
		);

		this.$body.html(`
			<div class="gym-kpis">
				${kpi(`${d.inside}${d.max_occupancy ? `<span class="gym-kpi__of">/${d.max_occupancy}</span>` : ""}`, __("Inside now"), d.max_occupancy ? `<div class="gym-bar"><div class="gym-bar__fill ${pct > 90 ? "gym-bar__fill--hot" : ""}" style="width:${pct}%"></div></div>` : "")}
				${kpi(d.check_ins_today, __("Check-ins today"))}
				${kpi(d.denied_today, __("Refused today"))}
				${kpi(d.classes.filter((c) => c.status !== "Cancelled").length, __("Classes today"))}
			</div>
			<div class="gym-desk__grid">
				<div>${list(__("Live Check-ins"), feed, __("No check-ins yet today."))}</div>
				<div>${list(__("Today's Classes"), classes, __("No classes today."))}</div>
				<div>
					${list(__("Ending This Week"), expiring, __("Nothing ends this week."))}
					${list(__("Overdue Payments"), overdue, __("No overdue payments."))}
					${list(__("Online Sign-ups to Activate"), signups, __("None waiting."))}
					${birthdays.length ? list(__("Birthdays Today"), birthdays, "") : ""}
					${list(__("At Risk of Leaving"), risk, __("Nobody at high risk."))}
				</div>
			</div>`);
	}

	act($el) {
		const name = $el.data("name");
		const action = $el.data("action");
		if (action === "renew") gym.renew(name);
		if (action === "pay") {
			gym.payment_dialog({
				member: $el.data("member"),
				member_name: $el.data("member-name"),
				reference_doctype: "Gym Membership",
				reference_name: name,
				amount: flt($el.data("amount")),
				after: () => this.load(),
			});
		}
		if (action === "roster") gym.roster_dialog(name, () => this.load());
	}
};
