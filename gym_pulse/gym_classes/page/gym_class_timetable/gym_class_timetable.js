// Class Timetable: the week's classes day by day with how full each one is. Click a class to see who is
// booked, take attendance, book a member or cancel it. Updates live when bookings change.
frappe.pages["gym-class-timetable"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Class Timetable"), single_column: true });
	wrapper.timetable = new gym.Timetable(page);
};

frappe.pages["gym-class-timetable"].on_page_show = function (wrapper) {
	if (!wrapper.timetable) return;
	if (frappe.route_options) {
		wrapper.timetable.apply_route_options();
	}
	wrapper.timetable.load();
};

gym.Timetable = class Timetable {
	constructor(page) {
		this.page = page;
		this.start = this.monday(frappe.datetime.get_today());
		this.filters = { branch: localStorage.getItem("gym_tt_branch") || "", class_type: "", trainer: "" };
		this.make();
		frappe.realtime.on("gym_class_update", () => {
			clearTimeout(this.timer);
			this.timer = setTimeout(() => frappe.get_route()[0] === "gym-class-timetable" && this.load(), 800);
		});
	}

	monday(date) {
		const d = frappe.datetime.str_to_obj(date);
		const shift = (d.getDay() + 6) % 7;
		return frappe.datetime.add_days(date, -shift);
	}

	make() {
		const page = this.page;
		const field = (fieldname, options, label) =>
			page.add_field({
				fieldtype: "Link",
				fieldname,
				options,
				label,
				default: this.filters[fieldname],
				change: () => {
					this.filters[fieldname] = this.fields[fieldname].get_value() || "";
					if (fieldname === "branch") localStorage.setItem("gym_tt_branch", this.filters.branch);
					this.load();
				},
			});
		this.fields = {};
		this.fields.branch = field("branch", "Gym Branch", __("Branch"));
		this.fields.class_type = field("class_type", "Gym Class Type", __("Class"));
		this.fields.trainer = field("trainer", "Gym Trainer", __("Trainer"));
		page.add_inner_button(__("Previous Week"), () => this.shift(-7));
		page.add_inner_button(__("This Week"), () => {
			this.start = this.monday(frappe.datetime.get_today());
			this.load();
		});
		page.add_inner_button(__("Next Week"), () => this.shift(7));
		if (gym.can()) {
			page.set_primary_action(__("Create Sessions"), () =>
				frappe.xcall("gym_pulse.api.create_sessions").then((r) => {
					frappe.show_alert({ message: __("{0} sessions created", [r.created]), indicator: "green" });
					if (r.failed.length) frappe.msgprint(r.failed.map(gym.escape).join("<br>"), __("Not Created"));
					this.load();
				})
			);
			page.add_menu_item(__("Class Schedules"), () => frappe.set_route("List", "Gym Class Schedule"));
		}
		page.add_menu_item(__("Calendar View"), () => frappe.set_route("List", "Gym Class Session", "Calendar"));
		this.$body = $(`<div class="gym-tt"></div>`).appendTo(page.body);
		this.$body.on("click", "[data-session]", (e) => gym.roster_dialog($(e.currentTarget).data("session"), () => this.load()));
	}

	apply_route_options() {
		const options = frappe.route_options || {};
		frappe.route_options = null;
		["branch", "class_type", "trainer"].forEach((key) => {
			if (options[key] !== undefined) {
				this.filters[key] = options[key];
				this.fields[key].set_value(options[key]);
			}
		});
	}

	shift(days) {
		this.start = frappe.datetime.add_days(this.start, days);
		this.load();
	}

	load() {
		frappe
			.xcall("gym_pulse.api.timetable", {
				start: this.start,
				days: 7,
				branch: this.filters.branch || null,
				class_type: this.filters.class_type || null,
				trainer: this.filters.trainer || null,
			})
			.then((data) => this.render(data.sessions));
	}

	render(sessions) {
		const today = frappe.datetime.get_today();
		const now = frappe.datetime.now_datetime();
		const days = [...Array(7).keys()].map((i) => frappe.datetime.add_days(this.start, i));
		const end = days[6];
		this.page.set_title(__("Class Timetable") + ` · ${frappe.datetime.str_to_user(this.start)} – ${frappe.datetime.str_to_user(end)}`);
		const columns = days
			.map((day) => {
				const items = sessions
					.filter((s) => s.session_date === day)
					.map((s) => {
						const fill = s.capacity ? Math.min(100, Math.round((100 * s.booked_count) / s.capacity)) : 0;
						const past = s.starts_at < now;
						const state =
							s.status === "Cancelled"
								? `<div class="gym-tt__state text-danger">${__("Cancelled")}</div>`
								: s.status === "Completed"
									? `<div class="gym-tt__state text-muted">${__("{0} attended", [s.attended_count])}</div>`
									: s.spots_left === 0
										? `<div class="gym-tt__state text-warning">${s.waitlist_count ? __("Full · {0} waiting", [s.waitlist_count]) : __("Full")}</div>`
										: `<div class="gym-tt__state text-muted">${__("{0} places left", [s.spots_left])}</div>`;
						return `<div class="gym-tt__card ${s.status === "Cancelled" ? "gym-tt__card--cancelled" : ""} ${past ? "gym-tt__card--past" : ""}"
							data-session="${s.name}" style="border-left-color:${s.color}">
							<div class="gym-tt__time">${s.start_label} – ${s.end_label}</div>
							<div class="gym-tt__name">${gym.escape(s.class_type)}${s.substitute ? ` <span class="text-warning small">(${__("cover")})</span>` : ""}</div>
							<div class="gym-tt__meta">${gym.escape(s.trainer_name)} · ${gym.escape(s.studio)}</div>
							<div class="gym-bar"><div class="gym-bar__fill ${fill >= 100 ? "gym-bar__fill--hot" : ""}" style="width:${fill}%"></div></div>
							<div class="gym-tt__count">${s.booked_count}/${s.capacity}</div>
							${state}
						</div>`;
					})
					.join("");
				const label = frappe.datetime.str_to_obj(day).toLocaleDateString(frappe.boot.lang || undefined, { weekday: "short", day: "numeric", month: "short" });
				return `<div class="gym-tt__day ${day === today ? "gym-tt__day--today" : ""}">
					<div class="gym-tt__head">${gym.escape(label)}</div>
					${items || `<div class="gym-tt__empty">${__("No classes")}</div>`}
				</div>`;
			})
			.join("");
		this.$body.html(`<div class="gym-tt__grid">${columns}</div>`);
	}
};
