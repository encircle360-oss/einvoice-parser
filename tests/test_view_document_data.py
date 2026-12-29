"""The view `document_data` against the tests Bankbote proves its e-invoice reader with: the business terms in
both syntaxes, an invoice, a credit note and a direct debit, XML embedded in a PDF, and every input that is no
e-invoice or is dangerous. The tests are Bankbote's, with their imports pointed at the library and typed; the one
that mocked a private helper of the reader checks the limit with real PDFs instead, and a PDF of several XML files
none of which reads answers the reason of the first one."""

from collections.abc import Iterator
from typing import Any
from unittest import TestCase, mock

from einvoice_parser import MAX_LINES, pdf
from einvoice_parser.views.document_data import UNIT_WORDS
from tests.apps import bankbote_einvoice as einvoice
from tests.samples import documents as samples
from tests.samples.documents import x


def read(content: bytes) -> dict[str, Any]:
	result = einvoice.read(content)
	assert result.data is not None, result.reason
	assert result.reason == ""
	return result.data


class InvoiceTest(TestCase):
	"""The same invoice in both syntaxes says the same, apart from the details only one syntax carries."""

	def setUp(self) -> None:
		self.documents = {"cii": read(samples.cii()), "ubl": read(samples.ubl())}

	def each(self) -> Iterator[dict[str, Any]]:
		for syntax, data in self.documents.items():
			with self.subTest(syntax=syntax):
				yield data

	def test_the_head(self) -> None:
		for data in self.each():
			self.assertEqual(
				(data["source"], data["type_code"], data["type"], data["number"]),
				("e_invoice", "380", "Invoice", "R-2027-0042"),
			)
			self.assertEqual((data["issue_date"], data["currency"]), ("2027-01-15", "EUR"))
			self.assertEqual(
				(data["buyer_reference"], data["order_reference"], data["sales_order_reference"]),
				("04011000-12345-34", "PO-2027-11", "SO-9"),
			)
			self.assertEqual(
				(data["contract_reference"], data["project_reference"]), ("CONTRACT-3", "PROJECT-8")
			)
			self.assertEqual(
				(data["delivery_date"], data["period_start"], data["period_end"]),
				("2027-01-10", "2027-01-01", "2027-01-31"),
			)
			self.assertEqual(data["notes"], ["Thank you for your order."])

	def test_the_syntax_and_the_container(self) -> None:
		self.assertEqual(
			[(data["syntax"], data["container"]) for data in self.documents.values()],
			[("cii", "xml"), ("ubl", "xml")],
		)

	def test_the_seller_with_its_identifiers(self) -> None:
		for data in self.each():
			seller = data["seller"]
			self.assertEqual(
				(seller["name"], seller["trade_name"]), ("Muster Software GmbH", "Muster Software")
			)
			self.assertEqual((seller["vat_id"], seller["tax_number"]), ("DE123456789", "27/123/45678"))
			self.assertEqual(seller["legal_id"], "0002: HRB 12345")
			self.assertEqual(seller["identifiers"], ["SELLER-17"])
			self.assertEqual(seller["address"], ["Beispielweg 1", "10115 Berlin"])
			self.assertEqual((seller["country"], seller["country_name"]), ("DE", ""))
			self.assertEqual(
				(seller["contact_name"], seller["phone"], seller["email"]),
				("Erika Beispiel", "+49 30 5550100", "erika@example.com"),
			)

	def test_the_buyer(self) -> None:
		for data in self.each():
			buyer = data["buyer"]
			self.assertEqual(
				(buyer["name"], buyer["trade_name"], buyer["vat_id"]), ("Beispiel Handel AG", "", "")
			)
			self.assertEqual(buyer["address"], ["Probestrasse 2", "20095 Hamburg"])
			self.assertEqual(buyer["country"], "DE")

	def test_the_lines_with_the_words_of_their_units(self) -> None:
		for data in self.each():
			first, second = data["lines"]
			self.assertEqual(
				(first["position"], first["item"], first["quantity"], first["unit"], first["unit_word"]),
				("1", "Consulting", "10", "HUR", "hour"),
			)
			self.assertEqual((first["unit_price"], first["line_net"]), ("100.00", "1000.00"))
			self.assertEqual((first["vat_category"], first["vat_rate"]), ("S", "19.00"))
			self.assertEqual((second["unit"], second["unit_word"], second["vat_rate"]), ("H87", "piece", "7"))
			self.assertEqual(first["seller_item_id"], "ART-1")
			self.assertEqual(first["description"], "Description of Consulting")

	def test_a_document_allowance(self) -> None:
		for data in self.each():
			(allowance,) = data["adjustments"]
			self.assertEqual(
				(allowance["charge"], allowance["amount"], allowance["reason"], allowance["reason_code"]),
				(False, "100.00", "Volume discount", "95"),
			)
			self.assertEqual((allowance["vat_category"], allowance["vat_rate"]), ("S", "19"))

	def test_the_vat_breakdown_has_a_row_per_rate(self) -> None:
		for data in self.each():
			self.assertEqual(
				[
					(row["category"], row["rate"], row["taxable_amount"], row["tax_amount"])
					for row in data["vat"]
				],
				[("S", "19.00", "900.00", "171.00"), ("S", "7", "100.00", "7.00")],
			)
			self.assertEqual(data["vat"][0]["category_word"], "Standard rate")
			self.assertEqual(
				(data["lines"][0]["vat_category_word"], data["adjustments"][0]["vat_category_word"]),
				("Standard rate", "Standard rate"),
			)

	def test_the_totals(self) -> None:
		for data in self.each():
			self.assertEqual(
				data["totals"],
				{
					"lines_net": "1100.00",
					"allowances": "100.00",
					"charges": "",
					"net": "1000.00",
					"vat": "178.00",
					"gross": "1178.00",
					"prepaid": "78.00",
					"rounding": "",
					"due": "1100.00",
					"line_allowances": "",
					"line_charges": "",
				},
			)

	def test_the_payment_by_credit_transfer(self) -> None:
		for data in self.each():
			payment = data["payment"]
			self.assertEqual((payment["means_code"], payment["means"]), ("58", "SEPA credit transfer"))
			self.assertEqual(
				(payment["reference"], payment["due_date"]), ("R-2027-0042 Muster", "2027-02-14")
			)
			self.assertEqual(payment["terms"], "Payable within 30 days.")
			(account,) = payment["credit_transfers"]
			self.assertEqual(account["iban"], "DE33 1234 5678 0000 0000 04")
			self.assertEqual((account["bic"], account["holder"]), ("EXAMPLEXXX", "Muster Software GmbH"))
			self.assertIsNone(payment["direct_debit"])

	def test_the_early_payment_discount_of_the_structured_terms(self) -> None:
		for data in self.each():
			(term,) = data["payment"]["discounts"]
			self.assertEqual((term["days"], term["percent"], term["base_amount"]), ("14", "2.00", "1100.00"))
			self.assertNotIn("SKONTO", data["payment"]["terms"])


class CreditNoteTest(TestCase):
	def test_a_cii_credit_note_names_the_invoice_it_corrects(self) -> None:
		data = read(samples.cii("G-2027-0003", "381", preceding="R-2026-0001"))
		self.assertEqual((data["type_code"], data["type"]), ("381", "Credit note"))
		self.assertEqual(data["preceding"], [{"number": "R-2026-0001", "date": "2026-12-15"}])

	def test_a_ubl_credit_note_reads_its_own_root_and_lines(self) -> None:
		data = read(samples.ubl("G-2027-0003", credit_note=True, preceding="R-2026-0001"))
		self.assertEqual(
			(data["syntax"], data["type"], data["number"]), ("ubl", "Credit note", "G-2027-0003")
		)
		self.assertEqual(data["preceding"], [{"number": "R-2026-0001", "date": "2026-12-15"}])
		self.assertEqual([line["quantity"] for line in data["lines"]], ["10", "5"])
		self.assertEqual(data["payment"]["due_date"], "")

	def test_other_codes_of_the_document_type(self) -> None:
		for code, word in (
			("384", "Corrected invoice"),
			("389", "Self-billed invoice"),
			("386", "Prepayment invoice"),
		):
			with self.subTest(code=code):
				self.assertEqual(read(samples.cii(type_code=code))["type"], word)
		unknown = read(samples.cii(type_code="999"))
		self.assertEqual((unknown["type_code"], unknown["type"]), ("999", ""))


class DirectDebitTest(TestCase):
	def test_the_mandate_the_creditor_and_the_debited_account_stay_apart_from_the_transfer(self) -> None:
		for syntax, content in (("cii", samples.cii(debit=True)), ("ubl", samples.ubl(debit=True))):
			with self.subTest(syntax=syntax):
				payment = read(content)["payment"]
				self.assertEqual((payment["means_code"], payment["means"]), ("59", "SEPA direct debit"))
				self.assertEqual(payment["credit_transfers"], [])
				self.assertEqual(
					payment["direct_debit"],
					{
						"mandate": "MANDATE-77",
						"creditor_id": "DE98ZZZ09999999999",
						"debited_account": "DE60 1234 5678 0000 0000 03",
					},
				)

	def test_the_creditor_identifier_alone_is_no_direct_debit_when_the_invoice_is_paid_by_transfer(
		self,
	) -> None:
		self.assertIsNone(read(samples.ubl())["payment"]["direct_debit"])
		self.assertIsNone(read(samples.cii())["payment"]["direct_debit"])


class PayeeTest(TestCase):
	def test_a_payee_that_is_not_the_seller(self) -> None:
		payee = read(samples.ubl())["payee"]
		self.assertEqual((payee["name"], payee["identifiers"]), ("Payment Service Example Ltd", ["PAYEE-1"]))

	def test_no_payee_when_the_document_names_none(self) -> None:
		self.assertIsNone(read(samples.cii())["payee"])


class SmallerDocumentsTest(TestCase):
	def cii(self, *content: object) -> bytes:
		return samples.document(samples.CII_ROOT, *content)

	def test_a_document_with_only_a_number_has_nothing_else(self) -> None:
		data = read(self.cii(x("rsm:ExchangedDocument", x("ram:ID", "X-1"))))
		self.assertEqual(
			(data["number"], data["lines"], data["vat"], data["payment"]["credit_transfers"]),
			("X-1", [], [], []),
		)
		self.assertEqual(data["totals"]["gross"], "")

	def test_a_document_with_only_a_gross_amount_is_still_an_invoice(self) -> None:
		trade = x(
			"rsm:SupplyChainTradeTransaction",
			x(
				"ram:ApplicableHeaderTradeSettlement",
				x("ram:SpecifiedTradeSettlementHeaderMonetarySummation", x("ram:GrandTotalAmount", "5")),
			),
		)
		self.assertEqual(read(self.cii(trade))["totals"]["gross"], "5.00")

	def test_a_document_without_a_number_or_an_amount_is_incomplete(self) -> None:
		self.assertEqual(einvoice.read(self.cii(x("rsm:ExchangedDocument"))), (None, einvoice.INCOMPLETE))

	def test_a_date_in_another_format_is_left_out(self) -> None:
		for text, form in (("202701", "610"), ("2027-13-45", ""), ("2027-02-30", ""), ("20270230", "102")):
			with self.subTest(text=text):
				document = x(
					"rsm:ExchangedDocument",
					x("ram:ID", "X-1"),
					x(
						"ram:IssueDateTime",
						x("udt:DateTimeString", text, **({"format": form} if form else {})),
					),
				)
				self.assertEqual(read(self.cii(document))["issue_date"], "")

	def test_a_date_without_a_format_and_one_with_a_zone(self) -> None:
		document = x(
			"rsm:ExchangedDocument",
			x("ram:ID", "X-1"),
			x("ram:IssueDateTime", x("udt:DateTimeString", "2027-01-05")),
		)
		self.assertEqual(read(self.cii(document))["issue_date"], "2027-01-05")
		ubl = samples.document(
			samples.UBL_INVOICE_ROOT, x("cbc:ID", "U-1"), x("cbc:IssueDate", "2027-01-05+01:00")
		)
		self.assertEqual(read(ubl)["issue_date"], "2027-01-05")

	def test_a_missing_date_container_is_left_out(self) -> None:
		self.assertEqual(
			read(self.cii(x("rsm:ExchangedDocument", x("ram:ID", "X-1"), x("ram:IssueDateTime"))))[
				"issue_date"
			],
			"",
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
		data = read(
			self.cii(
				x("rsm:ExchangedDocument", x("ram:ID", "X-1")),
				x("rsm:SupplyChainTradeTransaction", settlement),
			)
		)
		self.assertEqual(data["payment"]["credit_transfers"][0]["account"], "12345-67")
		self.assertEqual(data["payment"]["credit_transfers"][0]["iban"], "")
		ubl = samples.document(
			samples.UBL_INVOICE_ROOT,
			x("cbc:ID", "U-1"),
			x(
				"cac:PaymentMeans",
				x("cbc:PaymentMeansCode", "30"),
				x("cac:PayeeFinancialAccount", x("cbc:ID", "12345-67")),
			),
		)
		account = read(ubl)["payment"]["credit_transfers"][0]
		self.assertEqual((account["account"], account["iban"]), ("12345-67", ""))

	def test_a_party_with_a_trade_name_only_is_named_by_it(self) -> None:
		ubl = samples.document(
			samples.UBL_INVOICE_ROOT,
			x("cbc:ID", "U-1"),
			x("cac:AccountingSupplierParty", x("cac:Party", x("cac:PartyName", x("cbc:Name", "Trade Only")))),
			x("cac:AccountingCustomerParty", x("cac:Party")),
		)
		data = read(ubl)
		self.assertEqual((data["seller"]["name"], data["seller"]["trade_name"]), ("Trade Only", ""))
		self.assertEqual(data["buyer"]["name"], "")

	def test_a_party_in_cii_without_a_legal_organisation(self) -> None:
		agreement = x("ram:ApplicableHeaderTradeAgreement", x("ram:SellerTradeParty", x("ram:Name", "Plain")))
		data = read(
			self.cii(
				x("rsm:ExchangedDocument", x("ram:ID", "X-1")),
				x("rsm:SupplyChainTradeTransaction", agreement),
			)
		)
		self.assertEqual(
			(data["seller"]["name"], data["seller"]["legal_id"], data["seller"]["identifiers"]),
			("Plain", "", []),
		)
		self.assertIsNone(data["buyer"])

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
		data = read(
			self.cii(
				x("rsm:ExchangedDocument", x("ram:ID", "X-1")),
				x("rsm:SupplyChainTradeTransaction", agreement),
			)
		)
		self.assertEqual(data["seller"]["identifiers"], ["0088: 4012345000009"])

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
			self.cii(
				x("rsm:ExchangedDocument", x("ram:ID", "X-1")),
				x("rsm:SupplyChainTradeTransaction", line, x("ram:ApplicableHeaderTradeSettlement", charge)),
			)
		)
		(adjustment,) = data["adjustments"]
		self.assertEqual(
			(adjustment["charge"], adjustment["percent"], adjustment["base_amount"], adjustment["amount"]),
			(True, "5", "200.00", "10.00"),
		)
		(line,) = data["lines"]
		self.assertEqual((line["price_base_quantity"], line["adjustments"][0]["amount"]), ("100", "1.00"))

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
			x(
				"ram:ApplicableTradePaymentDiscountTerms",
				x("ram:BasisDateTime", x("udt:DateTimeString", "20270201", format="102")),
				x("ram:BasisPeriodMeasure", "10", unitCode="DAY"),
				x("ram:CalculationPercent", "3"),
				x("ram:ActualDiscountAmount", "1.50"),
			),
		)
		settlement = x("ram:ApplicableHeaderTradeSettlement", tax, terms)
		data = read(
			self.cii(
				x("rsm:ExchangedDocument", x("ram:ID", "X-1")),
				x("rsm:SupplyChainTradeTransaction", settlement),
			)
		)
		self.assertEqual(
			(
				data["vat"][0]["exemption_reason"],
				data["vat"][0]["exemption_code"],
				data["vat"][0]["category_word"],
			),
			("Exempt under the invented act", "VATEX-EU-X", "Exempt from tax"),
		)
		self.assertEqual(
			data["payment"]["discounts"],
			[{"days": "10", "percent": "3", "base_amount": "", "amount": "1.50", "until": "2027-02-01"}],
		)

	def test_terms_with_a_line_that_does_not_read_keep_it(self) -> None:
		text = "Pay soon.\n#SKONTO#TAGE=x#PROZENT=2#\n#SKONTO#TAGE=7#PROZENT=1.5#"
		ubl = samples.document(
			samples.UBL_INVOICE_ROOT, x("cbc:ID", "U-1"), x("cac:PaymentTerms", x("cbc:Note", text))
		)
		payment = read(ubl)["payment"]
		self.assertEqual(payment["terms"], "Pay soon.\n#SKONTO#TAGE=x#PROZENT=2#")
		self.assertEqual([term["days"] for term in payment["discounts"]], ["7"])

	def test_a_due_date_of_the_payment_means_of_a_ubl_credit_note(self) -> None:
		note = samples.document(
			samples.UBL_CREDIT_NOTE_ROOT,
			x("cbc:ID", "G-1"),
			x("cac:PaymentMeans", x("cbc:PaymentMeansCode", "30"), x("cbc:PaymentDueDate", "2027-03-01")),
		)
		self.assertEqual(read(note)["payment"]["due_date"], "2027-03-01")

	def test_a_second_tax_total_in_another_currency_is_not_the_vat(self) -> None:
		ubl = samples.document(
			samples.UBL_INVOICE_ROOT,
			x("cbc:ID", "U-1"),
			x("cac:TaxTotal", x("cbc:TaxAmount", "19.00", currencyID="EUR")),
			x("cac:TaxTotal", x("cbc:TaxAmount", "21.00", currencyID="USD")),
		)
		self.assertEqual(read(ubl)["totals"]["vat"], "19.00")

	def test_a_ubl_party_with_an_address_line_and_two_tax_schemes(self) -> None:
		ubl = samples.document(
			samples.UBL_INVOICE_ROOT,
			x("cbc:ID", "U-1"),
			x(
				"cac:AccountingCustomerParty",
				x(
					"cac:Party",
					x("cac:PartyName", x("cbc:Name", "Buyer Trade")),
					x(
						"cac:PostalAddress",
						x("cac:AddressLine", x("cbc:Line", "Care of Example")),
						x("cbc:AdditionalStreetName", "Floor 2"),
					),
					x("cac:PartyTaxScheme", x("cbc:CompanyID", ""), x("cac:TaxScheme", x("cbc:ID", "FC"))),
					x(
						"cac:PartyTaxScheme",
						x("cbc:CompanyID", "12/345"),
						x("cac:TaxScheme", x("cbc:ID", "FC")),
					),
					x(
						"cac:PartyLegalEntity",
						x("cbc:RegistrationName", "Buyer Registered"),
						x("cbc:CompanyID", "X-9"),
					),
				),
			),
		)
		buyer = read(ubl)["buyer"]
		self.assertEqual(
			(buyer["name"], buyer["trade_name"], buyer["tax_number"]),
			("Buyer Registered", "Buyer Trade", "12/345"),
		)
		self.assertEqual(buyer["address"], ["Floor 2", "Care of Example"])
		self.assertEqual(buyer["legal_id"], "X-9")


class EncodingTest(TestCase):
	def test_a_file_in_latin_1_and_one_with_a_byte_order_mark(self) -> None:
		body = x("rsm:ExchangedDocument", x("ram:ID", "Müller-1"))
		latin = samples.document(
			samples.CII_ROOT, body, declaration='<?xml version="1.0" encoding="ISO-8859-1"?>'
		)
		self.assertEqual(read(latin.decode("utf-8").encode("latin-1"))["number"], "Müller-1")
		marked = b"\xef\xbb\xbf" + samples.document(samples.CII_ROOT, body)
		self.assertEqual(read(marked)["number"], "Müller-1")

	def test_a_prefix_other_than_the_usual_reads_the_same(self) -> None:
		root = samples.CII_ROOT.replace("rsm:", "r:").replace("xmlns:rsm", "xmlns:r")
		content = (
			'<?xml version="1.0"?>'
			+ root
			+ str(x("r:ExchangedDocument", x("ram:ID", "P-1")))
			+ "</r:CrossIndustryInvoice>"
		)
		self.assertEqual(read(content.encode())["number"], "P-1")

	def test_an_xml_comment_and_a_processing_instruction_are_ignored(self) -> None:
		content = samples.document(
			samples.CII_ROOT,
			"<!-- note -->",
			"<?target data?>",
			x("rsm:ExchangedDocument", x("ram:ID", "C-1")),
		)
		self.assertEqual(read(content)["number"], "C-1")


class QuantityAndAmountTest(TestCase):
	def test_a_quantity_keeps_its_places_and_an_amount_has_two_at_least(self) -> None:
		line = x(
			"ram:IncludedSupplyChainTradeLineItem",
			x(
				"ram:SpecifiedLineTradeAgreement",
				x("ram:NetPriceProductTradePrice", x("ram:ChargeAmount", "0.125")),
			),
			x("ram:SpecifiedLineTradeDelivery", x("ram:BilledQuantity", "2.500", unitCode="KGM")),
		)
		data = read(
			samples.document(
				samples.CII_ROOT,
				x("rsm:ExchangedDocument", x("ram:ID", "X-1")),
				x("rsm:SupplyChainTradeTransaction", line),
			)
		)
		(item,) = data["lines"]
		self.assertEqual(
			(item["quantity"], item["unit_price"], item["unit_word"]), ("2.500", "0.125", "kilogram")
		)

	def test_every_unit_code_of_the_list_has_a_word(self) -> None:
		for code, word in UNIT_WORDS.items():
			with self.subTest(code=code):
				line = x(
					"ram:IncludedSupplyChainTradeLineItem",
					x("ram:SpecifiedLineTradeDelivery", x("ram:BilledQuantity", "1", unitCode=code)),
				)
				data = read(
					samples.document(
						samples.CII_ROOT,
						x("rsm:ExchangedDocument", x("ram:ID", "X-1")),
						x("rsm:SupplyChainTradeTransaction", line),
					)
				)
				self.assertEqual(data["lines"][0]["unit_word"], word)

	def test_an_amount_that_is_none_makes_the_document_unreadable(self) -> None:
		for text in ("12,50", "abc", "NaN", "Infinity"):
			with self.subTest(text=text):
				sums = x(
					"ram:SpecifiedTradeSettlementHeaderMonetarySummation", x("ram:GrandTotalAmount", text)
				)
				content = samples.document(
					samples.CII_ROOT,
					x("rsm:ExchangedDocument", x("ram:ID", "X-1")),
					x("rsm:SupplyChainTradeTransaction", x("ram:ApplicableHeaderTradeSettlement", sums)),
				)
				self.assertEqual(einvoice.read(content), (None, einvoice.UNREADABLE_AMOUNT))

	def test_a_quantity_that_is_none_makes_the_document_unreadable(self) -> None:
		line = x(
			"ram:IncludedSupplyChainTradeLineItem",
			x("ram:SpecifiedLineTradeDelivery", x("ram:BilledQuantity", "two")),
		)
		content = samples.document(
			samples.CII_ROOT,
			x("rsm:ExchangedDocument", x("ram:ID", "X-1")),
			x("rsm:SupplyChainTradeTransaction", line),
		)
		self.assertEqual(einvoice.read(content), (None, einvoice.UNREADABLE_AMOUNT))


class PdfTest(TestCase):
	def test_the_xml_embedded_under_each_name_the_hybrid_formats_use(self) -> None:
		for name in (
			"factur-x.xml",
			"zugferd-invoice.xml",
			"ZUGFeRD-invoice.xml",
			"xrechnung.xml",
			"invoice.XML",
		):
			with self.subTest(name=name):
				data = read(samples.pdf((name, samples.cii())))
				self.assertEqual(
					(data["syntax"], data["container"], data["number"]), ("cii", "pdf", "R-2027-0042")
				)

	def test_ubl_inside_a_pdf(self) -> None:
		data = read(samples.pdf(("ubl-invoice.xml", samples.ubl())))
		self.assertEqual((data["syntax"], data["container"]), ("ubl", "pdf"))

	def test_the_known_name_is_tried_before_any_other_embedded_xml(self) -> None:
		pdf = samples.pdf(("a-other.xml", samples.cii("OTHER-1")), ("factur-x.xml", samples.cii("HYBRID-1")))
		self.assertEqual(read(pdf)["number"], "HYBRID-1")

	def test_an_embedded_xml_that_is_no_invoice_is_skipped(self) -> None:
		pdf = samples.pdf(
			("a.xml", b"<other/>"),
			("b.xml", b"not xml"),
			("c.txt", b"text"),
			("d.xml", samples.cii("LATER-1")),
		)
		self.assertEqual(read(pdf)["number"], "LATER-1")

	def test_a_pdf_whose_only_xml_is_no_invoice_says_so(self) -> None:
		self.assertEqual(einvoice.read(samples.pdf(("a.xml", b"<other/>"))), (None, einvoice.NOT_AN_EINVOICE))
		self.assertEqual(einvoice.read(samples.pdf(("a.xml", b"not xml"))), (None, einvoice.NOT_XML))

	def test_a_pdf_without_embedded_xml(self) -> None:
		self.assertEqual(einvoice.read(samples.pdf()), (None, einvoice.NO_EMBEDDED_XML))
		self.assertEqual(einvoice.read(samples.pdf(("note.txt", b"text"))), (None, einvoice.NO_EMBEDDED_XML))

	def test_an_encrypted_pdf(self) -> None:
		self.assertEqual(
			einvoice.read(samples.pdf(("factur-x.xml", samples.cii()), password="secret")),
			(None, einvoice.ENCRYPTED_PDF),
		)

	def test_a_damaged_pdf(self) -> None:
		self.assertEqual(einvoice.read(b"%PDF-1.7\nnot a pdf at all"), (None, einvoice.UNREADABLE_PDF))
		self.assertEqual(
			einvoice.read(samples.pdf(("factur-x.xml", samples.cii()))[:400]), (None, einvoice.UNREADABLE_PDF)
		)

	def test_an_embedded_xml_beyond_the_limit_is_not_parsed(self) -> None:
		"""What a PDF inflates to counts, not what it weighs: the embedded file is checked on its own."""
		after = samples.cii("AFTER-1")
		oversized = b" " * (len(after) + 1)
		with mock.patch.object(pdf, "MAX_BYTES", len(after)):
			self.assertEqual(
				read(samples.pdf(("factur-x.xml", oversized), ("z.xml", after)))["number"], "AFTER-1"
			)
			self.assertEqual(
				einvoice.read(samples.pdf(("factur-x.xml", oversized))), (None, einvoice.TOO_LARGE)
			)

	def test_only_the_first_embedded_files_are_looked_at(self) -> None:
		files = [(f"f{index:02d}.xml", b"<other/>") for index in range(einvoice.MAX_EMBEDDED)]
		files.append(("z-invoice.xml", samples.cii()))
		self.assertEqual(einvoice.read(samples.pdf(*files))[1], einvoice.NOT_AN_EINVOICE)


class AttachedNamesTest(TestCase):
	"""The file names of the documents an e-invoice says it is sent with (BG-24, BT-125-2): the evidence that
	pairs a separate PDF with its XML whatever name the site stores the PDF under."""

	def test_the_file_name_of_the_attached_document_of_cii_and_ubl(self) -> None:
		self.assertEqual(
			einvoice.attached_names(samples.cii(attachment="Invoice 42.pdf")), ("Invoice 42.pdf",)
		)
		self.assertEqual(einvoice.attached_names(samples.ubl(attachment="invoice.pdf")), ("invoice.pdf",))

	def test_an_e_invoice_that_names_no_document_names_none(self) -> None:
		self.assertEqual(einvoice.attached_names(samples.cii()), ())
		self.assertEqual(einvoice.attached_names(samples.cii(attachment="   ")), ())

	def test_what_is_no_e_invoice_names_none_and_never_raises(self) -> None:
		for content in (b"not xml", b"<root/>", b"<!DOCTYPE d><d/>", b" " * (einvoice.MAX_BYTES + 1), None):
			with self.subTest(content=content):
				self.assertEqual(einvoice.attached_names(content), ())


class RefusalTest(TestCase):
	def test_what_is_no_xml(self) -> None:
		for content in (b"", b"plain text", b"<unclosed>", b"\xff\xfe\x00", b"<a>&undefined;</a>"):
			with self.subTest(content=content):
				self.assertEqual(einvoice.read(content), (None, einvoice.NOT_XML))

	def test_xml_that_is_no_e_invoice(self) -> None:
		for content in (
			b"<root/>",
			samples.document(samples.CII_ROOT.replace("CrossIndustryInvoice:100", "Other:100"), ""),
		):
			with self.subTest(content=content):
				self.assertEqual(einvoice.read(content), (None, einvoice.NOT_AN_EINVOICE))
		self.assertEqual(
			einvoice.read(b'<Invoice xmlns="urn:example:other"/>'), (None, einvoice.NOT_AN_EINVOICE)
		)

	def test_a_file_above_the_limit_is_not_read(self) -> None:
		self.assertEqual(einvoice.read(b" " * (einvoice.MAX_BYTES + 1)), (None, einvoice.TOO_LARGE))

	def test_something_that_is_no_bytes(self) -> None:
		self.assertEqual(einvoice.read("<a/>"), (None, einvoice.TOO_LARGE))
		self.assertEqual(einvoice.read(None), (None, einvoice.TOO_LARGE))

	def test_too_many_lines(self) -> None:
		line = str(
			x(
				"ram:IncludedSupplyChainTradeLineItem",
				x("ram:AssociatedDocumentLineDocument", x("ram:LineID", "1")),
			)
		)
		content = samples.document(
			samples.CII_ROOT,
			x("rsm:ExchangedDocument", x("ram:ID", "X-1")),
			"<rsm:SupplyChainTradeTransaction>"
			+ line * (MAX_LINES + 1)
			+ "</rsm:SupplyChainTradeTransaction>",
		)
		self.assertEqual(einvoice.read(content), (None, einvoice.TOO_MANY_LINES))
		self.assertEqual(len(read(samples.cii(lines=2))["lines"]), 2)


class SafetyTest(TestCase):
	"""An XML document that declares entities or a DOCTYPE is refused before anything is expanded or fetched."""

	def test_an_entity_expansion_bomb(self) -> None:
		bomb = (
			'<?xml version="1.0"?><!DOCTYPE lolz [<!ENTITY lol "lol"><!ENTITY lol2 "&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;">'
			'<!ENTITY lol3 "&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;">]>'
			'<rsm:CrossIndustryInvoice xmlns:rsm="urn:un:unece:uncefact:data:standard:CrossIndustryInvoice:100">&lol3;</rsm:CrossIndustryInvoice>'
		)
		self.assertEqual(einvoice.read(bomb.encode()), (None, einvoice.DOCTYPE))

	def test_an_external_entity(self) -> None:
		hostile = (
			'<?xml version="1.0"?><!DOCTYPE d [<!ENTITY file SYSTEM "file:///etc/hostname">]>'
			'<rsm:CrossIndustryInvoice xmlns:rsm="urn:un:unece:uncefact:data:standard:CrossIndustryInvoice:100">'
			"<rsm:ExchangedDocument>&file;</rsm:ExchangedDocument></rsm:CrossIndustryInvoice>"
		)
		self.assertEqual(einvoice.read(hostile.encode()), (None, einvoice.DOCTYPE))

	def test_a_doctype_in_another_encoding(self) -> None:
		text = '<?xml version="1.0" encoding="UTF-16"?><!DOCTYPE d [<!ENTITY e "x">]><d>&e;</d>'
		self.assertEqual(einvoice.read(text.encode("utf-16")), (None, einvoice.DOCTYPE))

	def test_a_doctype_without_entities_is_refused_too(self) -> None:
		self.assertEqual(einvoice.read(b"<!DOCTYPE d><d/>"), (None, einvoice.DOCTYPE))

	def test_a_doctype_inside_an_embedded_xml(self) -> None:
		pdf = samples.pdf(("factur-x.xml", b'<!DOCTYPE d [<!ENTITY e "x">]><d>&e;</d>'))
		self.assertEqual(einvoice.read(pdf), (None, einvoice.DOCTYPE))

	def test_deeply_nested_elements_do_not_break_the_reader(self) -> None:
		deep = b"<a>" * 5000 + b"</a>" * 5000
		self.assertEqual(einvoice.read(deep)[0], None)
