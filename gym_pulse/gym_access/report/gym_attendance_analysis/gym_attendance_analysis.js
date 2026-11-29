// Copyright (c) 2026, Usama Abdullah and contributors
// For license information, please see license.txt

frappe.query_reports["Gym Attendance Analysis"] = {
	filters: [
		{ fieldname: "from_date", label: __("From"), fieldtype: "Date", default: frappe.datetime.add_days(frappe.datetime.get_today(), -27) },
		{ fieldname: "to_date", label: __("To"), fieldtype: "Date", default: frappe.datetime.get_today() },
		{ fieldname: "branch", label: __("Branch"), fieldtype: "Link", options: "Gym Branch" },
		{ fieldname: "view", label: __("View"), fieldtype: "Select", options: ["Busiest Hours", "Day by Day"], default: "Busiest Hours" },
	],
	formatter(value, row, column, data, default_formatter) {
		const formatted = default_formatter(value, row, column, data);
		const days = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"];
		if (data && days.includes(column.fieldname)) {
			const max = Math.max(1, ...frappe.query_report.data.flatMap((r) => days.map((d) => r[d] || 0)));
			const level = Math.round((100 * (data[column.fieldname] || 0)) / max);
			return `<div class="gym-heat" style="background: rgba(79, 70, 229, ${((level / 100) * 0.55).toFixed(2)})">${formatted}</div>`;
		}
		return formatted;
	},
};
