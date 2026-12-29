"""The data of a document as the reconciliation workbench of Bankbote holds it: the plain dict of its
``DocumentData`` with ``source`` "e_invoice", ``syntax``, ``container`` and the words of the codes it knows, every
amount a text with at least two places, every quantity and rate a text with the places the document gives, every
date an ISO text, every part that is not there "" or an empty list, a party the document does not name None.

The view is strict: a reading with the finding `incomplete`, `unreadable_amount` or `too_many_lines` is refused
with that reason, as Bankbote refused such a document. The other findings do not refuse."""

import datetime
from collections.abc import Iterable
from decimal import Context, Decimal
from fractions import Fraction

from einvoice_parser.model import (
	Adjustment,
	DiscountTerm,
	Identifier,
	Line,
	Party,
	VatRow,
	is_iban,
	normalised_iban,
)
from einvoice_parser.result import FindingCode, Reading, Reason, Refusal

TOO_LARGE = "too_large"
NOT_XML = "not_xml"
DOCTYPE = "doctype"
NOT_AN_EINVOICE = "not_an_einvoice"
INCOMPLETE = "incomplete"
UNREADABLE_AMOUNT = "unreadable_amount"
TOO_MANY_LINES = "too_many_lines"
UNREADABLE_PDF = "unreadable_pdf"
ENCRYPTED_PDF = "encrypted_pdf"
NO_EMBEDDED_XML = "no_embedded_xml"
REASONS = (
	TOO_LARGE,
	NOT_XML,
	DOCTYPE,
	NOT_AN_EINVOICE,
	INCOMPLETE,
	UNREADABLE_AMOUNT,
	TOO_MANY_LINES,
	UNREADABLE_PDF,
	ENCRYPTED_PDF,
	NO_EMBEDDED_XML,
)
"""The reasons this view answers, the ten Bankbote knows."""

_REASONS = {Reason.TOO_DEEP: NOT_XML, Reason.UNSUPPORTED_FORMAT: NOT_AN_EINVOICE}
_REFUSING = (FindingCode.UNREADABLE_AMOUNT, FindingCode.TOO_MANY_LINES, FindingCode.INCOMPLETE)
"""The findings that refuse a reading, the first one present giving the reason."""

E_INVOICE = "e_invoice"

# The words of the codes Bankbote translates on its page.
TYPE_WORDS = {
	"380": "Invoice",
	"381": "Credit note",
	"383": "Debit note",
	"384": "Corrected invoice",
	"386": "Prepayment invoice",
	"389": "Self-billed invoice",
	"326": "Partial invoice",
	"261": "Self-billed credit note",
}
UNIT_WORDS = {
	"C62": "unit",
	"H87": "piece",
	"HUR": "hour",
	"MIN": "minute",
	"DAY": "day",
	"WEE": "week",
	"MON": "month",
	"ANN": "year",
	"KGM": "kilogram",
	"GRM": "gram",
	"TNE": "tonne",
	"LTR": "litre",
	"MTR": "metre",
	"KMT": "kilometre",
	"MTK": "square metre",
	"MTQ": "cubic metre",
	"KWH": "kilowatt hour",
	"SET": "set",
	"PR": "pair",
	"LS": "lump sum",
	"BX": "box",
	"PA": "packet",
}
MEANS_WORDS = {
	"1": "Not defined",
	"10": "Cash",
	"20": "Cheque",
	"30": "Credit transfer",
	"31": "Debit transfer",
	"42": "Payment to a bank account",
	"48": "Bank card",
	"49": "Direct debit",
	"54": "Credit card",
	"55": "Debit card",
	"57": "Standing agreement",
	"58": "SEPA credit transfer",
	"59": "SEPA direct debit",
	"97": "Clearing between partners",
}
CATEGORY_WORDS = {
	"S": "Standard rate",
	"Z": "Zero rate",
	"E": "Exempt from tax",
	"AE": "Reverse charge",
	"K": "Intra-community supply",
	"G": "Export outside the EU",
	"O": "Outside the scope of tax",
	"L": "Canary Islands tax",
	"M": "Tax for Ceuta and Melilla",
}

_CENTS = Decimal("0.01")
# Wide enough that adding the zeros of the second decimal place never rounds an amount.
_WIDE = Context(prec=100)
# A percentage is shown when it is exact to this many places; a third is not a percentage anyone can check.
_PERCENT_PLACES = 4
_BASE_PLACES = 6

type Data = dict[str, object]


def _exact_value(value: Decimal) -> Decimal:
	return value.copy_abs() if value.is_zero() else value


def amount_text(value: Decimal | None) -> str:
	"""An amount as plain text with at least two decimal places: "1190.00", "0.125"; -0 is 0."""
	if value is None:
		return ""
	found = _exact_value(value)
	if len(found.as_tuple().digits) - 1 - found.adjusted() < 2:
		found = found.quantize(_CENTS, context=_WIDE)
	return f"{found:f}"


def decimal_text(value: Decimal | None) -> str:
	"""A quantity or rate as plain text with the places it was given with: "2", "0.125"; -0 is 0."""
	return "" if value is None else f"{_exact_value(value):f}"


def account_text(value: str) -> str:
	"""An IBAN in groups of four; any other account number as it is."""
	if not is_iban(value):
		return value.strip()
	text = normalised_iban(value)
	return " ".join(text[start : start + 4] for start in range(0, len(text), 4))


def _date(value: datetime.date | None) -> str:
	return value.isoformat() if value is not None else ""


def _scheme(identifier: Identifier) -> str:
	return f"{identifier.scheme}: {identifier.value}" if identifier.scheme else identifier.value


def _joined(*parts: str) -> str:
	return " ".join(part for part in parts if part)


def _party(party: Party | None) -> Data | None:
	if party is None:
		return None
	address = party.address
	return {
		"name": party.name,
		"trade_name": party.trade_name,
		"vat_id": party.vat_id,
		"tax_number": party.tax_number,
		"legal_id": _scheme(party.legal_registration) if party.legal_registration else "",
		"identifiers": [_scheme(identifier) for identifier in party.identifiers],
		"address": [
			line
			for line in (
				address.line_one,
				address.line_two,
				address.line_three,
				_joined(address.postcode, address.city),
			)
			if line
		],
		"country": address.country,
		"country_name": "",
		"contact_name": _joined(party.contact.person, party.contact.department),
		"phone": party.contact.phone,
		"email": party.contact.email,
	}


def _adjustment(item: Adjustment) -> Data:
	return {
		"charge": item.charge,
		"amount": amount_text(item.amount),
		"base_amount": amount_text(item.base_amount),
		"percent": decimal_text(item.percent),
		"reason": item.reason,
		"reason_code": item.reason_code,
		"vat_category": item.vat_category,
		"vat_category_word": CATEGORY_WORDS.get(item.vat_category, ""),
		"vat_rate": decimal_text(item.vat_rate),
	}


def _exact(value: Fraction, places: int) -> Decimal | None:
	"""The fraction as a decimal when it has at most ``places`` decimal places, else None."""
	scaled = value * 10**places
	if scaled.denominator != 1:
		return None
	return Decimal(scaled.numerator) / Decimal(10**places)


def _line_base(line: Line) -> Fraction | None:
	"""What the line comes to before its allowances and charges: the unit price times the quantity, for the
	quantity the price is for."""
	if line.unit_price is None or line.quantity is None:
		return None
	price_for = Fraction(line.price_base_quantity) if line.price_base_quantity is not None else Fraction(1)
	if not price_for:
		return None
	return Fraction(line.unit_price) * Fraction(line.quantity) / price_for


def _with_percent(line: Line, item: Adjustment, data: Data) -> Data:
	"""A line adjustment with its percentage of the base, when the document gives none and it comes out exact:
	the base is the one the document gives, else the price times the quantity."""
	if item.percent is not None or item.amount is None:
		return data
	base = Fraction(item.base_amount) if item.base_amount is not None else _line_base(line)
	if not base:
		return data
	share = _exact(Fraction(item.amount) * 100 / base, _PERCENT_PLACES)
	if share is None or share <= 0:
		return data
	exact_base = _exact(base, _BASE_PLACES)
	return {
		**data,
		"percent": f"{share.normalize():f}",
		"base_amount": data["base_amount"] or (amount_text(exact_base) if exact_base is not None else ""),
	}


def _line(line: Line) -> Data:
	return {
		"position": line.position,
		"item": line.item,
		"description": line.description,
		"seller_item_id": line.seller_item_id,
		"buyer_item_id": line.buyer_item_id,
		"quantity": decimal_text(line.quantity),
		"unit": line.unit,
		"unit_word": UNIT_WORDS.get(line.unit, ""),
		"unit_price": amount_text(line.unit_price),
		"price_base_quantity": decimal_text(line.price_base_quantity),
		"line_net": amount_text(line.net),
		"vat_category": line.vat_category,
		"vat_category_word": CATEGORY_WORDS.get(line.vat_category, ""),
		"vat_rate": decimal_text(line.vat_rate),
		"note": line.note,
		"adjustments": [_with_percent(line, item, _adjustment(item)) for item in line.adjustments],
	}


def _vat(row: VatRow) -> Data:
	return {
		"category": row.category,
		"category_word": CATEGORY_WORDS.get(row.category, ""),
		"rate": decimal_text(row.rate),
		"taxable_amount": amount_text(row.taxable_amount),
		"tax_amount": amount_text(row.tax_amount),
		"exemption_reason": row.exemption_reason,
		"exemption_code": row.exemption_code,
		"description": "",
	}


def _line_sum(lines: Iterable[Line], *, charge: bool) -> str:
	amounts = [
		_exact_value(item.amount)
		for line in lines
		for item in line.adjustments
		if item.charge is charge and item.amount is not None
	]
	return amount_text(sum(amounts, Decimal(0))) if amounts else ""


def _discount(term: DiscountTerm) -> Data:
	return {
		"days": decimal_text(term.days),
		"percent": decimal_text(term.percent),
		"base_amount": amount_text(term.base_amount),
		"amount": amount_text(term.amount),
		"until": _date(term.until),
	}


def _data(reading: Reading) -> Data:
	document = reading.document
	totals = document.totals
	payment = document.payment
	debit = payment.direct_debit
	return {
		"source": E_INVOICE,
		"label": "",
		"confidence": "",
		"file": "",
		"file_name": "",
		"syntax": reading.format.syntax,
		"container": reading.container.value,
		"type_code": document.type_code,
		"type": TYPE_WORDS.get(document.type_code, ""),
		"number": document.number,
		"issue_date": _date(document.issue_date),
		"posting_date": "",
		"currency": document.currency,
		"buyer_reference": document.buyer_reference,
		"order_reference": document.order_reference,
		"sales_order_reference": document.sales_order_reference,
		"contract_reference": document.contract_reference,
		"project_reference": document.project_reference,
		"preceding": [{"number": item.number, "date": _date(item.date)} for item in document.preceding],
		"delivery_date": _date(document.delivery_date),
		"period_start": _date(document.period_start),
		"period_end": _date(document.period_end),
		"seller": _party(document.seller),
		"buyer": _party(document.buyer),
		"payee": _party(document.payee),
		"lines": [_line(line) for line in document.lines],
		"adjustments": [_adjustment(item) for item in document.adjustments],
		"vat": [_vat(row) for row in document.vat],
		"totals": {
			"lines_net": amount_text(totals.lines_net),
			"allowances": amount_text(totals.allowances),
			"charges": amount_text(totals.charges),
			"net": amount_text(totals.net),
			"vat": amount_text(totals.vat),
			"gross": amount_text(totals.gross),
			"prepaid": amount_text(totals.prepaid),
			"rounding": amount_text(totals.rounding),
			"due": amount_text(totals.due),
			"line_allowances": _line_sum(document.lines, charge=False),
			"line_charges": _line_sum(document.lines, charge=True),
		},
		"payment": {
			"means_code": payment.means_code,
			"means": MEANS_WORDS.get(payment.means_code, ""),
			"means_text": payment.means_text,
			"reference": payment.reference,
			"terms": payment.terms,
			"due_date": _date(payment.due_date),
			"credit_transfers": [
				{
					"iban": account_text(account.iban) if account.iban else "",
					"account": account.account,
					"bic": account.bic,
					"holder": account.holder,
					"bank": account.bank,
				}
				for account in payment.credit_transfers
			],
			"direct_debit": None
			if debit is None
			else {
				"mandate": debit.mandate,
				"creditor_id": debit.creditor_id,
				"debited_account": account_text(debit.debited_account) if debit.debited_account else "",
			},
			"discounts": [_discount(term) for term in payment.discounts],
		},
		"notes": list(document.notes),
		"differences": [],
	}


def document_data(result: Reading | Refusal) -> tuple[Data | None, str]:
	"""The data of the e-invoice and "", or None and one of REASONS."""
	if isinstance(result, Refusal):
		return None, _REASONS.get(result.reason, result.reason.value)
	refusing = next((code for code in _REFUSING if result.has(code)), None)
	if refusing is not None:
		return None, refusing.value
	return _data(result), ""
