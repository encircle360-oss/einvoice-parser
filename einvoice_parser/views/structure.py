"""The structure of a document as the documents pack of Automatisierungsbote holds it: the full structure of its
``schema.SPEC`` (every section, list and field, the ones only a reading of a printed document fills left empty)
and ``_meta``. Every value is a string and "" says the e-invoice does not carry it; amounts and quantities are
plain decimal numbers with their sign and the places the document gives, dates ISO dates, and the codes are mapped
to the words of `DOCUMENT_TYPES`, `VAT_CATEGORIES` and `PAYMENT_MEANS`.

The view is tolerant: findings do not refuse; a value that could not be read is "". The keys are those of the
SPEC of Automatisierungsbote 0.11; the pack keeps its own ``complete`` for its model answers."""

import datetime
from decimal import Decimal

from einvoice_parser.model import Address, Line, Party, Payment, Totals, VatRow
from einvoice_parser.result import Container, Reading, Reason, Refusal

TOO_LARGE = "too_large"
NOT_XML = "not_xml"
DOCTYPE = "doctype"
NOT_AN_EINVOICE = "not_an_einvoice"
UNREADABLE_PDF = "unreadable_pdf"
ENCRYPTED_PDF = "encrypted_pdf"
NO_EMBEDDED_XML = "no_embedded_xml"
REASONS = (TOO_LARGE, NOT_XML, DOCTYPE, NOT_AN_EINVOICE, UNREADABLE_PDF, ENCRYPTED_PDF, NO_EMBEDDED_XML)
"""The reasons this view answers, the seven the documents pack knows."""

_REASONS = {Reason.TOO_DEEP: NOT_XML, Reason.UNSUPPORTED_FORMAT: NOT_AN_EINVOICE}

# UNTDID 1001 document type codes -> the word of the structure; any other code is "other".
DOCUMENT_TYPES = {
	"380": "invoice",
	"389": "invoice",
	"326": "invoice",
	"383": "invoice",
	"386": "invoice",
	"751": "invoice",
	"384": "correction",
	"381": "credit_note",
	"261": "credit_note",
	"262": "credit_note",
	"296": "credit_note",
	"308": "credit_note",
	"81": "credit_note",
	"83": "credit_note",
	"532": "credit_note",
	"325": "proforma",
}
# UNTDID 5305 VAT category codes -> the word of the structure; a code that is not here stays empty.
VAT_CATEGORIES = {
	"S": "standard",
	"L": "standard",
	"M": "standard",
	"Z": "zero",
	"E": "exempt",
	"AE": "reverse_charge",
	"K": "intra_community",
	"G": "export",
	"O": "not_subject",
}
# UNTDID 4461 payment means codes -> how the invoice is paid; a code that is not here says nothing.
PAYMENT_MEANS = {
	"2": "transfer",
	"3": "direct_debit",
	"10": "cash",
	"20": "other",
	"30": "transfer",
	"31": "transfer",
	"42": "transfer",
	"48": "card",
	"49": "direct_debit",
	"54": "card",
	"55": "card",
	"58": "transfer",
	"59": "direct_debit",
}
SYNTAXES = {"cii": "CII", "ubl": "UBL"}
# UN/ECE Recommendation 20 codes that name the same unit as another one: the piece is H87, EA, NAR, XPP and C62.
UNIT_GROUPS = {"H87": "C62", "EA": "C62", "NAR": "C62", "XPP": "C62"}

type Data = dict[str, object]


def unit_group(code: str) -> str:
	"""The code of the unit group a UN/ECE unit code belongs to, so that H87 and EA compare equal to C62."""
	code = code.strip().upper()
	return UNIT_GROUPS.get(code, code)


def _number(value: Decimal | None) -> str:
	return "" if value is None else format(value, "f")


def _date(value: datetime.date | None) -> str:
	return value.isoformat() if value is not None else ""


def _address(address: Address) -> Data:
	return {
		"street": address.line_one,
		"address_line_2": " ".join(line for line in (address.line_two, address.line_three) if line),
		"postcode": address.postcode,
		"city": address.city,
		"country": address.country_text,
	}


def _identifier(party: Party) -> str:
	return party.identifiers[0].value if party.identifiers else ""


def _seller(party: Party | None) -> Data:
	party = party or Party()
	return {
		"name": party.name,
		"trading_name": party.trade_name,
		**_address(party.address),
		"vat_id": party.vat_id,
		"tax_number": party.tax_number,
		"registration": party.legal_registration.value if party.legal_registration else "",
		"contact_name": party.contact.person,
		"email": party.contact.email,
		"phone": party.contact.phone,
	}


def _buyer(party: Party | None) -> Data:
	party = party or Party()
	return {
		"name": party.name,
		**_address(party.address),
		"vat_id": party.vat_id,
		"customer_number": _identifier(party),
	}


def _means(payment: Payment) -> str:
	return next((word for code in payment.means_codes if (word := PAYMENT_MEANS.get(code, ""))), "")


def _status(means: str, totals: Totals) -> str:
	if means == "direct_debit":
		return "debit_announced"
	paid = totals.due is not None and totals.due == 0 and totals.prepaid is not None and totals.prepaid > 0
	return "paid" if paid else ""


def _payment(payment: Payment, totals: Totals) -> Data:
	means = _means(payment)
	discount = payment.discounts[0] if payment.discounts else None
	return {
		"means": means,
		"status": _status(means, totals),
		"status_text": "",
		"accounts": [
			{
				"iban": account.iban or account.account,
				"bic": account.bic,
				"account_holder": account.holder,
				"bank_name": account.bank,
				"role": "",
			}
			for account in payment.accounts
		],
		"mandate_reference": payment.mandate,
		"creditor_identifier": payment.creditor_id,
		"debited_iban": payment.debited_account,
		"payment_reference": payment.reference,
		"terms_text": payment.terms_text,
		"due_date": _date(payment.due_date),
		"discount_percent": _number(discount.percent) if discount else "",
		"discount_days": _number(discount.days) if discount else "",
		"discount_amount": _number(discount.amount) if discount else "",
		"discount_date": _date(discount.until) if discount else "",
	}


def _sum(line: Line, *, charge: bool) -> str:
	amounts = [item.amount for item in line.adjustments if item.charge is charge and item.amount is not None]
	return format(sum(amounts, Decimal(0)), "f") if amounts else ""


def _line(line: Line) -> Data:
	return {
		"position": line.position,
		"item_name": line.item,
		"description": line.description,
		"seller_item_number": line.seller_item_id,
		"quantity": _number(line.quantity),
		"unit": line.unit,
		"unit_net_price": _number(line.unit_price),
		"allowance_amount": _sum(line, charge=False),
		"charge_amount": _sum(line, charge=True),
		"line_net_amount": _number(line.net),
		"vat_rate": _number(line.vat_rate),
		"vat_category": VAT_CATEGORIES.get(line.vat_category, ""),
		"period_start": _date(line.period_start),
		"period_end": _date(line.period_end),
		"order_line_reference": line.order_line_reference,
	}


def _vat(row: VatRow) -> Data:
	return {
		"category": VAT_CATEGORIES.get(row.category, ""),
		"rate": _number(row.rate),
		"taxable_amount": _number(row.taxable_amount),
		"tax_amount": _number(row.tax_amount),
		"exemption_reason": row.exemption_reason,
	}


def _type(code: str, root: str) -> str:
	if code:
		return DOCUMENT_TYPES.get(code, "other")
	return "credit_note" if root == "CreditNote" else ""


def _structure(reading: Reading) -> Data:
	document = reading.document
	totals = document.totals
	payment = document.payment
	preceding = document.preceding[0] if document.preceding else None
	payee = document.payee or Party()
	delivery = document.delivery or Party()
	meta: Data = {
		"syntax": SYNTAXES.get(reading.format.syntax, reading.format.syntax.upper()),
		"type_code": document.type_code,
		"means_codes": list(payment.means_codes),
		"means_undefined": bool(payment.means_codes) and not _means(payment),
	}
	if reading.container == Container.PDF:
		meta["attachment"] = reading.attachment
	return {
		"document": {
			"number": document.number,
			"issue_date": _date(document.issue_date),
			"type": _type(document.type_code, reading.format.root),
			"currency": document.currency,
			"buyer_reference": document.buyer_reference,
			"order_reference": document.order_reference,
			"contract_reference": document.contract_reference,
			"preceding_invoice_number": preceding.number if preceding else "",
			"preceding_invoice_date": _date(preceding.date) if preceding else "",
			"delivery_date": _date(document.delivery_date),
			"period_start": _date(document.period_start),
			"period_end": _date(document.period_end),
			"notes": [{"text": note} for note in document.notes],
		},
		"seller": _seller(document.seller),
		"buyer": _buyer(document.buyer),
		"addressee": {"kind": "", "name_as_printed": "", "evidence": ""},
		"payee": {"name": payee.name, "identifier": _identifier(payee)},
		"delivery": {"name": delivery.name, **_address(delivery.address)},
		"payment": _payment(payment, totals),
		"totals": {
			"sum_of_line_net": _number(totals.lines_net),
			"allowances": _number(totals.allowances),
			"charges": _number(totals.charges),
			"total_net": _number(totals.net),
			"total_vat": _number(totals.vat),
			"total_gross": _number(totals.gross),
			"prepaid": _number(totals.prepaid),
			"rounding": _number(totals.rounding),
			"amount_due": _number(totals.due),
		},
		"documents": {"count": "", "further": []},
		"vat_breakdown": [_vat(row) for row in document.vat],
		"lines": [_line(line) for line in document.lines],
		"uncertain": [],
		"_meta": meta,
	}


def structure(result: Reading | Refusal) -> tuple[Data | None, str]:
	"""The structure of the e-invoice and "", or None and one of REASONS."""
	if isinstance(result, Refusal):
		return None, _REASONS.get(result.reason, result.reason.value)
	return _structure(result), ""
