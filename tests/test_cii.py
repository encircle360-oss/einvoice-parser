"""UN/CEFACT Cross Industry Invoice read into the model: the business terms, a credit note and a direct debit,
smaller documents, encodings, numbers and dates. The cases are those the two readers the library replaces prove,
written against the full model."""

import datetime
from decimal import Decimal
from unittest import TestCase

import einvoice_parser
from einvoice_parser.model import Account, DirectDebit, DiscountTerm, Document, Identifier, Preceding
from einvoice_parser.result import MAX_LINES, FindingCode, Reading
from tests.bounds import measured
from tests.samples import compact as files
from tests.samples import documents as samples
from tests.samples.documents import x


def reading(content: bytes) -> Reading:
	result = einvoice_parser.read(content)
	assert isinstance(result, Reading), result
	return result


def read(content: bytes) -> Document:
	return reading(content).document


def cii(*content: object) -> bytes:
	return samples.document(samples.CII_ROOT, *content)


def numbered(*content: object) -> bytes:
	return cii(x("rsm:ExchangedDocument", x("ram:ID", "X-1")), *content)


class InvoiceTest(TestCase):
	def setUp(self) -> None:
		self.reading = reading(samples.cii())
		self.data = self.reading.document

	def test_the_head(self) -> None:
		data = self.data
		self.assertEqual((data.type_code, data.number), ("380", "R-2027-0042"))
		self.assertEqual((data.issue_date, data.currency), (datetime.date(2027, 1, 15), "EUR"))
		self.assertEqual(
			(data.buyer_reference, data.order_reference, data.sales_order_reference),
			("04011000-12345-34", "PO-2027-11", "SO-9"),
		)
		self.assertEqual((data.contract_reference, data.project_reference), ("CONTRACT-3", "PROJECT-8"))
		self.assertEqual(
			(data.delivery_date, data.period_start, data.period_end),
			(datetime.date(2027, 1, 10), datetime.date(2027, 1, 1), datetime.date(2027, 1, 31)),
		)
		self.assertEqual(data.notes, ("Thank you for your order.",))

	def test_the_syntax_the_profile_and_the_container(self) -> None:
		self.assertEqual(
			(self.reading.format.syntax, self.reading.format.root, self.reading.format.profile),
			("cii", "CrossIndustryInvoice", "en16931"),
		)
		self.assertEqual((self.reading.container, self.reading.findings), ("xml", ()))

	def test_the_seller_with_its_identifiers(self) -> None:
		seller = self.data.seller
		assert seller is not None
		self.assertEqual((seller.name, seller.trade_name), ("Muster Software GmbH", "Muster Software"))
		self.assertEqual((seller.vat_id, seller.tax_number), ("DE123456789", "27/123/45678"))
		self.assertEqual(seller.legal_registration, Identifier("HRB 12345", "0002"))
		self.assertEqual(seller.identifiers, (Identifier("SELLER-17"),))
		self.assertEqual(
			(seller.address.line_one, seller.address.postcode, seller.address.city),
			("Beispielweg 1", "10115", "Berlin"),
		)
		self.assertEqual(seller.address.country, "DE")
		self.assertEqual(
			(seller.contact.person, seller.contact.phone, seller.contact.email),
			("Erika Beispiel", "+49 30 5550100", "erika@example.com"),
		)

	def test_the_buyer(self) -> None:
		buyer = self.data.buyer
		assert buyer is not None
		self.assertEqual((buyer.name, buyer.vat_id), ("Beispiel Handel AG", ""))
		self.assertEqual((buyer.address.line_one, buyer.address.country), ("Probestrasse 2", "DE"))

	def test_the_lines(self) -> None:
		first, second = self.data.lines
		self.assertEqual(
			(first.position, first.item, first.quantity, first.unit), ("1", "Consulting", Decimal(10), "HUR")
		)
		self.assertEqual((str(first.unit_price), str(first.net)), ("100.00", "1000.00"))
		self.assertEqual((first.vat_category, str(first.vat_rate)), ("S", "19.00"))
		self.assertEqual((second.unit, str(second.vat_rate)), ("H87", "7"))
		self.assertEqual((first.seller_item_id, first.description), ("ART-1", "Description of Consulting"))

	def test_a_document_allowance(self) -> None:
		(allowance,) = self.data.adjustments
		self.assertEqual(
			(allowance.charge, str(allowance.amount), allowance.reason, allowance.reason_code),
			(False, "100.00", "Volume discount", "95"),
		)
		self.assertEqual((allowance.vat_category, str(allowance.vat_rate)), ("S", "19"))

	def test_the_vat_breakdown_has_a_row_per_rate(self) -> None:
		self.assertEqual(
			[
				(row.category, str(row.rate), str(row.taxable_amount), str(row.tax_amount))
				for row in self.data.vat
			],
			[("S", "19.00", "900.00", "171.00"), ("S", "7", "100.00", "7.00")],
		)

	def test_the_totals(self) -> None:
		totals = self.data.totals
		self.assertEqual(
			[str(value) for value in (totals.lines_net, totals.allowances, totals.net, totals.vat)],
			["1100.00", "100.00", "1000.00", "178.00"],
		)
		self.assertEqual(
			[str(value) for value in (totals.gross, totals.prepaid, totals.due)],
			["1178.00", "78.00", "1100.00"],
		)
		self.assertEqual((totals.charges, totals.rounding), (None, None))

	def test_the_payment_by_credit_transfer(self) -> None:
		payment = self.data.payment
		self.assertEqual((payment.means_code, payment.means_text), ("58", "Payment by transfer"))
		self.assertEqual(
			(payment.reference, payment.due_date), ("R-2027-0042 Muster", datetime.date(2027, 2, 14))
		)
		self.assertEqual(payment.terms, "Payable within 30 days.")
		self.assertEqual(
			payment.credit_transfers,
			(Account(iban=samples.SELLER_IBAN, bic="EXAMPLEXXX", holder="Muster Software GmbH"),),
		)
		self.assertIsNone(payment.direct_debit)

	def test_the_early_payment_discount_of_the_structured_terms(self) -> None:
		payment = self.data.payment
		self.assertEqual(
			payment.discounts,
			(DiscountTerm(days=Decimal(14), percent=Decimal("2.00"), base_amount=Decimal("1100.00")),),
		)
		self.assertNotIn("SKONTO", payment.terms)
		self.assertIn("#SKONTO#TAGE=14#PROZENT=2.00#BASISBETRAG=1100.00#", payment.terms_text)


class CreditNoteAndDebitTest(TestCase):
	def test_a_cii_credit_note_names_the_invoice_it_corrects(self) -> None:
		data = read(samples.cii("G-2027-0003", "381", preceding="R-2026-0001"))
		self.assertEqual(data.type_code, "381")
		self.assertEqual(data.preceding, (Preceding("R-2026-0001", datetime.date(2026, 12, 15)),))

	def test_other_codes_of_the_document_type_are_kept_raw(self) -> None:
		for code in ("384", "389", "386", "999", ""):
			with self.subTest(code=code):
				self.assertEqual(read(samples.cii(type_code=code)).type_code, code)

	def test_the_mandate_the_creditor_and_the_debited_account_stay_apart_from_the_transfer(self) -> None:
		payment = read(samples.cii(debit=True)).payment
		self.assertEqual(payment.means_code, "59")
		self.assertEqual(payment.credit_transfers, ())
		self.assertEqual(
			payment.direct_debit, DirectDebit("MANDATE-77", "DE98ZZZ09999999999", samples.BUYER_IBAN)
		)

	def test_no_payee_when_the_document_names_none(self) -> None:
		self.assertIsNone(read(samples.cii()).payee)


class SmallerDocumentsTest(TestCase):
	def test_a_document_with_only_a_number_has_nothing_else(self) -> None:
		result = reading(numbered())
		data = result.document
		self.assertEqual(
			(data.number, data.lines, data.vat, data.payment.credit_transfers), ("X-1", (), (), ())
		)
		self.assertIsNone(data.totals.gross)
		self.assertEqual(result.findings, ())

	def test_a_document_with_only_a_gross_amount_is_still_an_invoice(self) -> None:
		trade = x(
			"rsm:SupplyChainTradeTransaction",
			x(
				"ram:ApplicableHeaderTradeSettlement",
				x("ram:SpecifiedTradeSettlementHeaderMonetarySummation", x("ram:GrandTotalAmount", "5")),
			),
		)
		result = reading(cii(trade))
		self.assertEqual((result.document.totals.gross, result.findings), (Decimal(5), ()))

	def test_a_document_without_a_number_or_an_amount_is_incomplete(self) -> None:
		result = reading(cii(x("rsm:ExchangedDocument")))
		self.assertEqual([finding.code for finding in result.findings], [FindingCode.INCOMPLETE])

	def test_a_date_in_another_format_is_left_out(self) -> None:
		for value, form in (("202701", "610"), ("2027-13-45", ""), ("2027-02-30", ""), ("20270230", "102")):
			with self.subTest(value=value):
				document = x(
					"rsm:ExchangedDocument",
					x("ram:ID", "X-1"),
					x(
						"ram:IssueDateTime",
						x("udt:DateTimeString", value, **({"format": form} if form else {})),
					),
				)
				self.assertIsNone(read(cii(document)).issue_date)

	def test_a_date_without_a_format_and_one_with_a_time(self) -> None:
		for value in ("2027-01-05", "2027-01-05T10:00:00", "20270105"):
			with self.subTest(value=value):
				document = x(
					"rsm:ExchangedDocument",
					x("ram:ID", "X-1"),
					x("ram:IssueDateTime", x("udt:DateTimeString", value)),
				)
				self.assertEqual(read(cii(document)).issue_date, datetime.date(2027, 1, 5))

	def test_a_missing_date_container_is_left_out(self) -> None:
		self.assertIsNone(
			read(cii(x("rsm:ExchangedDocument", x("ram:ID", "X-1"), x("ram:IssueDateTime")))).issue_date
		)

	def test_an_account_that_is_no_iban_is_kept_as_it_is(self) -> None:
		settlement = x(
			"ram:ApplicableHeaderTradeSettlement",
			x(
				"ram:SpecifiedTradeSettlementPaymentMeans",
				x("ram:TypeCode", "30"),
				x("ram:PayeePartyCreditorFinancialAccount", x("ram:ProprietaryID", "12345-67")),
			),
		)
		(account,) = read(numbered(x("rsm:SupplyChainTradeTransaction", settlement))).payment.credit_transfers
		self.assertEqual((account.account, account.iban), ("12345-67", ""))

	def test_a_party_in_cii_without_a_legal_organisation(self) -> None:
		agreement = x("ram:ApplicableHeaderTradeAgreement", x("ram:SellerTradeParty", x("ram:Name", "Plain")))
		data = read(numbered(x("rsm:SupplyChainTradeTransaction", agreement)))
		assert data.seller is not None
		self.assertEqual(
			(data.seller.name, data.seller.legal_registration, data.seller.identifiers), ("Plain", None, ())
		)
		self.assertIsNone(data.buyer)

	def test_a_global_identifier_of_a_party_names_its_scheme(self) -> None:
		agreement = x(
			"ram:ApplicableHeaderTradeAgreement",
			x(
				"ram:SellerTradeParty",
				x("ram:Name", "Plain"),
				x("ram:GlobalID", "4012345000009", schemeID="0088"),
				x("ram:GlobalID", " "),
			),
		)
		data = read(numbered(x("rsm:SupplyChainTradeTransaction", agreement)))
		assert data.seller is not None
		self.assertEqual(data.seller.identifiers, (Identifier("4012345000009", "0088"),))

	def test_a_charge_and_a_line_allowance(self) -> None:
		charge = x(
			"ram:SpecifiedTradeAllowanceCharge",
			x("ram:ChargeIndicator", x("udt:Indicator", "true")),
			x("ram:CalculationPercent", "5"),
			x("ram:BasisAmount", "200"),
			x("ram:ActualAmount", "10"),
		)
		line = x(
			"ram:IncludedSupplyChainTradeLineItem",
			x(
				"ram:SpecifiedLineTradeAgreement",
				x(
					"ram:NetPriceProductTradePrice",
					x("ram:ChargeAmount", "2"),
					x("ram:BasisQuantity", "100", unitCode="C62"),
				),
			),
			x(
				"ram:SpecifiedLineTradeSettlement",
				x(
					"ram:SpecifiedTradeAllowanceCharge",
					x("ram:ChargeIndicator", x("udt:Indicator", "false")),
					x("ram:ActualAmount", "1"),
				),
			),
		)
		data = read(
			numbered(
				x("rsm:SupplyChainTradeTransaction", line, x("ram:ApplicableHeaderTradeSettlement", charge))
			)
		)
		(adjustment,) = data.adjustments
		self.assertEqual(
			(adjustment.charge, adjustment.percent, adjustment.base_amount, adjustment.amount),
			(True, Decimal(5), Decimal(200), Decimal(10)),
		)
		(item,) = data.lines
		self.assertEqual(
			(item.price_base_quantity, item.adjustments[0].amount, item.adjustments[0].charge),
			(Decimal(100), Decimal(1), False),
		)

	def test_exemption_reasons_and_discount_terms_of_cii(self) -> None:
		tax = x(
			"ram:ApplicableTradeTax",
			x("ram:CalculatedAmount", "0"),
			x("ram:BasisAmount", "50"),
			x("ram:CategoryCode", "E"),
			x("ram:ExemptionReason", "Exempt under the invented act"),
			x("ram:ExemptionReasonCode", "VATEX-EU-X"),
		)
		terms = x(
			"ram:SpecifiedTradePaymentTerms",
			x("ram:Description", "#SKONTO#TAGE=14#PROZENT=2.00#"),
			x(
				"ram:ApplicableTradePaymentDiscountTerms",
				x("ram:BasisDateTime", x("udt:DateTimeString", "20270201", format="102")),
				x("ram:BasisPeriodMeasure", "10", unitCode="DAY"),
				x("ram:CalculationPercent", "3"),
				x("ram:ActualDiscountAmount", "1.50"),
			),
		)
		data = read(
			numbered(
				x("rsm:SupplyChainTradeTransaction", x("ram:ApplicableHeaderTradeSettlement", tax, terms))
			)
		)
		(row,) = data.vat
		self.assertEqual(
			(row.category, row.exemption_reason, row.exemption_code),
			("E", "Exempt under the invented act", "VATEX-EU-X"),
		)
		self.assertEqual(
			data.payment.discounts,
			(
				DiscountTerm(
					days=Decimal(10),
					percent=Decimal(3),
					amount=Decimal("1.50"),
					until=datetime.date(2027, 2, 1),
				),
			),
		)

	def test_attached_names(self) -> None:
		self.assertEqual(
			einvoice_parser.attached_names(samples.cii(attachment="Invoice 42.pdf")), ("Invoice 42.pdf",)
		)
		self.assertEqual(einvoice_parser.attached_names(samples.cii()), ())
		self.assertEqual(einvoice_parser.attached_names(samples.cii(attachment="   ")), ())


class EncodingTest(TestCase):
	def test_a_file_in_latin_1_and_one_with_a_byte_order_mark(self) -> None:
		body = x("rsm:ExchangedDocument", x("ram:ID", "Müller-1"))
		latin = samples.document(
			samples.CII_ROOT, body, declaration='<?xml version="1.0" encoding="ISO-8859-1"?>'
		)
		self.assertEqual(read(latin.decode("utf-8").encode("latin-1")).number, "Müller-1")
		self.assertEqual(read(b"\xef\xbb\xbf" + samples.document(samples.CII_ROOT, body)).number, "Müller-1")

	def test_a_file_in_utf_16(self) -> None:
		content = samples.document(
			samples.CII_ROOT, x("rsm:ExchangedDocument", x("ram:ID", "U-16")), declaration=""
		)
		self.assertEqual(read(content.decode().encode("utf-16")).number, "U-16")

	def test_blanks_before_the_root_are_allowed(self) -> None:
		self.assertEqual(read(b"\n  " + files.cii().split(b"?>", 1)[1]).number, "RE-2026-0042")

	def test_a_prefix_other_than_the_usual_reads_the_same(self) -> None:
		root = samples.CII_ROOT.replace("rsm:", "r:").replace("xmlns:rsm", "xmlns:r")
		content = (
			'<?xml version="1.0"?>'
			+ root
			+ str(x("r:ExchangedDocument", x("ram:ID", "P-1")))
			+ "</r:CrossIndustryInvoice>"
		)
		self.assertEqual(read(content.encode()).number, "P-1")
		self.assertEqual(read(files.cii(prefix="x")), read(files.cii()))

	def test_an_xml_comment_and_a_processing_instruction_are_ignored(self) -> None:
		content = cii("<!-- note -->", "<?target data?>", x("rsm:ExchangedDocument", x("ram:ID", "C-1")))
		self.assertEqual(read(content).number, "C-1")


class NumberTest(TestCase):
	def test_a_quantity_keeps_its_places(self) -> None:
		line = x(
			"ram:IncludedSupplyChainTradeLineItem",
			x(
				"ram:SpecifiedLineTradeAgreement",
				x("ram:NetPriceProductTradePrice", x("ram:ChargeAmount", "0.125")),
			),
			x("ram:SpecifiedLineTradeDelivery", x("ram:BilledQuantity", "2.500", unitCode="KGM")),
		)
		(item,) = read(numbered(x("rsm:SupplyChainTradeTransaction", line))).lines
		self.assertEqual((str(item.quantity), str(item.unit_price), item.unit), ("2.500", "0.125", "KGM"))

	def test_an_amount_that_is_none_is_a_finding(self) -> None:
		for value in ("12,50", "abc", "NaN", "Infinity"):
			with self.subTest(value=value):
				sums = x(
					"ram:SpecifiedTradeSettlementHeaderMonetarySummation", x("ram:GrandTotalAmount", value)
				)
				result = reading(
					numbered(
						x("rsm:SupplyChainTradeTransaction", x("ram:ApplicableHeaderTradeSettlement", sums))
					)
				)
				self.assertIsNone(result.document.totals.gross)
				self.assertEqual(
					[(finding.code, finding.where, finding.value) for finding in result.findings],
					[(FindingCode.UNREADABLE_AMOUNT, "totals.gross", value)],
				)

	def test_a_quantity_that_is_none_is_a_finding(self) -> None:
		line = x(
			"ram:IncludedSupplyChainTradeLineItem",
			x("ram:SpecifiedLineTradeDelivery", x("ram:BilledQuantity", "two")),
		)
		result = reading(numbered(x("rsm:SupplyChainTradeTransaction", line)))
		self.assertIsNone(result.document.lines[0].quantity)
		self.assertEqual([finding.where for finding in result.findings], ["lines[0].quantity"])

	def test_amounts_keep_their_sign(self) -> None:
		self.assertEqual(read(files.cii(due="-5.50")).totals.due, Decimal("-5.50"))

	def test_too_many_lines(self) -> None:
		line = str(
			x(
				"ram:IncludedSupplyChainTradeLineItem",
				x("ram:AssociatedDocumentLineDocument", x("ram:LineID", "1")),
			)
		)
		content = numbered(
			"<rsm:SupplyChainTradeTransaction>"
			+ line * (MAX_LINES + 1)
			+ "</rsm:SupplyChainTradeTransaction>"
		)
		result = reading(content)
		self.assertEqual(len(result.document.lines), MAX_LINES + 1)
		self.assertEqual([finding.code for finding in result.findings], [FindingCode.TOO_MANY_LINES])
		self.assertEqual(len(read(samples.cii(lines=2)).lines), 2)


class CompactInvoiceTest(TestCase):
	"""The compact invoice: the delivery party, line periods and order line references, every means code, the
	accounts as the document lists them, a VAT row of another tax, and the payment terms as written."""

	def setUp(self) -> None:
		self.data = read(files.cii())

	def test_the_document(self) -> None:
		data = self.data
		self.assertEqual(
			(data.number, data.issue_date, data.type_code),
			("RE-2026-0042", datetime.date(2026, 1, 15), "380"),
		)
		self.assertEqual(data.preceding, (Preceding("RE-2025-0007", datetime.date(2025, 12, 10)),))
		self.assertEqual(data.notes, ("Vielen Dank",))

	def test_the_seller_keeps_its_address_lines_apart(self) -> None:
		seller = self.data.seller
		assert seller is not None
		self.assertEqual(
			(seller.address.line_one, seller.address.line_two, seller.address.line_three),
			("Musterstrasse 1", "Hinterhaus", "3. Etage"),
		)
		self.assertEqual(
			(seller.vat_id, seller.tax_number, seller.legal_registration),
			("DE123456789", "30/123/45678", Identifier("HRB 12345")),
		)

	def test_the_buyer_the_payee_and_the_delivery(self) -> None:
		data = self.data
		assert data.buyer is not None and data.payee is not None and data.delivery is not None
		self.assertEqual(
			(data.buyer.identifiers, data.buyer.vat_id), ((Identifier("K-4711"),), "DE987654321")
		)
		self.assertEqual(
			(data.payee.name, data.payee.identifiers), ("Inkasso Beispiel GmbH", (Identifier("P-9"),))
		)
		self.assertEqual((data.delivery.name, data.delivery.address.city), ("Lager Nord", "Hamburg"))

	def test_the_payee_accounts_without_the_debited_account(self) -> None:
		payment = read(files.cii(means="59", debited=files.BUYER_IBAN)).payment
		self.assertEqual(
			payment.accounts,
			(
				Account(
					iban=files.SELLER_IBAN, bic="TESTDEFFXXX", holder="Beispiel Handel GmbH", bank="Testbank"
				),
				Account(account="0012345678"),
			),
		)
		self.assertEqual(payment.debited_account, files.BUYER_IBAN)
		self.assertEqual(payment.means_codes, ("59", "59", "59"))

	def test_an_account_with_a_bic_only_is_listed_but_is_no_credit_transfer(self) -> None:
		means = x(
			"ram:SpecifiedTradeSettlementPaymentMeans",
			x("ram:TypeCode", "58"),
			x("ram:PayeeSpecifiedCreditorFinancialInstitution", x("ram:BICID", "EXAMPLEXXX")),
		)
		payment = read(
			numbered(x("rsm:SupplyChainTradeTransaction", x("ram:ApplicableHeaderTradeSettlement", means)))
		).payment
		self.assertEqual((payment.accounts, payment.credit_transfers), ((Account(bic="EXAMPLEXXX"),), ()))

	def test_the_payment(self) -> None:
		payment = self.data.payment
		self.assertEqual(
			(payment.mandate, payment.creditor_id, payment.debited_account),
			("M-001", "DE98ZZZ09999999999", ""),
		)
		self.assertEqual(payment.direct_debit, DirectDebit(mandate="M-001", creditor_id="DE98ZZZ09999999999"))
		self.assertEqual((payment.reference, payment.due_date), ("RE-2026-0042", datetime.date(2026, 1, 29)))
		self.assertEqual(payment.terms_text, "Zahlbar in 14 Tagen #SKONTO#TAGE=8#PROZENT=2,00#")
		self.assertEqual(payment.discounts, (DiscountTerm(days=Decimal(8), percent=Decimal("2.00")),))

	def test_the_vat_rows_are_those_of_the_vat_only(self) -> None:
		self.assertEqual([(row.category, str(row.rate)) for row in self.data.vat], [("S", "19.00")])
		rows = read(
			files.cii(
				extra_tax="<ram:ApplicableTradeTax><ram:CalculatedAmount>0</ram:CalculatedAmount>"
				"<ram:BasisAmount>10</ram:BasisAmount><ram:CategoryCode>AE</ram:CategoryCode>"
				"<ram:ExemptionReason>Reverse charge</ram:ExemptionReason></ram:ApplicableTradeTax>"
			)
		).vat
		self.assertEqual([row.category for row in rows], ["S", "AE"])

	def test_the_lines(self) -> None:
		first, second = self.data.lines
		self.assertEqual(
			(first.period_start, first.period_end), (datetime.date(2026, 1, 1), datetime.date(2026, 1, 31))
		)
		self.assertEqual(first.order_line_reference, "10")
		self.assertEqual(
			[(item.charge, str(item.amount)) for item in first.adjustments],
			[(False, "5.00"), (False, "1.00"), (True, "6.00")],
		)
		self.assertEqual(
			(second.item, second.quantity, second.unit, second.adjustments), ("Anfahrt", None, "", ())
		)

	def test_the_forms_of_a_date(self) -> None:
		for value, expected in (
			("20260115", datetime.date(2026, 1, 15)),
			("2026-01-15Z", datetime.date(2026, 1, 15)),
			("2026-01-15T10:00:00", datetime.date(2026, 1, 15)),
			(" 20260115 ", datetime.date(2026, 1, 15)),
			("2026-02-30", None),
			("15.01.2026", None),
			("", None),
		):
			with self.subTest(value=value):
				self.assertEqual(read(files.cii().replace(b"20260115", value.encode())).issue_date, expected)

	def test_a_contact_with_a_department(self) -> None:
		agreement = x(
			"ram:ApplicableHeaderTradeAgreement",
			x(
				"ram:SellerTradeParty",
				x("ram:Name", "S"),
				x(
					"ram:DefinedTradeContact",
					x("ram:PersonName", "Erika"),
					x("ram:DepartmentName", "Billing"),
				),
			),
		)
		seller = read(numbered(x("rsm:SupplyChainTradeTransaction", agreement))).seller
		assert seller is not None
		self.assertEqual((seller.contact.person, seller.contact.department), ("Erika", "Billing"))

	def test_a_tax_scheme_in_small_letters(self) -> None:
		agreement = x(
			"ram:ApplicableHeaderTradeAgreement",
			x(
				"ram:SellerTradeParty",
				x("ram:Name", "S"),
				x("ram:SpecifiedTaxRegistration", x("ram:ID", "DE123456789", schemeID="va")),
			),
		)
		seller = read(numbered(x("rsm:SupplyChainTradeTransaction", agreement))).seller
		assert seller is not None
		self.assertEqual(seller.vat_id, "DE123456789")

	def test_a_payee_without_a_name_or_an_identifier_is_none(self) -> None:
		settlement = x(
			"ram:ApplicableHeaderTradeSettlement",
			x("ram:PayeeTradeParty", x("ram:PostalTradeAddress", x("ram:CityName", "Ort"))),
		)
		self.assertIsNone(read(numbered(x("rsm:SupplyChainTradeTransaction", settlement))).payee)


class ForeignCurrencyTest(TestCase):
	"""An invoice in another currency than the accounting currency gives two VAT totals in no prescribed order:
	the one in the currency of the document is the VAT total, the other the VAT total in the accounting currency."""

	def document(self, *totals: tuple[str, str]) -> Document:
		sums = x(
			"ram:SpecifiedTradeSettlementHeaderMonetarySummation",
			*(x("ram:TaxTotalAmount", amount, currencyID=currency) for amount, currency in totals),
			x("ram:GrandTotalAmount", "119.00"),
		)
		settlement = x(
			"ram:ApplicableHeaderTradeSettlement",
			x("ram:TaxCurrencyCode", "EUR"),
			x("ram:InvoiceCurrencyCode", "USD"),
			sums,
		)
		return read(numbered(x("rsm:SupplyChainTradeTransaction", settlement)))

	def test_the_vat_total_in_the_currency_of_the_document_in_either_order(self) -> None:
		for totals in ((("19.00", "USD"), ("17.10", "EUR")), (("17.10", "EUR"), ("19.00", "USD"))):
			with self.subTest(first=totals[0][1]):
				data = self.document(*totals).totals
				self.assertEqual(
					(data.vat, data.vat_accounting, data.vat_accounting_currency),
					(Decimal("19.00"), Decimal("17.10"), "EUR"),
				)

	def test_one_vat_total_without_a_currency_is_the_vat_total(self) -> None:
		data = self.document(("19.00", "")).totals
		self.assertEqual(
			(data.vat, data.vat_accounting, data.vat_accounting_currency), (Decimal("19.00"), None, "")
		)

	def test_no_vat_total(self) -> None:
		self.assertEqual((self.document().totals.vat, self.document().totals.vat_accounting), (None, None))


class SilentDropTest(TestCase):
	"""A value the reader leaves out is a finding, so that nothing is dropped silently."""

	def test_a_date_that_is_none_is_a_finding(self) -> None:
		document = x(
			"rsm:ExchangedDocument",
			x("ram:ID", "X-1"),
			x("ram:IssueDateTime", x("udt:DateTimeString", "20270230", format="102")),
		)
		result = reading(cii(document))
		self.assertIsNone(result.document.issue_date)
		self.assertEqual(
			[(finding.code, finding.where, finding.value) for finding in result.findings],
			[(FindingCode.UNREADABLE_DATE, "issue_date", "20270230")],
		)

	def test_a_country_that_is_no_code_is_a_finding(self) -> None:
		agreement = x(
			"ram:ApplicableHeaderTradeAgreement",
			x(
				"ram:BuyerTradeParty",
				x("ram:Name", "B"),
				x("ram:PostalTradeAddress", x("ram:CountryID", "Germany")),
			),
		)
		result = reading(numbered(x("rsm:SupplyChainTradeTransaction", agreement)))
		buyer = result.document.buyer
		assert buyer is not None
		self.assertEqual((buyer.address.country, buyer.address.country_text), ("", "Germany"))
		self.assertEqual(
			[(finding.code, finding.where) for finding in result.findings],
			[(FindingCode.INVALID_COUNTRY, "buyer.address.country")],
		)


class WideDocumentTest(TestCase):
	def test_ten_mebibytes_of_a_cross_industry_invoice_take_bounded_time_and_memory(self) -> None:
		for unit in ("<a/>", "<ram:IncludedSupplyChainTradeLineItem/>"):
			with self.subTest(unit=unit):
				seconds, mebibytes, answer = measured(
					"import einvoice_parser\n"
					"from einvoice_parser import MAX_BYTES\n"
					"from tests.samples.documents import CII_ROOT\n"
					f"unit = {unit!r}\n"
					"head = CII_ROOT + '<rsm:ExchangedDocument><ram:ID>X</ram:ID></rsm:ExchangedDocument>'\n"
					"head += '<rsm:SupplyChainTradeTransaction>'\n"
					"tail = '</rsm:SupplyChainTradeTransaction></rsm:CrossIndustryInvoice>'\n"
					"count = (MAX_BYTES - len(head) - len(tail)) // len(unit)\n"
					"result = einvoice_parser.read((head + unit * count + tail).encode())\n"
					"print(getattr(result, 'reason', 'read'))\n"
				)
				self.assertIn(answer, ("read", "too_large"))
				self.assertLess(seconds, 20)
				self.assertLess(mebibytes, 500)
