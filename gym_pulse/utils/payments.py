"""Payments against memberships and personal training packages.

A Gym Payment is shared over one or more open documents (allocations). Paid and outstanding amounts are
always recalculated from the submitted allocations, never added up step by step, so a cancelled payment
or a retried request cannot leave a document with the wrong balance.
"""

import frappe
from frappe import _
from frappe.utils import flt, get_link_to_form, nowdate

from gym_pulse.utils import calculations as calc

PAYABLE = ("Gym Membership", "Gym PT Subscription")


def paid_total(doctype: str, name: str) -> float:
	value = frappe.db.sql(
		"""select coalesce(sum(a.allocated_amount), 0)
		from `tabGym Payment Allocation` a
		join `tabGym Payment` p on p.name = a.parent and a.parenttype = 'Gym Payment'
		where p.docstatus = 1 and a.reference_doctype = %s and a.reference_name = %s""",
		(doctype, name),
	)
	return calc.money(value[0][0] if value else 0)


def refresh_paid(doctype: str, name: str):
	if doctype not in PAYABLE:
		return
	fields = ["grand_total", "member"] + (["additional_charges"] if doctype == "Gym Membership" else [])
	values = frappe.db.get_value(doctype, name, fields, as_dict=True)
	if not values:
		return
	total_due = calc.money(flt(values.grand_total) + flt(values.get("additional_charges")))
	paid = paid_total(doctype, name)
	outstanding, status = calc.payment_state(total_due, paid)
	update = {"paid_amount": paid, "outstanding_amount": outstanding, "payment_status": status}
	if doctype == "Gym Membership":
		update["total_due"] = total_due
	frappe.db.set_value(doctype, name, update, update_modified=False)
	from gym_pulse.utils.memberships import update_member_summary

	update_member_summary(values.member)


def describe(doctype: str, name: str) -> str:
	if doctype == "Gym Membership":
		values = frappe.db.get_value(doctype, name, ["plan", "start_date", "end_date"], as_dict=True)
		return "{0} ({1} - {2})".format(
			values.plan, frappe.format(values.start_date, "Date"), frappe.format(values.end_date, "Date")
		)
	values = frappe.db.get_value(doctype, name, ["package", "start_date"], as_dict=True)
	return "{0} ({1})".format(values.package, frappe.format(values.start_date, "Date"))


def open_dues(member: str) -> list[dict]:
	"""The member's submitted memberships and training packages with something left to pay, oldest first."""
	dues = []
	for doctype in PAYABLE:
		for row in frappe.get_all(
			doctype,
			filters={"member": member, "docstatus": 1, "outstanding_amount": (">", 0)},
			fields=["name", "start_date", "outstanding_amount"],
		):
			dues.append(
				{
					"reference_doctype": doctype,
					"reference_name": row.name,
					"description": describe(doctype, row.name),
					"outstanding_amount": flt(row.outstanding_amount),
					"date": row.start_date,
				}
			)
	return sorted(dues, key=lambda d: (str(d["date"]), d["reference_name"]))


def fill_allocations(doc):
	"""Share the payment's amount over the member's open dues, oldest first."""
	dues = open_dues(doc.member)
	doc.allocations = []
	for (doctype, name), amount in calc.allocate_oldest_first(
		doc.paid_amount,
		[((d["reference_doctype"], d["reference_name"]), d["outstanding_amount"]) for d in dues],
	):
		due = next(d for d in dues if d["reference_doctype"] == doctype and d["reference_name"] == name)
		doc.append(
			"allocations",
			{
				"reference_doctype": doctype,
				"reference_name": name,
				"description": due["description"],
				"outstanding_amount": due["outstanding_amount"],
				"allocated_amount": amount,
			},
		)


def validate_payment(doc):
	if flt(doc.paid_amount) <= 0:
		frappe.throw(_("The amount must be more than zero."))
	mode = frappe.get_cached_doc("Gym Payment Mode", doc.payment_mode)
	if not mode.is_active:
		frappe.throw(_("Payment mode {0} is not active.").format(doc.payment_mode))
	if mode.requires_reference and not (doc.reference_no or "").strip():
		frappe.throw(_("Enter the reference number for {0} payments.").format(doc.payment_mode))
	if not doc.allocations:
		fill_allocations(doc)
	if not doc.allocations:
		frappe.throw(_("{0} has nothing left to pay.").format(doc.member_name or doc.member))
	seen = set()
	for row in doc.allocations:
		key = (row.reference_doctype, row.reference_name)
		if key in seen:
			frappe.throw(_("Row {0}: {1} is listed twice.").format(row.idx, row.reference_name))
		seen.add(key)
		if row.reference_doctype not in PAYABLE:
			frappe.throw(
				_("Row {0}: payments can only go to memberships and training packages.").format(row.idx)
			)
		values = frappe.db.get_value(
			row.reference_doctype,
			row.reference_name,
			["member", "docstatus", "outstanding_amount"],
			as_dict=True,
		)
		if not values or values.member != doc.member:
			frappe.throw(_("Row {0}: {1} belongs to another member.").format(row.idx, row.reference_name))
		if values.docstatus != 1:
			frappe.throw(
				_("Row {0}: submit {1} before taking a payment for it.").format(row.idx, row.reference_name)
			)
		row.description = describe(row.reference_doctype, row.reference_name)
		row.outstanding_amount = flt(values.outstanding_amount)
		if flt(row.allocated_amount) <= 0:
			frappe.throw(_("Row {0}: allocate more than zero.").format(row.idx))
	doc.total_allocated = calc.money(sum(flt(r.allocated_amount) for r in doc.allocations))
	if abs(doc.total_allocated - calc.money(doc.paid_amount)) > 0.005:
		frappe.throw(
			_("Allocate the whole amount: {0} received, {1} allocated.").format(
				frappe.format(doc.paid_amount, "Currency"), frappe.format(doc.total_allocated, "Currency")
			),
			title=_("Allocation"),
		)


def before_submit_payment(doc):
	"""Lock each document being paid and check it still owes at least the allocated amount."""
	for row in doc.allocations:
		frappe.db.sql(
			f"select name from `tab{row.reference_doctype}` where name = %s for update", row.reference_name
		)
		outstanding = flt(
			frappe.db.get_value(row.reference_doctype, row.reference_name, "outstanding_amount")
		)
		if calc.money(row.allocated_amount) > calc.money(outstanding) + 0.005:
			frappe.throw(
				_("Row {0}: {1} only owes {2}.").format(
					row.idx,
					get_link_to_form(row.reference_doctype, row.reference_name),
					frappe.format(outstanding, "Currency"),
				),
				title=_("Overpayment"),
			)


def refresh_references(doc):
	for doctype, name in {(r.reference_doctype, r.reference_name) for r in doc.allocations}:
		refresh_paid(doctype, name)


def record_payment(
	member: str,
	amount,
	payment_mode: str,
	reference_no: str | None = None,
	against: tuple | None = None,
	remarks: str | None = None,
):
	"""Create and submit a payment; ``against`` = (doctype, name) puts it all on one document."""
	doc = frappe.new_doc("Gym Payment")
	doc.update(
		{
			"member": member,
			"posting_date": nowdate(),
			"payment_mode": payment_mode,
			"reference_no": reference_no,
			"paid_amount": calc.money(amount),
			"remarks": remarks,
		}
	)
	if against:
		doc.append(
			"allocations",
			{
				"reference_doctype": against[0],
				"reference_name": against[1],
				"allocated_amount": calc.money(amount),
			},
		)
	doc.insert()
	doc.submit()
	return doc
