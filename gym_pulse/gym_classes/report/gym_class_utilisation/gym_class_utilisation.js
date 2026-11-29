// Copyright (c) 2026, Usama Abdullah and contributors
// For license information, please see license.txt

frappe.query_reports["Gym Class Utilisation"] = {
	filters: [
		{ fieldname: "from_date", label: __("From"), fieldtype: "Date", default: frappe.datetime.add_days(frappe.datetime.get_today(), -27) },
		{ fieldname: "to_date", label: __("To"), fieldtype: "Date", default: frappe.datetime.get_today() },
		{ fieldname: "branch", label: __("Branch"), fieldtype: "Link", options: "Gym Branch" },
		{ fieldname: "group_by", label: __("Group By"), fieldtype: "Select", options: ["Class", "Trainer", "Time Slot", "Day of the Week", "Studio"], default: "Class" },
	],
};
