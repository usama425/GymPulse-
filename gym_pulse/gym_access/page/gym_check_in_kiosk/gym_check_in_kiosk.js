// Check-In Kiosk: a USB/Bluetooth QR scanner types the card code and presses Enter, the tablet camera scans it,
// or the front desk types a name or phone number. The screen turns green or red with the reason, beeps, and
// clears itself for the next member. Check-ins from the door QR code appear in the list live.
frappe.pages["gym-check-in-kiosk"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Check-In Kiosk"), single_column: true });
	wrapper.kiosk = new gym.Kiosk(page);
};

frappe.pages["gym-check-in-kiosk"].on_page_show = function (wrapper) {
	wrapper.kiosk && wrapper.kiosk.focus();
};

gym.Kiosk = class Kiosk {
	constructor(page) {
		this.page = page;
		this.branch = localStorage.getItem("gym_kiosk_branch") || "";
		this.zone = localStorage.getItem("gym_kiosk_zone") || "";
		this.make();
		this.load();
		frappe.realtime.on("gym_check_in", (data) => {
			if (data.branch === this.branch) this.refresh_soon();
		});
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
				localStorage.setItem("gym_kiosk_branch", this.branch);
				this.load();
			},
		});
		this.zone_field = page.add_field({
			fieldtype: "Link",
			fieldname: "zone",
			options: "Gym Zone",
			label: __("Zone (optional)"),
			default: this.zone,
			change: () => {
				this.zone = this.zone_field.get_value() || "";
				localStorage.setItem("gym_kiosk_zone", this.zone);
			},
		});
		page.set_primary_action(__("Scan with Camera"), () => this.scan_camera());
		page.add_inner_button(__("Full Screen"), () => {
			const el = document.documentElement;
			el.requestFullscreen ? el.requestFullscreen() : null;
		});
		page.add_inner_button(__("Door QR Code"), () => frappe.set_route("gym-door-qr"));
		page.add_inner_button(__("Front Desk"), () => frappe.set_route("gym-front-desk"));

		this.$body = $(`
			<div class="gym-kiosk">
				<div class="gym-kiosk__main">
					<div class="gym-kiosk__scan">
						<input class="form-control input-lg gym-kiosk__input" autocomplete="off"
							placeholder="${__("Scan a membership card, or type a name, member ID or phone number")}">
						<div class="gym-kiosk__matches"></div>
					</div>
					<div class="gym-kiosk__result gym-kiosk__result--idle">
						<div class="gym-kiosk__idle">
							<div class="gym-kiosk__idle-icon"><svg class="gym-kiosk__qr-icon" viewBox="0 0 24 24" width="64" height="64" fill="none" stroke="currentColor" stroke-width="1.6"><rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><path d="M14 14h3v3h-3zM20 14v.01M14 20h.01M17 20h4v-3"/></svg></div>
							<div>${__("Ready for the next member")}</div>
						</div>
					</div>
				</div>
				<div class="gym-kiosk__side">
					<div class="gym-kiosk__inside"></div>
					<div class="gym-kiosk__recent-title">${__("Latest")}</div>
					<div class="gym-kiosk__recent"></div>
				</div>
			</div>`).appendTo(page.body);
		this.$input = this.$body.find(".gym-kiosk__input");
		this.$matches = this.$body.find(".gym-kiosk__matches");
		this.$result = this.$body.find(".gym-kiosk__result");

		this.$input.on("keydown", (e) => {
			if (e.key === "Enter") {
				e.preventDefault();
				const code = this.$input.val().trim();
				if (code) this.submit(code);
			}
		});
		this.$input.on(
			"input",
			frappe.utils.debounce(() => {
				const text = this.$input.val().trim();
				if (text.length >= 2 && !/^gympulse:/i.test(text) && !/^[0-9a-f]{32}$/i.test(text)) this.search(text);
				else this.$matches.empty();
			}, 300)
		);
		this.$matches.on("click", "[data-member]", (e) => {
			this.check_in($(e.currentTarget).data("member"));
		});
		this.$body.on("click", "[data-check-out]", (e) => {
			e.stopPropagation();
			frappe.xcall("gym_pulse.api.check_out", { check_in: $(e.currentTarget).data("check-out") }).then(() => this.load());
		});
		this.$body.on("click", (e) => {
			if (!$(e.target).closest("input, button, a, .gym-kiosk__matches").length) this.focus();
		});
	}

	focus() {
		setTimeout(() => this.$input && this.$input.trigger("focus"), 50);
	}

	need_branch() {
		if (this.branch) return false;
		frappe.msgprint(__("Choose the branch this kiosk is at first."));
		return true;
	}

	submit(code) {
		if (this.need_branch()) return;
		this.$input.val("");
		this.$matches.empty();
		frappe
			.xcall("gym_pulse.api.kiosk_scan", { code, branch: this.branch, zone: this.zone || null })
			.then((result) => {
				if (!result.found) {
					this.show_matches(result.matches || [], result.message);
					this.beep(false);
					return;
				}
				this.show(result);
			})
			.finally(() => this.focus());
	}

	check_in(member) {
		if (this.need_branch()) return;
		this.$input.val("");
		this.$matches.empty();
		frappe
			.xcall("gym_pulse.api.check_in_member", { member, branch: this.branch, zone: this.zone || null })
			.then((result) => this.show(result))
			.finally(() => this.focus());
	}

	search(text) {
		frappe.xcall("gym_pulse.api.search_members", { txt: text }).then((rows) => this.show_matches(rows));
	}

	show_matches(rows, message) {
		if (!rows.length) {
			this.$matches.html(message ? `<div class="gym-kiosk__nomatch">${gym.escape(message)}</div>` : "");
			return;
		}
		this.$matches.html(
			rows
				.map(
					(m) => `<div class="gym-kiosk__match" data-member="${gym.escape(m.name)}">
						${gym.avatar(m.full_name, m.photo, "sm")}
						<div><b>${gym.escape(m.full_name)}</b><div class="text-muted small">${gym.escape(m.name)} · ${gym.escape(m.mobile || "")} · ${gym.escape(m.current_plan || "")}</div></div>
						${gym.pill(m.status)}
					</div>`
				)
				.join("")
		);
	}

	show(result) {
		const m = result.member || {};
		const ok = result.allowed;
		const alerts = (result.alerts || []).map((a) => `<li>${gym.escape(a)}</li>`).join("");
		const facts = [
			m.plan ? `<span>${gym.escape(m.plan)}</span>` : "",
			m.valid_until ? `<span>${__("Valid until {0}", [gym.date(m.valid_until)])}</span>` : "",
			m.visits_remaining != null ? `<span>${__("{0} visits left", [m.visits_remaining])}</span>` : "",
		].filter(Boolean);
		this.$result
			.removeClass("gym-kiosk__result--idle gym-kiosk__result--ok gym-kiosk__result--no")
			.addClass(ok ? "gym-kiosk__result--ok" : "gym-kiosk__result--no")
			.html(`
				<div class="gym-kiosk__card">
					<div class="gym-kiosk__photo">${gym.avatar(m.full_name || "?", m.photo, "xl")}</div>
					<div class="gym-kiosk__info">
						<div class="gym-kiosk__verdict">${ok ? (result.repeat ? __("Already In") : __("Welcome")) : __("Not Allowed")}</div>
						<div class="gym-kiosk__name">${gym.escape(m.full_name || "")}</div>
						<div class="gym-kiosk__message">${gym.escape(result.message || "")}</div>
						<div class="gym-kiosk__facts">${facts.join(" · ")}</div>
						${alerts ? `<ul class="gym-kiosk__alerts">${alerts}</ul>` : ""}
						${m.name ? `<a class="small" href="/desk/gym-member/${encodeURIComponent(m.name)}">${__("Open member")}</a>` : ""}
					</div>
				</div>`);
		this.beep(ok);
		clearTimeout(this.reset_timer);
		this.reset_timer = setTimeout(() => this.idle(), ok ? 6000 : 12000);
		this.load();
	}

	idle() {
		this.$result
			.removeClass("gym-kiosk__result--ok gym-kiosk__result--no")
			.addClass("gym-kiosk__result--idle")
			.html(`<div class="gym-kiosk__idle"><div class="gym-kiosk__idle-icon"><svg class="gym-kiosk__qr-icon" viewBox="0 0 24 24" width="64" height="64" fill="none" stroke="currentColor" stroke-width="1.6"><rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><path d="M14 14h3v3h-3zM20 14v.01M14 20h.01M17 20h4v-3"/></svg></div><div>${__("Ready for the next member")}</div></div>`);
	}

	beep(ok) {
		try {
			const Ctx = window.AudioContext || window.webkitAudioContext;
			if (!Ctx) return;
			this.audio = this.audio || new Ctx();
			const notes = ok ? [880, 1320] : [220, 180];
			notes.forEach((freq, i) => {
				const osc = this.audio.createOscillator();
				const gain = this.audio.createGain();
				osc.frequency.value = freq;
				osc.type = ok ? "sine" : "square";
				gain.gain.value = 0.08;
				osc.connect(gain);
				gain.connect(this.audio.destination);
				const at = this.audio.currentTime + i * 0.15;
				osc.start(at);
				osc.stop(at + 0.13);
			});
		} catch (e) {
			// sound is a nicety; ignore browsers that block it
		}
	}

	scan_camera() {
		if (this.need_branch()) return;
		if (!frappe.ui.Scanner) {
			frappe.msgprint(__("Camera scanning needs a newer Frappe version. Use a USB QR scanner instead."));
			return;
		}
		new frappe.ui.Scanner({
			dialog: true,
			multiple: false,
			on_scan: (data) => {
				const text = data && (data.decodedText || (data.result && data.result.text));
				if (text) this.submit(text);
			},
		});
	}

	refresh_soon() {
		clearTimeout(this.refresh_timer);
		this.refresh_timer = setTimeout(() => this.load(), 700);
	}

	load() {
		frappe.xcall("gym_pulse.api.kiosk_status", { branch: this.branch || null }).then((data) => {
			if (!data.branch) {
				this.$body.find(".gym-kiosk__inside").html(`<div class="text-muted">${__("Create a Gym Branch first.")}</div>`);
				return;
			}
			if (!this.branch) {
				this.branch = data.branch.name;
				this.branch_field.set_value(this.branch);
			}
			const max = data.branch.max_occupancy;
			const pct = max ? Math.min(100, Math.round((100 * data.inside) / max)) : 0;
			this.$body.find(".gym-kiosk__inside").html(`
				<div class="gym-kiosk__inside-number">${data.inside}${max ? `<span>/${max}</span>` : ""}</div>
				<div class="text-muted">${__("members inside")}</div>
				${max ? `<div class="gym-bar"><div class="gym-bar__fill ${pct > 90 ? "gym-bar__fill--hot" : ""}" style="width:${pct}%"></div></div>` : ""}`);
			this.$body.find(".gym-kiosk__recent").html(
				data.recent
					.map(
						(r) => `<div class="gym-kiosk__row">
							${gym.avatar(r.member_name, r.photo, "sm")}
							<div class="gym-kiosk__row-text"><div>${gym.escape(r.member_name)}</div>
								<div class="text-muted small">${gym.time(r.check_in_time)} · ${__(r.method)}${r.result === "Denied" ? " · " + gym.escape(r.denial_reason || "") : ""}</div></div>
							${
								r.result === "Denied"
									? gym.pill(__("Denied"), "red")
									: r.check_out_time
										? gym.pill(__("Left"), "gray")
										: `<button class="btn btn-xs btn-default" data-check-out="${gym.escape(r.name)}">${__("Check Out")}</button>`
							}
						</div>`
					)
					.join("") || `<div class="text-muted small">${__("No check-ins yet today.")}</div>`
			);
		});
	}
};
