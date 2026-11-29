// Copyright (c) 2026, Usama Abdullah and contributors
// For license information, please see license.txt

frappe.query_reports["Gym Membership Expiry"] = {
	filters: [
		{ fieldname: "from_date", label: __("Ending From"), fieldtype: "Date", default: frappe.datetime.get_today() },
		{ fieldname: "to_date", label: __("Ending Until"), fieldtype: "Date", default: frappe.datetime.add_days(frappe.datetime.get_today(), 30) },
		{ fieldname: "branch", label: __("Branch"), fieldtype: "Link", options: "Gym Branch" },
		{ fieldname: "plan", label: __("Plan"), fieldtype: "Link", options: "Gym Membership Plan" },
		{ fieldname: "only_not_renewed", label: __("Not Renewed Only"), fieldtype: "Check", default: 1 },
	],
	formatter(value, row, column, data, default_formatter) {
		value = default_formatter(value, row, column, data);
		if (column.fieldname === "days_left" && data && data.days_left <= 3) value = `<b class="text-danger">${value}</b>`;
		if (column.fieldname === "churn_risk" && data && data.churn_risk) value = gym.pill(data.churn_risk);
		return value;
	},
};
