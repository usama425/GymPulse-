// Copyright (c) 2026, Usama Abdullah and contributors
// For license information, please see license.txt

frappe.query_reports["Gym Churn Risk"] = {
	filters: [
		{ fieldname: "risk", label: __("Risk"), fieldtype: "Select", options: ["High", "Medium and High", "All"], default: "Medium and High" },
		{ fieldname: "branch", label: __("Home Branch"), fieldtype: "Link", options: "Gym Branch" },
		{ fieldname: "plan", label: __("Plan"), fieldtype: "Link", options: "Gym Membership Plan" },
	],
	formatter(value, row, column, data, default_formatter) {
		value = default_formatter(value, row, column, data);
		if (column.fieldname === "churn_risk" && data && data.churn_risk) value = gym.pill(data.churn_risk);
		return value;
	},
};
