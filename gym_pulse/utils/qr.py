"""QR codes as SVG. PyQRCode ships with Frappe (it draws the two-factor login codes) and its SVG output
needs no image library, so membership cards and the door code work on a plain Frappe install."""

import secrets
from base64 import b64encode
from io import BytesIO
from urllib.parse import urlencode

from frappe.utils import get_url

from gym_pulse.utils.calculations import CARD_PREFIX


def svg(text: str, scale: int = 6, dark: str = "#111827", light: str = "#ffffff", fixed_size=False) -> str:
	"""An SVG QR code. Without ``fixed_size`` it has only a viewBox, so CSS decides how big it is."""
	from pyqrcode import create

	code = create(str(text), error="M")
	stream = BytesIO()
	try:
		code.svg(
			stream,
			scale=scale,
			module_color=dark,
			background=light,
			quiet_zone=2,
			xmldecl=False,
			svgns=True,
			title=None,
			svgclass="gym-qr",
			lineclass=None,
			omithw=not fixed_size,
		)
		return stream.getvalue().decode()
	finally:
		stream.close()


def data_uri(text: str, scale: int = 6) -> str:
	"""For <img src> in print formats and emails (PDF renderers want a size, so it has one)."""
	return "data:image/svg+xml;base64," + b64encode(svg(text, scale=scale, fixed_size=True).encode()).decode()


def new_token() -> str:
	return secrets.token_hex(16)


def card_payload(token: str) -> str:
	"""What a member's card QR code holds: the kiosk reads it, nothing else can do anything with it."""
	return CARD_PREFIX + token


def door_url(branch_code: str, zone: str | None, token: str) -> str:
	query = {"b": branch_code, "t": token}
	if zone:
		query["z"] = zone
	return get_url("/gym-check-in?" + urlencode(query))
