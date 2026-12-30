"""OASIS UBL read into the model: the same invoice as in CII, a credit note, a direct debit, the payee, and the
details only UBL carries. The cases are those the two readers the library replaces prove, written against the
full model."""

import datetime
from decimal import Decimal
from unittest import TestCase

from einvoice_parser.model import Account, DirectDebit, DiscountTerm, Identifier, Preceding
from einvoice_parser.result import Reading
from tests.bounds import measured
from tests.samples import compact as files
from tests.samples import documents as samples
from tests.samples.documents import x
from tests.test_cii import read, reading


def ubl(*content: object) -> bytes:
	return samples.document(samples.UBL_INVOICE_ROOT, x("cbc:ID", "U-1"), *content)


class InvoiceTest(TestCase):
	def setUp(self) -> None:
		self.reading: Reading = reading(samples.ubl())
		self.data = self.reading.document

	def test_the_same_invoice_as_in_cii(self) -> None:
		cii = read(samples.cii())
		for field in ("type_code", "number", "issue_date", "currency", "buyer_reference", "order_reference"):
			with self.subTest(field=field):
				self.assertEqual(getattr(self.data, field), getattr(cii, field))
		self.assertEqual(
			(self.data.sales_order_reference, self.data.contract_reference, self.data.project_reference),
			("SO-9", "CONTRACT-3", "PROJECT-8"),
		)
		self.assertEqual(
			(self.data.delivery_date, self.data.period_start), (cii.delivery_date, cii.period_start)
		)
		self.assertEqual((self.data.totals, self.data.vat, self.data.notes), (cii.totals, cii.vat, cii.notes))
		self.assertEqual(self.data.adjustments, cii.adjustments)

	def test_the_syntax_and_the_container(self) -> None:
		self.assertEqual(
			(self.reading.format.syntax, self.reading.format.root, self.reading.container),
			("ubl", "Invoice", "xml"),
		)

	def test_the_seller_with_its_identifiers(self) -> None:
		seller = self.data.seller
		assert seller is not None
		self.assertEqual((seller.name, seller.trade_name), ("Muster Software GmbH", "Muster Software"))
		self.assertEqual((seller.vat_id, seller.tax_number), ("DE123456789", "27/123/45678"))
		self.assertEqual(seller.legal_registration, Identifier("HRB 12345", "0002"))
		self.assertEqual(seller.identifiers, (Identifier("SELLER-17"),))
		self.assertEqual(
			(seller.address.line_one, seller.address.postcode, seller.address.city, seller.address.country),
			("Beispielweg 1", "10115", "Berlin", "DE"),
		)
		self.assertEqual(
			(seller.contact.person, seller.contact.phone, seller.contact.email),
			("Erika Beispiel", "+49 30 5550100", "erika@example.com"),
		)

	def test_the_buyer(self) -> None:
		buyer = self.data.buyer
		assert buyer is not None
		self.assertEqual((buyer.name, buyer.trade_name, buyer.vat_id), ("Beispiel Handel AG", "", ""))

	def test_the_lines(self) -> None:
		first, second = self.data.lines
		self.assertEqual(
			(first.position, first.item, first.quantity, first.unit), ("1", "Consulting", Decimal(10), "HUR")
		)
		self.assertEqual(
			(first.buyer_item_id, first.note, first.price_base_quantity), ("BUY-1", "Note 1", Decimal(1))
		)
		self.assertEqual((second.unit, str(second.vat_rate)), ("H87", "7"))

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

	def test_the_creditor_identifier_alone_is_no_direct_debit_when_the_invoice_is_paid_by_transfer(
		self,
	) -> None:
		payment = self.data.payment
		self.assertEqual(payment.creditor_id, "DE98ZZZ09999999999")
		self.assertIsNone(payment.direct_debit)

	def test_the_early_payment_discount_of_the_structured_terms(self) -> None:
		self.assertEqual(
			self.data.payment.discounts,
			(DiscountTerm(days=Decimal(14), percent=Decimal("2.00"), base_amount=Decimal("1100.00")),),
		)

	def test_a_payee_that_is_not_the_seller(self) -> None:
		payee = self.data.payee
		assert payee is not None
		self.assertEqual(
			(payee.name, payee.identifiers), ("Payment Service Example Ltd", (Identifier("PAYEE-1"),))
		)

	def test_attached_names(self) -> None:
		from einvoice_parser import attached_names

		self.assertEqual(attached_names(samples.ubl(attachment="invoice.pdf")), ("invoice.pdf",))


class CreditNoteAndDebitTest(TestCase):
	def test_a_ubl_credit_note_reads_its_own_root_and_lines(self) -> None:
		result = reading(samples.ubl("G-2027-0003", credit_note=True, preceding="R-2026-0001"))
		data = result.document
		self.assertEqual(
			(result.format.root, data.type_code, data.number), ("CreditNote", "381", "G-2027-0003")
		)
		self.assertEqual(data.preceding, (Preceding("R-2026-0001", datetime.date(2026, 12, 15)),))
		self.assertEqual([line.quantity for line in data.lines], [Decimal(10), Decimal(5)])
		self.assertIsNone(data.payment.due_date)

	def test_a_credit_note_without_a_type_code(self) -> None:
		result = reading(files.ubl(credit=True, type_code=""))
		self.assertEqual((result.format.root, result.document.type_code), ("CreditNote", ""))

	def test_the_mandate_the_creditor_and_the_debited_account_stay_apart_from_the_transfer(self) -> None:
		payment = read(samples.ubl(debit=True)).payment
		self.assertEqual((payment.means_code, payment.credit_transfers), ("59", ()))
		self.assertEqual(
			payment.direct_debit, DirectDebit("MANDATE-77", "DE98ZZZ09999999999", samples.BUYER_IBAN)
		)

	def test_a_due_date_of_the_payment_means_of_a_ubl_credit_note(self) -> None:
		note = samples.document(
			samples.UBL_CREDIT_NOTE_ROOT,
			x("cbc:ID", "G-1"),
			x("cac:PaymentMeans", x("cbc:PaymentMeansCode", "30")),
			x("cac:PaymentMeans", x("cbc:PaymentMeansCode", "30"), x("cbc:PaymentDueDate", "2027-03-01")),
		)
		self.assertEqual(read(note).payment.due_date, datetime.date(2027, 3, 1))


class SmallerDocumentsTest(TestCase):
	def test_a_date_with_a_zone(self) -> None:
		self.assertEqual(
			read(ubl(x("cbc:IssueDate", "2027-01-05+01:00"))).issue_date, datetime.date(2027, 1, 5)
		)

	def test_an_account_that_is_no_iban_is_kept_as_it_is(self) -> None:
		content = ubl(
			x(
				"cac:PaymentMeans",
				x("cbc:PaymentMeansCode", "30"),
				x("cac:PayeeFinancialAccount", x("cbc:ID", "12345-67")),
			)
		)
		(account,) = read(content).payment.credit_transfers
		self.assertEqual((account.account, account.iban), ("12345-67", ""))

	def test_an_account_without_a_number_is_listed_but_is_no_credit_transfer(self) -> None:
		content = ubl(
			x(
				"cac:PaymentMeans",
				x("cbc:PaymentMeansCode", "30"),
				x(
					"cac:PayeeFinancialAccount",
					x(
						"cac:FinancialInstitutionBranch",
						x("cbc:ID", "EXAMPLEXXX"),
						x("cbc:Name", "Beispielbank"),
					),
				),
			)
		)
		payment = read(content).payment
		self.assertEqual(
			(payment.accounts, payment.credit_transfers),
			((Account(bic="EXAMPLEXXX", bank="Beispielbank"),), ()),
		)

	def test_a_party_with_a_trade_name_only_is_named_by_it(self) -> None:
		data = read(
			ubl(
				x(
					"cac:AccountingSupplierParty",
					x("cac:Party", x("cac:PartyName", x("cbc:Name", "Trade Only"))),
				),
				x("cac:AccountingCustomerParty", x("cac:Party")),
			)
		)
		assert data.seller is not None and data.buyer is not None
		self.assertEqual((data.seller.name, data.seller.trade_name, data.buyer.name), ("Trade Only", "", ""))

	def test_a_trading_name_equal_to_the_legal_name_is_none(self) -> None:
		seller = read(files.ubl(same_names=True)).seller
		assert seller is not None
		self.assertEqual(seller.trade_name, "")

	def test_a_second_tax_total_in_another_currency_is_not_the_vat(self) -> None:
		content = ubl(
			x("cac:TaxTotal", x("cbc:TaxAmount", "19.00", currencyID="EUR")),
			x("cac:TaxTotal", x("cbc:TaxAmount", "21.00", currencyID="USD")),
		)
		self.assertEqual(read(content).totals.vat, Decimal("19.00"))

	def test_a_ubl_party_with_an_address_line_and_two_tax_schemes(self) -> None:
		content = ubl(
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
					x("cac:PartyTaxScheme", x("cbc:CompanyID", ""), x("cac:TaxScheme", x("cbc:ID", "FC"))),
					x(
						"cac:PartyLegalEntity",
						x("cbc:RegistrationName", "Buyer Registered"),
						x("cbc:CompanyID", "X-9"),
					),
				),
			)
		)
		buyer = read(content).buyer
		assert buyer is not None
		self.assertEqual(
			(buyer.name, buyer.trade_name, buyer.tax_number), ("Buyer Registered", "Buyer Trade", "12/345")
		)
		self.assertEqual(
			(buyer.address.line_one, buyer.address.line_two, buyer.address.line_three),
			("", "Floor 2", "Care of Example"),
		)
		self.assertEqual(buyer.legal_registration, Identifier("X-9"))

	def test_terms_with_a_line_that_does_not_read_keep_it(self) -> None:
		text = "Pay soon.\n#SKONTO#TAGE=x#PROZENT=2#\n#SKONTO#TAGE=7#PROZENT=1.5#"
		payment = read(ubl(x("cac:PaymentTerms", x("cbc:Note", text)))).payment
		self.assertEqual(payment.terms, "Pay soon.\n#SKONTO#TAGE=x#PROZENT=2#")
		self.assertEqual([term.days for term in payment.discounts], [Decimal(7)])

	def test_the_first_payment_reference_that_is_given(self) -> None:
		content = ubl(
			x("cac:PaymentMeans", x("cbc:PaymentMeansCode", "1")),
			x("cac:PaymentMeans", x("cbc:PaymentMeansCode", "58"), x("cbc:PaymentID", "REF-2")),
		)
		payment = read(content).payment
		self.assertEqual(
			(payment.reference, payment.means_codes, payment.means_text), ("REF-2", ("1", "58"), "")
		)

	def test_the_first_sepa_creditor_identifier_in_any_case_and_not_as_an_identifier(self) -> None:
		party = x(
			"cac:AccountingSupplierParty",
			x(
				"cac:Party",
				x("cac:PartyIdentification", x("cbc:ID", "", schemeID="SEPA")),
				x("cac:PartyIdentification", x("cbc:ID", "DE98ZZZ09999999999", schemeID="sepa")),
				x("cac:PartyIdentification", x("cbc:ID", "DE11ZZZ00000000001", schemeID="SEPA")),
				x("cac:PartyName", x("cbc:Name", "S")),
			),
		)
		data = read(ubl(party))
		assert data.seller is not None
		self.assertEqual((data.payment.creditor_id, data.seller.identifiers), ("DE98ZZZ09999999999", ()))


class CompactInvoiceTest(TestCase):
	def setUp(self) -> None:
		self.data = read(files.ubl())

	def test_the_parties(self) -> None:
		data = self.data
		assert data.seller is not None and data.buyer is not None and data.payee is not None
		self.assertEqual(
			(data.seller.address.line_two, data.seller.address.line_three), ("Hinterhaus", "3. Etage")
		)
		self.assertEqual((data.seller.vat_id, data.seller.tax_number), ("DE123456789", "30/123/45678"))
		self.assertEqual(data.seller.identifiers, (Identifier("other", "XYZ"),))
		self.assertEqual(data.buyer.identifiers, (Identifier("K-4711"),))
		self.assertEqual(
			(data.payee.name, data.payee.identifiers), ("Inkasso Beispiel GmbH", (Identifier("P-9"),))
		)

	def test_the_delivery(self) -> None:
		delivery = self.data.delivery
		assert delivery is not None
		self.assertEqual(
			(
				delivery.name,
				delivery.address.line_one,
				delivery.address.line_two,
				delivery.address.postcode,
				delivery.address.city,
				delivery.address.country,
			),
			("Lager Nord", "Lagerweg 3", "Tor 4", "20095", "Hamburg", "DE"),
		)
		self.assertIsNone(read(ubl(x("cac:Delivery", x("cbc:ActualDeliveryDate", "2027-01-10")))).delivery)

	def test_the_payment(self) -> None:
		payment = self.data.payment
		self.assertEqual(
			payment.accounts,
			(Account(iban=files.SELLER_IBAN, bic="TESTDEFFXXX", holder="Beispiel Handel GmbH"),),
		)
		self.assertEqual(
			(payment.mandate, payment.debited_account, payment.creditor_id),
			("M-002", files.BUYER_IBAN, "DE98ZZZ09999999999"),
		)
		self.assertEqual(
			(payment.reference, payment.due_date, payment.means_codes),
			("GS-77", datetime.date(2026, 2, 17), ("58", "58")),
		)
		self.assertEqual(payment.discounts, (DiscountTerm(days=Decimal(8), percent=Decimal("2.00")),))

	def test_the_due_date_of_the_payment_means(self) -> None:
		xml = files.ubl().replace(b"<cbc:DueDate>2026-02-17</cbc:DueDate>", b"")
		xml = xml.replace(
			b"<cbc:PaymentID>", b"<cbc:PaymentDueDate>2026-03-01</cbc:PaymentDueDate><cbc:PaymentID>"
		)
		self.assertEqual(read(xml).payment.due_date, datetime.date(2026, 3, 1))

	def test_the_vat_rows_and_the_lines(self) -> None:
		(row,) = self.data.vat
		self.assertEqual((row.category, str(row.rate), row.exemption_reason), ("S", "19", "none"))
		(line,) = self.data.lines
		self.assertEqual(
			(line.period_start, line.period_end, line.order_line_reference),
			(datetime.date(2026, 1, 1), datetime.date(2026, 1, 31), "10"),
		)
		self.assertEqual(
			[(item.charge, str(item.amount)) for item in line.adjustments], [(False, "3.00"), (True, "4.00")]
		)

	def test_a_credit_note(self) -> None:
		data = read(files.ubl(credit=True, type_code="381"))
		self.assertEqual((data.type_code, data.lines[0].quantity), ("381", Decimal(2)))


class ForeignCurrencyTest(TestCase):
	"""Of two TaxTotal, the one in the currency of the document carries the subtotals; the other is the VAT total
	in the accounting currency. EN 16931 prescribes no order."""

	def totals(self, *order: str) -> tuple[Decimal | None, Decimal | None, str]:
		own = x(
			"cac:TaxTotal",
			x("cbc:TaxAmount", "19.00", currencyID="USD"),
			x(
				"cac:TaxSubtotal",
				x("cbc:TaxableAmount", "100.00", currencyID="USD"),
				x("cbc:TaxAmount", "19.00", currencyID="USD"),
			),
		)
		accounting = x("cac:TaxTotal", x("cbc:TaxAmount", "17.10", currencyID="EUR"))
		parts = {"own": own, "accounting": accounting}
		data = read(
			ubl(
				x("cbc:DocumentCurrencyCode", "USD"),
				x("cbc:TaxCurrencyCode", "EUR"),
				*(parts[name] for name in order),
			)
		).totals
		return data.vat, data.vat_accounting, data.vat_accounting_currency

	def test_the_vat_total_in_the_currency_of_the_document_in_either_order(self) -> None:
		for order in (("own", "accounting"), ("accounting", "own")):
			with self.subTest(order=order):
				self.assertEqual(self.totals(*order), (Decimal("19.00"), Decimal("17.10"), "EUR"))

	def test_without_currencies_the_tax_total_with_the_subtotals_is_the_vat_total(self) -> None:
		content = ubl(
			x("cac:TaxTotal", x("cbc:TaxAmount", "17.10")),
			x("cac:TaxTotal", x("cbc:TaxAmount", "19.00"), x("cac:TaxSubtotal", x("cbc:TaxAmount", "19.00"))),
		)
		data = read(content).totals
		self.assertEqual(
			(data.vat, data.vat_accounting, data.vat_accounting_currency),
			(Decimal("19.00"), Decimal("17.10"), ""),
		)

	def test_one_tax_total(self) -> None:
		data = read(ubl(x("cac:TaxTotal", x("cbc:TaxAmount", "19.00", currencyID="EUR")))).totals
		self.assertEqual((data.vat, data.vat_accounting), (Decimal("19.00"), None))


class PeppolTest(TestCase):
	"""Where Peppol BIS Billing 3.0 places a business term in a credit note."""

	def test_the_project_reference_of_a_credit_note_is_a_document_reference_of_type_50(self) -> None:
		note = samples.document(
			samples.UBL_CREDIT_NOTE_ROOT,
			x("cbc:ID", "G-1"),
			x("cac:AdditionalDocumentReference", x("cbc:ID", "OBJECT-1"), x("cbc:DocumentTypeCode", "130")),
			x("cac:AdditionalDocumentReference", x("cbc:ID", "PROJECT-8"), x("cbc:DocumentTypeCode", "50")),
		)
		self.assertEqual(read(note).project_reference, "PROJECT-8")
		self.assertEqual(read(samples.ubl()).project_reference, "PROJECT-8")

	def test_the_creditor_identifier_of_the_payee(self) -> None:
		payee = x(
			"cac:PayeeParty",
			x("cac:PartyIdentification", x("cbc:ID", "DE11ZZZ00000000001", schemeID="SEPA")),
			x("cac:PartyIdentification", x("cbc:ID", "PAYEE-1")),
			x("cac:PartyName", x("cbc:Name", "Payee")),
		)
		data = read(
			ubl(
				payee,
				x(
					"cac:PaymentMeans",
					x("cbc:PaymentMeansCode", "59"),
					x("cac:PaymentMandate", x("cbc:ID", "M-1")),
				),
			)
		)
		assert data.payee is not None
		self.assertEqual(
			(data.payment.creditor_id, data.payee.identifiers),
			("DE11ZZZ00000000001", (Identifier("PAYEE-1"),)),
		)
		self.assertEqual(read(samples.ubl()).payment.creditor_id, "DE98ZZZ09999999999")


class SilentDropTest(TestCase):
	def test_a_date_and_a_country_that_are_none_are_findings(self) -> None:
		content = ubl(
			x("cbc:IssueDate", "2027-02-30"),
			x(
				"cac:AccountingSupplierParty",
				x("cac:Party", x("cac:PostalAddress", x("cac:Country", x("cbc:IdentificationCode", "DEU")))),
			),
		)
		result = reading(content)
		self.assertEqual(
			sorted((finding.code, finding.where, finding.value) for finding in result.findings),
			[
				("invalid_country", "seller.address.country", "DEU"),
				("unreadable_date", "issue_date", "2027-02-30"),
			],
		)


class WideDocumentTest(TestCase):
	def test_ten_mebibytes_of_a_ubl_invoice_take_bounded_time_and_memory(self) -> None:
		for unit in ("<a/>", "<cbc:ID>1</cbc:ID>", "<cac:InvoiceLine><cbc:ID>1</cbc:ID></cac:InvoiceLine>"):
			with self.subTest(unit=unit):
				seconds, mebibytes, answer = measured(
					"import einvoice_parser\n"
					"from einvoice_parser import MAX_BYTES\n"
					"from tests.samples.documents import UBL_INVOICE_ROOT\n"
					f"unit = {unit!r}\n"
					"tail = '</Invoice>'\n"
					"count = (MAX_BYTES - len(UBL_INVOICE_ROOT) - len(tail)) // len(unit)\n"
					"result = einvoice_parser.read((UBL_INVOICE_ROOT + unit * count + tail).encode())\n"
					"print(getattr(result, 'reason', 'read'))\n"
				)
				self.assertIn(answer, ("read", "too_large"))
				self.assertLess(seconds, 20)
				self.assertLess(mebibytes, 500)
