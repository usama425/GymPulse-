// Door QR Code: shown on a screen at the entrance. The code changes every few seconds (an HMAC of the branch
// and the time window), so a photo of it soon stops working. Members scan it with their phone camera, log in
// if needed, and are checked in by the same rules as the kiosk.
frappe.pages["gym-door-qr"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Door QR Code"), single_column: true });
	wrapper.door = new gym.DoorQR(page);
};

frappe.pages["gym-door-qr"].on_page_show = function (wrapper) {
	wrapper.door && wrapper.door.refresh();
};

gym.DoorQR = class DoorQR {
	constructor(page) {
		this.page = page;
		this.branch = localStorage.getItem("gym_door_branch") || "";
		this.zone = localStorage.getItem("gym_door_zone") || "";
		this.make();
		frappe.realtime.on("gym_check_in", (data) => this.welcome(data));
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
				localStorage.setItem("gym_door_branch", this.branch);
				this.refresh();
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
				localStorage.setItem("gym_door_zone", this.zone);
				this.refresh();
			},
		});
		page.set_primary_action(__("Full Screen"), () => {
			const el = this.$body[0];
			el.requestFullscreen ? el.requestFullscreen() : null;
		});
		this.$body = $(`
			<div class="gym-door">
				<div class="gym-door__title">${__("Scan to check in")}</div>
				<div class="gym-door__qr"></div>
				<div class="gym-door__timer"><div class="gym-door__timer-fill"></div></div>
				<div class="gym-door__help">${__("Open your phone camera, point it at the code and tap the link. Log in with your member account the first time.")}</div>
				<div class="gym-door__welcome"></div>
			</div>`).appendTo(page.body);
	}

	visible() {
		return frappe.get_route()[0] === "gym-door-qr";
	}

	refresh() {
		clearTimeout(this.timer);
		if (!this.visible()) return;
		if (!this.branch) {
			frappe.xcall("gym_pulse.api.settings_summary").then((s) => {
				if (s.default_branch) {
					this.branch = s.default_branch;
					this.branch_field.set_value(this.branch);
				} else {
					this.$body.find(".gym-door__qr").html(`<p>${__("Create a Gym Branch first.")}</p>`);
				}
			});
			return;
		}
		frappe
			.xcall("gym_pulse.api.door_code", { branch: this.branch, zone: this.zone || null })
			.then((code) => {
				this.$body.find(".gym-door__qr").html(code.svg);
				const fill = this.$body.find(".gym-door__timer-fill");
				fill.css({ transition: "none", width: `${(100 * code.expires_in) / code.rotation}%` });
				setTimeout(() => fill.css({ transition: `width ${code.expires_in}s linear`, width: "0%" }), 50);
				this.timer = setTimeout(() => this.refresh(), Math.max(code.expires_in, 1) * 1000 + 200);
			})
			.catch(() => {
				this.timer = setTimeout(() => this.refresh(), 10000);
			});
	}

	welcome(data) {
		if (!this.visible() || data.branch !== this.branch || data.method !== "Door QR") return;
		const $note = $(`<div class="gym-door__note ${data.result === "Allowed" ? "" : "gym-door__note--no"}">
			${data.result === "Allowed" ? __("Welcome, {0}!", [gym.escape((data.member_name || "").split(" ")[0])]) : gym.escape(data.reason || __("Please see the front desk"))}
		</div>`);
		this.$body.find(".gym-door__welcome").prepend($note);
		setTimeout(() => $note.fadeOut(400, () => $note.remove()), 5000);
	}
};
