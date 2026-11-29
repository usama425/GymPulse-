"""Member emails (templates in templates/emails). Nothing is sent without an outgoing email account, and a
mail problem never stops the action that sends it (see utils/notify.send_email)."""

import frappe
from frappe import _
from frappe.utils import cint, get_url

from gym_pulse.utils import calculations as calc
from gym_pulse.utils.notify import can_send_email, send_email
from gym_pulse.utils.settings import get_settings


def gym_context() -> dict:
	settings = get_settings()
	return {
		"name": settings.gym_name or "GymPulse",
		"phone": settings.phone,
		"email": settings.email,
		"logo": get_url(settings.logo) if settings.logo else None,
		"portal": get_url("/my-gym"),
		"classes": get_url("/gym-classes"),
	}


def member_info(member_name: str):
	return frappe.db.get_value(
		"Gym Member",
		member_name,
		["name", "full_name", "first_name", "email", "marketing_opt_in"],
		as_dict=True,
	)


def _send(member, subject, template, reference, attachments=None, **args) -> bool:
	if not member or not member.email:
		return False
	return send_email(
		[member.email],
		subject,
		template,
		{"member": member, "gym": gym_context(), **args},
		reference=reference,
		attachments=attachments,
	)


def send_membership_confirmation(doc) -> bool:
	member = member_info(doc.member)
	first = frappe.db.count("Gym Membership", {"member": doc.member, "docstatus": 1}) <= 1
	if first and not cint(get_settings().send_welcome_email):
		return False
	kind = (
		"welcome"
		if first
		else {"Renewal": "renewal", "Auto Renewal": "auto_renewal", "Plan Change": "plan_change"}.get(
			doc.source, "new"
		)
	)
	subjects = {
		"welcome": _("Welcome to {0}!"),
		"renewal": _("Your {0} membership is renewed"),
		"auto_renewal": _("Your {0} membership has renewed automatically"),
		"plan_change": _("Your new {0} plan"),
		"new": _("Your {0} membership"),
	}
	return _send(
		member,
		subjects[kind].format(gym_context()["name"]),
		"gym_membership_confirmation",
		("Gym Membership", doc.name),
		doc=doc,
		kind=kind,
	)


def send_reservation(doc) -> bool:
	"""An online sign-up that waits for payment at the front desk."""
	return _send(
		member_info(doc.member),
		_("Your {0} membership is reserved").format(gym_context()["name"]),
		"gym_membership_confirmation",
		("Gym Membership", doc.name),
		doc=doc,
		kind="reserved",
	)


def send_renewal_reminder(doc) -> bool:
	return _send(
		member_info(doc.member),
		_("Your membership ends on {0}").format(frappe.format(doc.end_date, "Date")),
		"gym_renewal_reminder",
		("Gym Membership", doc.name),
		doc=doc,
		renew_url=get_url("/my-gym#renew"),
	)


def send_freeze_confirmation(freeze, ended_early: bool = False) -> bool:
	return _send(
		member_info(freeze.member),
		_("Your membership is back") if ended_early else _("Your membership freeze is confirmed"),
		"gym_freeze_confirmation",
		("Gym Membership Freeze", freeze.name),
		doc=freeze,
		ended_early=ended_early,
		new_end=frappe.db.get_value("Gym Membership", freeze.membership, "end_date"),
	)


BOOKING_SUBJECTS = {
	"booked": "You're booked: {0}",
	"waitlisted": "You're on the waitlist: {0}",
	"promoted": "Good news, a place opened up: {0}",
	"cancelled": "Your booking is cancelled: {0}",
	"class_cancelled": "Class cancelled: {0}",
	"reminder": "Reminder: {0}",
}


def send_booking_email(booking, event: str, note: str | None = None) -> bool:
	if event not in ("cancelled", "class_cancelled", "promoted") and not cint(
		get_settings().send_booking_emails
	):
		return False
	session = frappe.db.get_value(
		"Gym Class Session",
		booking.session,
		["class_type", "session_date", "start_time", "end_time", "trainer_name", "studio", "branch"],
		as_dict=True,
	)
	title = "{0} · {1} {2}".format(
		session.class_type, frappe.format(session.session_date, "Date"), calc.short_time(session.start_time)
	)
	return _send(
		member_info(booking.member),
		_(BOOKING_SUBJECTS[event]).format(title),
		"gym_class_booking",
		("Gym Class Booking", booking.name),
		doc=booking,
		session=session,
		start=calc.short_time(session.start_time),
		end=calc.short_time(session.end_time),
		event=event,
		note=note,
		cutoff_hours=cint(get_settings().cancel_cutoff_hours),
	)


def send_win_back(member_doc) -> bool:
	return _send(
		member_info(member_doc.name),
		_("We miss you at {0}").format(gym_context()["name"]),
		"gym_we_miss_you",
		("Gym Member", member_doc.name),
		doc=member_doc,
	)


def send_birthday(member_doc) -> bool:
	return _send(
		member_info(member_doc.name),
		_("Happy birthday from {0}!").format(gym_context()["name"]),
		"gym_birthday",
		("Gym Member", member_doc.name),
		doc=member_doc,
	)


def send_payment_receipt(payment) -> bool:
	member = member_info(payment.member)
	if (
		not cint(get_settings().send_payment_receipts)
		or not member
		or not member.email
		or not can_send_email()
	):
		return False
	attachments = None
	if not frappe.flags.in_gym_demo:
		try:
			attachments = [
				frappe.attach_print(
					"Gym Payment",
					payment.name,
					print_format="GymPulse Payment Receipt",
					file_name=payment.name,
				)
			]
		except Exception:
			frappe.log_error(title="GymPulse: receipt PDF failed")
	return _send(
		member,
		_("Payment received: {0}").format(frappe.format(payment.paid_amount, "Currency")),
		"gym_payment_receipt",
		("Gym Payment", payment.name),
		attachments=attachments,
		doc=payment,
		has_receipt=bool(attachments),
	)


def queue_payment_receipt(payment_name: str):
	"""Receipts carry a PDF: build it in the background once the payment is committed."""
	if frappe.flags.in_gym_demo or frappe.flags.in_test or not can_send_email():
		return
	frappe.enqueue(
		"gym_pulse.utils.emails.send_payment_receipt_job",
		queue="short",
		enqueue_after_commit=True,
		payment_name=payment_name,
	)


def send_payment_receipt_job(payment_name: str):
	if frappe.db.get_value("Gym Payment", payment_name, "docstatus") == 1:
		send_payment_receipt(frappe.get_doc("Gym Payment", payment_name))
