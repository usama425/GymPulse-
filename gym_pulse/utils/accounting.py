"""Optional ERPNext accounting.

With ERPNext installed and "Post Payments to ERPNext" ticked in GymPulse Settings, every submitted Gym
Payment becomes a draft Journal Entry for the accountant: the payment mode's account is debited, and the
membership or personal training income account is credited (less the tax inside the amount, which goes
to the tax account). Without ERPNext none of this runs: the fields do not exist and the hooks do nothing.
"""

import frappe
from frappe import _
from frappe.utils import cint, flt, get_link_to_form

from gym_pulse.utils import calculations as calc
from gym_pulse.utils.settings import erpnext_installed, get_settings, settings_link


def _require(value, label, where=None):
	if not value:
		frappe.throw(
			_("Set {0} in {1}.").format(
				frappe.bold(_(label)), where or (settings_link() + " (" + _("Accounting tab") + ")")
			),
			title=_("Setup Required"),
		)
	return value


def posting_enabled() -> bool:
	return (
		erpnext_installed()
		and frappe.get_meta("Gym Payment").has_field("journal_entry")
		and bool(cint(get_settings().get("post_payments_to_erpnext")))
	)


def make_payment_journal_entry(payment) -> str | None:
	if not posting_enabled():
		return None
	settings = get_settings()
	company = _require(settings.get("company"), "Company")
	cost_center = settings.get("cost_center") or frappe.get_cached_value("Company", company, "cost_center")
	debit_account = _require(
		frappe.db.get_value("Gym Payment Mode", payment.payment_mode, "account"),
		_("the account of payment mode {0}").format(payment.payment_mode),
		get_link_to_form("Gym Payment Mode", payment.payment_mode),
	)
	income_accounts = {
		"Gym Membership": settings.get("membership_income_account"),
		"Gym PT Subscription": settings.get("pt_income_account"),
	}
	rows, tax_total = [], 0.0
	for allocation in payment.allocations:
		income = _require(
			income_accounts.get(allocation.reference_doctype),
			"Membership Income Account"
			if allocation.reference_doctype == "Gym Membership"
			else "Personal Training Income Account",
		)
		values = frappe.db.get_value(
			allocation.reference_doctype,
			allocation.reference_name,
			["grand_total", "tax_amount"],
			as_dict=True,
		)
		share = flt(allocation.allocated_amount) / flt(values.grand_total) if flt(values.grand_total) else 0
		tax = calc.money(flt(values.tax_amount) * min(share, 1))
		tax_total += tax
		rows.append((income, calc.money(flt(allocation.allocated_amount) - tax)))
	tax_total = calc.money(tax_total)
	if tax_total:
		rows.append((_require(settings.get("tax_account"), "Tax Account"), tax_total))
	difference = calc.money(flt(payment.paid_amount) - sum(amount for _account, amount in rows))
	if difference and rows:
		rows[0] = (rows[0][0], calc.money(rows[0][1] + difference))
	je = frappe.new_doc("Journal Entry")
	je.update(
		{
			"voucher_type": "Journal Entry",
			"company": company,
			"posting_date": payment.posting_date,
			"user_remark": _("Gym payment {0} from {1}").format(payment.name, payment.member_name),
		}
	)
	je.append(
		"accounts",
		{
			"account": debit_account,
			"debit_in_account_currency": flt(payment.paid_amount),
			"cost_center": cost_center,
		},
	)
	for account, amount in rows:
		if amount:
			je.append(
				"accounts",
				{"account": account, "credit_in_account_currency": amount, "cost_center": cost_center},
			)
	je.flags.ignore_permissions = True
	je.insert()
	payment.db_set("journal_entry", je.name)
	return je.name


def before_payment_cancel(payment):
	"""A draft entry goes with the payment; a submitted one must be cancelled by the accountant first."""
	name = payment.get("journal_entry")
	if not name or not frappe.db.exists("Journal Entry", name):
		return
	if frappe.db.get_value("Journal Entry", name, "docstatus") == 1:
		frappe.throw(
			_("Cancel Journal Entry {0} in accounts first.").format(get_link_to_form("Journal Entry", name)),
			title=_("Booked in Accounts"),
		)
	payment.db_set("journal_entry", None)
	frappe.delete_doc("Journal Entry", name, ignore_permissions=True)


def on_journal_entry_cancel(doc, method=None):
	doc.ignore_linked_doctypes = (*tuple(doc.get("ignore_linked_doctypes") or ()), "Gym Payment")
	_unlink(doc)


def on_journal_entry_trash(doc, method=None):
	_unlink(doc)


def _unlink(doc):
	if frappe.db.has_column("Gym Payment", "journal_entry"):
		frappe.db.sql("update `tabGym Payment` set journal_entry = null where journal_entry = %s", doc.name)
