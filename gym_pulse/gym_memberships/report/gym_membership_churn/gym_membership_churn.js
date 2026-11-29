// Copyright (c) 2026, Usama Abdullah and contributors
// For license information, please see license.txt

frappe.query_reports["Gym Membership Churn"] = {
	filters: [
		{ fieldname: "from_date", label: __("From Month"), fieldtype: "Date", default: frappe.datetime.add_months(frappe.datetime.get_today(), -11) },
		{ fieldname: "to_date", label: __("To Month"), fieldtype: "Date", default: frappe.datetime.get_today() },
		{ fieldname: "branch", label: __("Branch Sold At"), fieldtype: "Link", options: "Gym Branch" },
		{ fieldname: "plan", label: __("Plan"), fieldtype: "Link", options: "Gym Membership Plan" },
		{ fieldname: "include_trials", label: __("Include Free Trials"), fieldtype: "Check", default: 0 },
	],
};
