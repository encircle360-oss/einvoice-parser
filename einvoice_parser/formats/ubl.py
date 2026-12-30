"""OASIS UBL 2.1 as EN 16931 binds it: Invoice and CreditNote, the syntax of XRechnung in UBL and of Peppol BIS
Billing. The paths are those of the syntax binding of EN 16931; every profile is read the same way."""

import xml.etree.ElementTree as ET

from einvoice_parser._tree import (
	EMPTY,
	all_of,
	attribute,
	block,
	collapse,
	find,
	first,
	payment_terms,
	text,
)
from einvoice_parser.formats.base import FormatModule
from einvoice_parser.formats.findings import Findings
from einvoice_parser.model import (
	Account,
	Address,
	Adjustment,
	Contact,
	Document,
	Identifier,
	Line,
	Party,
	Payment,
	Preceding,
	Totals,
	VatRow,
	is_iban,
)

INVOICE = "{urn:oasis:names:specification:ubl:schema:xsd:Invoice-2}Invoice"
CREDIT_NOTE = "{urn:oasis:names:specification:ubl:schema:xsd:CreditNote-2}CreditNote"
SEPA = "SEPA"
"""The scheme of a PartyIdentification that is the SEPA creditor identifier, not an identifier of the party."""
VAT = "VAT"
PROJECT = "50"
"""The document type code of an AdditionalDocumentReference that is the project reference (BT-11) of a credit
note, which has no ProjectReference."""


def _address(node: ET.Element) -> Address:
	return Address(
		line_one=text(node, "StreetName"),
		line_two=text(node, "AdditionalStreetName"),
		line_three=text(node, "AddressLine", "Line"),
		postcode=text(node, "PostalZone"),
		city=text(node, "CityName"),
		country_text=text(node, "Country", "IdentificationCode"),
	)


def _party(node: ET.Element, findings: Findings, where: str) -> Party | None:
	"""A cac:Party; the party of a role, such as AccountingSupplierParty, holds it, a PayeeParty is one."""
	if node is EMPTY:
		return None
	legal = find(node, "PartyLegalEntity")
	contact = find(node, "Contact")
	trade = text(node, "PartyName", "Name")
	registered = text(legal, "RegistrationName")
	schemes = [
		(text(item, "TaxScheme", "ID").upper(), text(item, "CompanyID"))
		for item in all_of(node, "PartyTaxScheme")
	]
	return Party(
		name=registered or trade,
		trade_name=trade if registered and trade != registered else "",
		identifiers=tuple(
			Identifier(text(item, "ID"), attribute(find(item, "ID"), "schemeID"))
			for item in all_of(node, "PartyIdentification")
			if text(item, "ID") and attribute(find(item, "ID"), "schemeID").upper() != SEPA
		),
		legal_registration=Identifier(
			text(legal, "CompanyID"), attribute(find(legal, "CompanyID"), "schemeID")
		)
		if text(legal, "CompanyID")
		else None,
		vat_id=first([value for scheme, value in schemes if scheme == VAT]),
		tax_number=first([value for scheme, value in schemes if scheme and scheme != VAT]),
		address=findings.address(_address(find(node, "PostalAddress")), f"{where}.address"),
		contact=Contact(
			person=text(contact, "Name"),
			phone=text(contact, "Telephone"),
			email=text(contact, "ElectronicMail"),
		),
	)


def _delivery(node: ET.Element, findings: Findings) -> Party | None:
	"""The party delivered to: the name of the DeliveryParty and the address of the DeliveryLocation."""
	party = find(node, "DeliveryParty")
	location = find(node, "DeliveryLocation")
	if party is EMPTY and location is EMPTY:
		return None
	address = findings.address(_address(find(location, "Address")), "delivery.address")
	return Party(name=text(party, "PartyName", "Name"), address=address)


def _adjustment(node: ET.Element, findings: Findings, where: str) -> Adjustment:
	category = find(node, "TaxCategory")
	return Adjustment(
		charge=text(node, "ChargeIndicator").lower() == "true",
		amount=findings.number(text(node, "Amount"), f"{where}.amount"),
		base_amount=findings.number(text(node, "BaseAmount"), f"{where}.base_amount"),
		percent=findings.number(text(node, "MultiplierFactorNumeric"), f"{where}.percent"),
		reason=text(node, "AllowanceChargeReason"),
		reason_code=text(node, "AllowanceChargeReasonCode"),
		vat_category=text(category, "ID"),
		vat_rate=findings.number(text(category, "Percent"), f"{where}.vat_rate"),
	)


def _line(node: ET.Element, findings: Findings, where: str) -> Line:
	item = find(node, "Item")
	tax = find(item, "ClassifiedTaxCategory")
	price = find(node, "Price")
	quantity = find(node, "InvoicedQuantity")
	if quantity is EMPTY:
		quantity = find(node, "CreditedQuantity")
	return Line(
		position=text(node, "ID"),
		item=text(item, "Name"),
		description=text(item, "Description"),
		seller_item_id=text(item, "SellersItemIdentification", "ID"),
		buyer_item_id=text(item, "BuyersItemIdentification", "ID"),
		quantity=findings.number(collapse(quantity.text), f"{where}.quantity"),
		unit=attribute(quantity, "unitCode"),
		unit_price=findings.number(text(price, "PriceAmount"), f"{where}.unit_price"),
		price_base_quantity=findings.number(text(price, "BaseQuantity"), f"{where}.price_base_quantity"),
		net=findings.number(text(node, "LineExtensionAmount"), f"{where}.net"),
		vat_category=text(tax, "ID"),
		vat_rate=findings.number(text(tax, "Percent"), f"{where}.vat_rate"),
		note=text(node, "Note"),
		adjustments=tuple(
			_adjustment(found, findings, f"{where}.adjustments[{index}]")
			for index, found in enumerate(all_of(node, "AllowanceCharge"))
		),
		period_start=findings.date(text(node, "InvoicePeriod", "StartDate"), f"{where}.period_start"),
		period_end=findings.date(text(node, "InvoicePeriod", "EndDate"), f"{where}.period_end"),
		order_line_reference=text(node, "OrderLineReference", "LineID"),
	)


def _vat(node: ET.Element, findings: Findings, where: str) -> VatRow:
	category = find(node, "TaxCategory")
	return VatRow(
		category=text(category, "ID"),
		rate=findings.number(text(category, "Percent"), f"{where}.rate"),
		taxable_amount=findings.number(text(node, "TaxableAmount"), f"{where}.taxable_amount"),
		tax_amount=findings.number(text(node, "TaxAmount"), f"{where}.tax_amount"),
		exemption_reason=text(category, "TaxExemptionReason"),
		exemption_code=text(category, "TaxExemptionReasonCode"),
	)


def _tax_totals(totals: list[ET.Element], currency: str) -> tuple[ET.Element, ET.Element | None]:
	"""The TaxTotal in the currency of the document (BT-110) and the one in the accounting currency (BT-111), when
	the document gives two. EN 16931 prescribes no order: the one whose TaxAmount is in the currency of the
	document is BT-110, else the one with the subtotals, else the first."""
	if not totals:
		return EMPTY, None
	own = next(
		(
			item
			for item in totals
			if currency and attribute(find(item, "TaxAmount"), "currencyID") == currency
		),
		next((item for item in totals if find(item, "TaxSubtotal") is not EMPTY), totals[0]),
	)
	other = next((item for item in totals if item is not own), None)
	return own, other


def _account(node: ET.Element) -> Account:
	number = text(node, "ID")
	iban = is_iban(number)
	return Account(
		iban=number if iban else "",
		account="" if iban else number,
		bic=text(node, "FinancialInstitutionBranch", "ID"),
		holder=text(node, "Name"),
		bank=text(node, "FinancialInstitutionBranch", "Name"),
	)


def _payment(root: ET.Element, findings: Findings) -> Payment:
	means = all_of(root, "PaymentMeans")
	written = block(root, "PaymentTerms", "Note")
	remaining, discounts = payment_terms(written)
	due = findings.date(text(root, "DueDate"), "payment.due_date")
	for index, item in enumerate(means):
		due = due or findings.date(text(item, "PaymentDueDate"), f"payment.means[{index}].due_date")
	return Payment(
		means_codes=tuple(text(item, "PaymentMeansCode") for item in means),
		means_text=attribute(find(means[0], "PaymentMeansCode"), "name") if means else "",
		reference=first([text(item, "PaymentID") for item in means]),
		terms=remaining,
		terms_text=written,
		due_date=due,
		accounts=tuple(
			_account(account)
			for item in means
			if (account := find(item, "PayeeFinancialAccount")) is not EMPTY
		),
		mandate=first([text(item, "PaymentMandate", "ID") for item in means]),
		creditor_id=first(
			[
				text(item, "ID")
				for item in (
					*all_of(root, "PayeeParty", "PartyIdentification"),
					*all_of(root, "AccountingSupplierParty", "Party", "PartyIdentification"),
				)
				if attribute(find(item, "ID"), "schemeID").upper() == SEPA
			]
		),
		debited_account=first(
			[text(item, "PaymentMandate", "PayerFinancialAccount", "ID") for item in means]
		),
		discounts=discounts,
	)


def read(root: ET.Element, findings: Findings) -> tuple[Document, str]:
	credit_note = root.tag == CREDIT_NOTE
	period = find(root, "InvoicePeriod")
	order = find(root, "OrderReference")
	totals = find(root, "LegalMonetaryTotal")
	payee = _party(find(root, "PayeeParty"), findings, "payee")
	own, accounting = _tax_totals(all_of(root, "TaxTotal"), text(root, "DocumentCurrencyCode"))
	data = Document(
		type_code=text(root, "CreditNoteTypeCode" if credit_note else "InvoiceTypeCode"),
		number=text(root, "ID"),
		issue_date=findings.date(text(root, "IssueDate"), "issue_date"),
		currency=text(root, "DocumentCurrencyCode"),
		buyer_reference=text(root, "BuyerReference"),
		order_reference=text(order, "ID"),
		sales_order_reference=text(order, "SalesOrderID"),
		contract_reference=text(root, "ContractDocumentReference", "ID"),
		project_reference=text(root, "ProjectReference", "ID")
		or first(
			[
				text(item, "ID")
				for item in all_of(root, "AdditionalDocumentReference")
				if text(item, "DocumentTypeCode") == PROJECT
			]
		),
		preceding=tuple(
			Preceding(text(item, "ID"), findings.date(text(item, "IssueDate"), f"preceding[{index}].date"))
			for index, item in enumerate(all_of(root, "BillingReference", "InvoiceDocumentReference"))
		),
		delivery_date=findings.date(text(root, "Delivery", "ActualDeliveryDate"), "delivery_date"),
		period_start=findings.date(text(period, "StartDate"), "period_start"),
		period_end=findings.date(text(period, "EndDate"), "period_end"),
		seller=_party(find(root, "AccountingSupplierParty", "Party"), findings, "seller"),
		buyer=_party(find(root, "AccountingCustomerParty", "Party"), findings, "buyer"),
		payee=payee if payee and (payee.name or payee.identifiers or payee.legal_registration) else None,
		delivery=_delivery(find(root, "Delivery"), findings),
		lines=tuple(
			_line(item, findings, f"lines[{index}]")
			for index, item in enumerate(all_of(root, "CreditNoteLine" if credit_note else "InvoiceLine"))
		),
		adjustments=tuple(
			_adjustment(item, findings, f"adjustments[{index}]")
			for index, item in enumerate(all_of(root, "AllowanceCharge"))
		),
		vat=tuple(
			_vat(item, findings, f"vat[{index}]")
			for index, item in enumerate(all_of(root, "TaxTotal", "TaxSubtotal"))
		),
		totals=Totals(
			lines_net=findings.number(text(totals, "LineExtensionAmount"), "totals.lines_net"),
			allowances=findings.number(text(totals, "AllowanceTotalAmount"), "totals.allowances"),
			charges=findings.number(text(totals, "ChargeTotalAmount"), "totals.charges"),
			net=findings.number(text(totals, "TaxExclusiveAmount"), "totals.net"),
			vat=findings.number(text(own, "TaxAmount"), "totals.vat"),
			gross=findings.number(text(totals, "TaxInclusiveAmount"), "totals.gross"),
			prepaid=findings.number(text(totals, "PrepaidAmount"), "totals.prepaid"),
			rounding=findings.number(text(totals, "PayableRoundingAmount"), "totals.rounding"),
			due=findings.number(text(totals, "PayableAmount"), "totals.due"),
			vat_accounting=findings.number(text(accounting, "TaxAmount"), "totals.vat_accounting")
			if accounting is not None
			else None,
			vat_accounting_currency=attribute(find(accounting, "TaxAmount"), "currencyID")
			if accounting is not None
			else "",
		),
		payment=_payment(root, findings),
		notes=tuple(note for item in all_of(root, "Note") if (note := collapse(item.text))),
		attached_names=tuple(
			name
			for item in all_of(
				root, "AdditionalDocumentReference", "Attachment", "EmbeddedDocumentBinaryObject"
			)
			if (name := attribute(item, "filename"))
		),
	)
	return data, text(root, "CustomizationID")


FORMAT = FormatModule(syntax="ubl", label="OASIS UBL 2.1", roots=frozenset({INVOICE, CREDIT_NOTE}), read=read)
