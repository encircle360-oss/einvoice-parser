"""UN/CEFACT Cross Industry Invoice (CII, D16B as EN 16931 binds it): the syntax of XRechnung in CII and of the
XML that ZUGFeRD 2 and Factur-X embed in a PDF, invoice and credit note alike. The paths are those of the syntax
binding of EN 16931; every profile is read the same way."""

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
	DiscountTerm,
	Document,
	Identifier,
	Line,
	Party,
	Payment,
	Preceding,
	Totals,
	VatRow,
)

NAMESPACE = "urn:un:unece:uncefact:data:standard:CrossIndustryInvoice:100"
ROOT = "{" + NAMESPACE + "}CrossIndustryInvoice"
VAT_TYPES = ("", "VAT")
"""The tax type codes of a row of the VAT breakdown; a row of another tax is no VAT and is left out."""


def _party(node: ET.Element, findings: Findings, where: str) -> Party | None:
	if node is EMPTY:
		return None
	legal = find(node, "SpecifiedLegalOrganization")
	address = find(node, "PostalTradeAddress")
	contact = find(node, "DefinedTradeContact")
	vat_id = tax_number = ""
	for registration in all_of(node, "SpecifiedTaxRegistration", "ID"):
		scheme = attribute(registration, "schemeID").upper()
		if scheme == "VA":
			vat_id = collapse(registration.text)
		elif scheme == "FC":
			tax_number = collapse(registration.text)
	identifiers = [Identifier(text(node, "ID"))] if text(node, "ID") else []
	identifiers += [
		Identifier(collapse(item.text), attribute(item, "schemeID"))
		for item in all_of(node, "GlobalID")
		if collapse(item.text)
	]
	return Party(
		name=text(node, "Name"),
		trade_name=text(legal, "TradingBusinessName"),
		identifiers=tuple(identifiers),
		legal_registration=Identifier(text(legal, "ID"), attribute(find(legal, "ID"), "schemeID"))
		if text(legal, "ID")
		else None,
		vat_id=vat_id,
		tax_number=tax_number,
		address=findings.address(
			Address(
				line_one=text(address, "LineOne"),
				line_two=text(address, "LineTwo"),
				line_three=text(address, "LineThree"),
				postcode=text(address, "PostcodeCode"),
				city=text(address, "CityName"),
				country_text=text(address, "CountryID"),
			),
			f"{where}.address",
		),
		contact=Contact(
			person=text(contact, "PersonName"),
			department=text(contact, "DepartmentName"),
			phone=text(contact, "TelephoneUniversalCommunication", "CompleteNumber"),
			email=text(contact, "EmailURIUniversalCommunication", "URIID"),
		),
	)


def _adjustment(node: ET.Element, findings: Findings, where: str) -> Adjustment:
	tax = find(node, "CategoryTradeTax")
	return Adjustment(
		charge=text(node, "ChargeIndicator", "Indicator").lower() == "true",
		amount=findings.number(text(node, "ActualAmount"), f"{where}.amount"),
		base_amount=findings.number(text(node, "BasisAmount"), f"{where}.base_amount"),
		percent=findings.number(text(node, "CalculationPercent"), f"{where}.percent"),
		reason=text(node, "Reason"),
		reason_code=text(node, "ReasonCode"),
		vat_category=text(tax, "CategoryCode"),
		vat_rate=findings.number(text(tax, "RateApplicablePercent"), f"{where}.vat_rate"),
	)


def _line(node: ET.Element, findings: Findings, where: str) -> Line:
	product = find(node, "SpecifiedTradeProduct")
	agreement = find(node, "SpecifiedLineTradeAgreement")
	price = find(agreement, "NetPriceProductTradePrice")
	quantity = find(node, "SpecifiedLineTradeDelivery", "BilledQuantity")
	settlement = find(node, "SpecifiedLineTradeSettlement")
	tax = find(settlement, "ApplicableTradeTax")
	period = find(settlement, "BillingSpecifiedPeriod")
	return Line(
		position=text(node, "AssociatedDocumentLineDocument", "LineID"),
		item=text(product, "Name"),
		description=text(product, "Description"),
		seller_item_id=text(product, "SellerAssignedID"),
		buyer_item_id=text(product, "BuyerAssignedID"),
		quantity=findings.number(collapse(quantity.text), f"{where}.quantity"),
		unit=attribute(quantity, "unitCode"),
		unit_price=findings.number(text(price, "ChargeAmount"), f"{where}.unit_price"),
		price_base_quantity=findings.number(text(price, "BasisQuantity"), f"{where}.price_base_quantity"),
		net=findings.number(
			text(settlement, "SpecifiedTradeSettlementLineMonetarySummation", "LineTotalAmount"),
			f"{where}.net",
		),
		vat_category=text(tax, "CategoryCode"),
		vat_rate=findings.number(text(tax, "RateApplicablePercent"), f"{where}.vat_rate"),
		note=text(node, "AssociatedDocumentLineDocument", "IncludedNote", "Content"),
		adjustments=tuple(
			_adjustment(item, findings, f"{where}.adjustments[{index}]")
			for index, item in enumerate(all_of(settlement, "SpecifiedTradeAllowanceCharge"))
		),
		period_start=findings.cii_date(period, "StartDateTime", where=f"{where}.period_start"),
		period_end=findings.cii_date(period, "EndDateTime", where=f"{where}.period_end"),
		order_line_reference=text(agreement, "BuyerOrderReferencedDocument", "LineID"),
	)


def _vat(node: ET.Element, findings: Findings, where: str) -> VatRow:
	return VatRow(
		category=text(node, "CategoryCode"),
		rate=findings.number(text(node, "RateApplicablePercent"), f"{where}.rate"),
		taxable_amount=findings.number(text(node, "BasisAmount"), f"{where}.taxable_amount"),
		tax_amount=findings.number(text(node, "CalculatedAmount"), f"{where}.tax_amount"),
		exemption_reason=text(node, "ExemptionReason"),
		exemption_code=text(node, "ExemptionReasonCode"),
	)


def _vat_totals(totals: list[ET.Element], currency: str) -> tuple[ET.Element, ET.Element | None]:
	"""The VAT total in the currency of the document (BT-110) and the one in the accounting currency (BT-111), when
	the document gives two. EN 16931 prescribes no order: the one whose currencyID is the currency of the document
	is BT-110, else the first."""
	if not totals:
		return EMPTY, None
	own = next((item for item in totals if attribute(item, "currencyID") == currency), totals[0])
	other = next((item for item in totals if item is not own), None)
	return own, other


def _account(node: ET.Element) -> Account | None:
	"""The account of a payment means: one with a number or at least a BIC, None for a means without either."""
	account = find(node, "PayeePartyCreditorFinancialAccount")
	bank = find(node, "PayeeSpecifiedCreditorFinancialInstitution")
	iban, other, bic = text(account, "IBANID"), text(account, "ProprietaryID"), text(bank, "BICID")
	if not (iban or other or bic):
		return None
	return Account(
		iban=iban,
		account="" if iban else other,
		bic=bic,
		holder=text(account, "AccountName"),
		bank=text(bank, "Name"),
	)


def _discount(node: ET.Element, findings: Findings, where: str) -> DiscountTerm:
	return DiscountTerm(
		days=findings.number(text(node, "BasisPeriodMeasure"), f"{where}.days"),
		percent=findings.number(text(node, "CalculationPercent"), f"{where}.percent"),
		base_amount=findings.number(text(node, "BasisAmount"), f"{where}.base_amount"),
		amount=findings.number(text(node, "ActualDiscountAmount"), f"{where}.amount"),
		until=findings.cii_date(node, "BasisDateTime", where=f"{where}.until"),
	)


def _payment(settlement: ET.Element, findings: Findings) -> Payment:
	means = all_of(settlement, "SpecifiedTradeSettlementPaymentMeans")
	terms = find(settlement, "SpecifiedTradePaymentTerms")
	written = block(terms, "Description")
	remaining, structured = payment_terms(written)
	discounts = tuple(
		_discount(item, findings, f"payment.discounts[{index}]")
		for index, item in enumerate(all_of(terms, "ApplicableTradePaymentDiscountTerms"))
	)
	return Payment(
		means_codes=tuple(text(item, "TypeCode") for item in means),
		means_text=text(means[0], "Information") if means else "",
		reference=text(settlement, "PaymentReference"),
		terms=remaining,
		terms_text=written,
		due_date=findings.cii_date(terms, "DueDateDateTime", where="payment.due_date"),
		accounts=tuple(account for item in means if (account := _account(item)) is not None),
		mandate=text(terms, "DirectDebitMandateID"),
		creditor_id=text(settlement, "CreditorReferenceID"),
		debited_account=first([text(item, "PayerPartyDebtorFinancialAccount", "IBANID") for item in means]),
		discounts=discounts or structured,
	)


def read(root: ET.Element, findings: Findings) -> tuple[Document, str]:
	document = find(root, "ExchangedDocument")
	trade = find(root, "SupplyChainTradeTransaction")
	agreement = find(trade, "ApplicableHeaderTradeAgreement")
	delivery = find(trade, "ApplicableHeaderTradeDelivery")
	settlement = find(trade, "ApplicableHeaderTradeSettlement")
	period = find(settlement, "BillingSpecifiedPeriod")
	sums = find(settlement, "SpecifiedTradeSettlementHeaderMonetarySummation")
	payee = _party(find(settlement, "PayeeTradeParty"), findings, "payee")
	vat_total, accounting = _vat_totals(
		all_of(sums, "TaxTotalAmount"), text(settlement, "InvoiceCurrencyCode")
	)

	data = Document(
		type_code=text(document, "TypeCode"),
		number=text(document, "ID"),
		issue_date=findings.cii_date(document, "IssueDateTime", where="issue_date"),
		currency=text(settlement, "InvoiceCurrencyCode"),
		buyer_reference=text(agreement, "BuyerReference"),
		order_reference=text(agreement, "BuyerOrderReferencedDocument", "IssuerAssignedID"),
		sales_order_reference=text(agreement, "SellerOrderReferencedDocument", "IssuerAssignedID"),
		contract_reference=text(agreement, "ContractReferencedDocument", "IssuerAssignedID"),
		project_reference=text(agreement, "SpecifiedProcuringProject", "ID"),
		preceding=tuple(
			Preceding(
				text(item, "IssuerAssignedID"),
				findings.cii_date(item, "FormattedIssueDateTime", where=f"preceding[{index}].date"),
			)
			for index, item in enumerate(all_of(settlement, "InvoiceReferencedDocument"))
		),
		delivery_date=findings.cii_date(
			delivery, "ActualDeliverySupplyChainEvent", "OccurrenceDateTime", where="delivery_date"
		),
		period_start=findings.cii_date(period, "StartDateTime", where="period_start"),
		period_end=findings.cii_date(period, "EndDateTime", where="period_end"),
		seller=_party(find(agreement, "SellerTradeParty"), findings, "seller"),
		buyer=_party(find(agreement, "BuyerTradeParty"), findings, "buyer"),
		payee=payee if payee and (payee.name or payee.identifiers or payee.legal_registration) else None,
		delivery=_party(find(delivery, "ShipToTradeParty"), findings, "delivery"),
		lines=tuple(
			_line(item, findings, f"lines[{index}]")
			for index, item in enumerate(all_of(trade, "IncludedSupplyChainTradeLineItem"))
		),
		adjustments=tuple(
			_adjustment(item, findings, f"adjustments[{index}]")
			for index, item in enumerate(all_of(settlement, "SpecifiedTradeAllowanceCharge"))
		),
		vat=tuple(
			_vat(item, findings, f"vat[{index}]")
			for index, item in enumerate(
				item
				for item in all_of(settlement, "ApplicableTradeTax")
				if text(item, "TypeCode") in VAT_TYPES
			)
		),
		totals=Totals(
			lines_net=findings.number(text(sums, "LineTotalAmount"), "totals.lines_net"),
			allowances=findings.number(text(sums, "AllowanceTotalAmount"), "totals.allowances"),
			charges=findings.number(text(sums, "ChargeTotalAmount"), "totals.charges"),
			net=findings.number(text(sums, "TaxBasisTotalAmount"), "totals.net"),
			vat=findings.number(text(vat_total), "totals.vat"),
			gross=findings.number(text(sums, "GrandTotalAmount"), "totals.gross"),
			prepaid=findings.number(text(sums, "TotalPrepaidAmount"), "totals.prepaid"),
			rounding=findings.number(text(sums, "RoundingAmount"), "totals.rounding"),
			due=findings.number(text(sums, "DuePayableAmount"), "totals.due"),
			vat_accounting=findings.number(text(accounting), "totals.vat_accounting")
			if accounting is not None
			else None,
			vat_accounting_currency=attribute(accounting, "currencyID") if accounting is not None else "",
		),
		payment=_payment(settlement, findings),
		notes=tuple(
			note for item in all_of(document, "IncludedNote", "Content") if (note := collapse(item.text))
		),
		attached_names=tuple(
			name
			for item in all_of(agreement, "AdditionalReferencedDocument", "AttachmentBinaryObject")
			if (name := attribute(item, "filename"))
		),
	)
	specification = text(root, "ExchangedDocumentContext", "GuidelineSpecifiedDocumentContextParameter", "ID")
	return data, specification


FORMAT = FormatModule(
	syntax="cii", label="UN/CEFACT Cross Industry Invoice", roots=frozenset({ROOT}), read=read
)
