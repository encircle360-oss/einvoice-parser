"""What the views derive beyond the fields of the model: the percentage of a line adjustment and the line sums
of the document-data view (the cases of Bankbote's own tests of its derived values), the grouping of accounts,
and how each view words the refusals and findings of the library."""

from decimal import Decimal
from typing import Any
from unittest import TestCase

from einvoice_parser.model import Adjustment, Document, Line, Payment, Totals
from einvoice_parser.result import Finding, FindingCode, Format, Reading, Reason, Refusal
from einvoice_parser.views import document_data, structure
from einvoice_parser.views.document_data import (
	CATEGORY_WORDS,
	MEANS_WORDS,
	TYPE_WORDS,
	account_text,
	amount_text,
)


def reading(document: Document, *findings: Finding) -> Reading:
	return Reading(document=document, format=Format("cii", "CrossIndustryInvoice"), findings=findings)


def sheet(lines: list[Line], **totals: Decimal) -> dict[str, Any]:
	data, reason = document_data(
		reading(Document(number="X-1", lines=tuple(lines), totals=Totals(net=Decimal("100.00"), **totals)))
	)
	assert data is not None, reason
	return data


def line(**changes: Any) -> Line:
	values: dict[str, Any] = {
		"item": "Widget",
		"quantity": Decimal(1),
		"unit_price": Decimal("5.00"),
		"net": Decimal("0.00"),
	}
	return Line(**{**values, **changes})


def money(value: str) -> Decimal:
	return Decimal(value)


class LineAdjustmentTest(TestCase):
	def test_a_line_allowance_gets_its_percentage_from_price_and_quantity(self) -> None:
		data = sheet([line(adjustments=(Adjustment(amount=money("5.00"), reason="Rabatt"),))])
		(adjustment,) = data["lines"][0]["adjustments"]
		self.assertEqual((adjustment["amount"], adjustment["percent"]), ("5.00", "100"))
		self.assertEqual((adjustment["base_amount"], adjustment["reason"]), ("5.00", "Rabatt"))

	def test_the_base_is_the_price_times_the_quantity_for_the_quantity_the_price_is_for(self) -> None:
		priced = line(
			quantity=Decimal(250),
			unit_price=money("10.00"),
			price_base_quantity=Decimal(100),
			adjustments=(Adjustment(amount=money("2.50")),),
		)
		(adjustment,) = sheet([priced])["lines"][0]["adjustments"]
		self.assertEqual((adjustment["base_amount"], adjustment["percent"]), ("25.00", "10"))

	def test_the_base_the_document_gives_is_used_before_price_and_quantity(self) -> None:
		given = Adjustment(amount=money("25.00"), base_amount=money("200.00"))
		(adjustment,) = sheet([line(adjustments=(given,))])["lines"][0]["adjustments"]
		self.assertEqual((adjustment["base_amount"], adjustment["percent"]), ("200.00", "12.5"))

	def test_a_percentage_the_document_gives_is_kept(self) -> None:
		given = Adjustment(amount=money("5.00"), percent=Decimal(7))
		(adjustment,) = sheet([line(adjustments=(given,))])["lines"][0]["adjustments"]
		self.assertEqual((adjustment["base_amount"], adjustment["percent"]), ("", "7"))

	def test_a_charge_gets_its_percentage_too(self) -> None:
		given = Adjustment(charge=True, amount=money("1.50"))
		(adjustment,) = sheet([line(unit_price=money("30.00"), adjustments=(given,))])["lines"][0][
			"adjustments"
		]
		self.assertEqual((adjustment["charge"], adjustment["percent"]), (True, "5"))

	def test_a_percentage_that_is_not_exact_is_left_out(self) -> None:
		given = Adjustment(amount=money("1.00"))
		(adjustment,) = sheet([line(unit_price=money("3.00"), adjustments=(given,))])["lines"][0][
			"adjustments"
		]
		self.assertEqual((adjustment["percent"], adjustment["base_amount"]), ("", ""))

	def test_a_base_that_is_not_exact_to_six_places_is_not_shown(self) -> None:
		given = Adjustment(amount=money("1.00"))
		priced = line(
			unit_price=money("3.00"),
			price_base_quantity=Decimal(7),
			quantity=Decimal(7),
			adjustments=(given,),
		)
		(adjustment,) = sheet([priced])["lines"][0]["adjustments"]
		self.assertEqual((adjustment["percent"], adjustment["base_amount"]), ("", ""))
		priced = line(
			unit_price=money("1.00"),
			price_base_quantity=Decimal(3),
			quantity=Decimal(1),
			adjustments=(Adjustment(amount=money("0.01")),),
		)
		(adjustment,) = sheet([priced])["lines"][0]["adjustments"]
		self.assertEqual((adjustment["percent"], adjustment["base_amount"]), ("3", ""))

	def test_an_allowance_of_nothing_or_without_an_amount_has_no_percentage(self) -> None:
		for given in (
			Adjustment(amount=money("0.00")),
			Adjustment(),
			Adjustment(amount=money("1.00"), base_amount=money("0")),
		):
			with self.subTest(given=given):
				(adjustment,) = sheet([line(adjustments=(given,))])["lines"][0]["adjustments"]
				self.assertEqual(adjustment["percent"], "")

	def test_a_price_for_no_quantity_has_no_percentage(self) -> None:
		priced = line(price_base_quantity=Decimal(0), adjustments=(Adjustment(amount=money("1.00")),))
		(adjustment,) = sheet([priced])["lines"][0]["adjustments"]
		self.assertEqual(adjustment["percent"], "")

	def test_a_line_without_a_price_has_no_percentage(self) -> None:
		(adjustment,) = sheet([line(unit_price=None, adjustments=(Adjustment(amount=money("1.00")),))])[
			"lines"
		][0]["adjustments"]
		self.assertEqual(adjustment["percent"], "")

	def test_the_totals_say_how_much_of_the_net_amount_is_line_discounts_and_line_charges(self) -> None:
		lines = [
			line(
				adjustments=(Adjustment(amount=money("5.00")), Adjustment(charge=True, amount=money("1.25")))
			),
			line(adjustments=(Adjustment(amount=money("0.75")),)),
		]
		totals = sheet(lines)["totals"]
		self.assertEqual((totals["line_allowances"], totals["line_charges"]), ("5.75", "1.25"))
		self.assertEqual(totals["net"], "100.00")

	def test_the_allowances_of_the_document_are_not_part_of_the_line_sums(self) -> None:
		data, _reason = document_data(
			reading(
				Document(
					number="X-1",
					lines=(line(),),
					adjustments=(Adjustment(amount=money("10.00")),),
					totals=Totals(allowances=money("10.00")),
				)
			)
		)
		assert data is not None
		totals: Any = data["totals"]
		self.assertEqual(
			(totals["line_allowances"], totals["line_charges"], totals["allowances"]), ("", "", "10.00")
		)


class TextTest(TestCase):
	def test_an_amount_has_two_places_at_least_and_minus_zero_is_zero(self) -> None:
		for value, text in (
			("1190", "1190.00"),
			("0.125", "0.125"),
			("-0", "0.00"),
			("1E+2", "100.00"),
			("-5.5", "-5.50"),
		):
			with self.subTest(value=value):
				self.assertEqual(amount_text(Decimal(value)), text)

	def test_an_iban_is_grouped_and_another_account_is_left_alone(self) -> None:
		self.assertEqual(account_text("de33123456780000000004"), "DE33 1234 5678 0000 0000 04")
		self.assertEqual(account_text(" 12345-67 "), "12345-67")
		data, _reason = document_data(
			reading(Document(number="X-1", payment=Payment(mandate="M-1", debited_account=" 12345-67 ")))
		)
		assert data is not None
		payment: Any = data["payment"]
		self.assertEqual(
			payment["direct_debit"], {"mandate": "M-1", "creditor_id": "", "debited_account": "12345-67"}
		)

	def test_every_code_of_the_lists_has_a_word(self) -> None:
		for words in (TYPE_WORDS, MEANS_WORDS, CATEGORY_WORDS):
			for code, word in words.items():
				with self.subTest(code=code):
					self.assertTrue(word)


class ReasonTest(TestCase):
	"""Each view words what the library refuses in the reasons its consumer knows."""

	def test_a_refusal_keeps_its_reason_or_the_nearest_one_the_consumer_knows(self) -> None:
		for reason, expected in (
			(Reason.TOO_LARGE, "too_large"),
			(Reason.NOT_XML, "not_xml"),
			(Reason.DOCTYPE, "doctype"),
			(Reason.TOO_DEEP, "not_xml"),
			(Reason.NOT_AN_EINVOICE, "not_an_einvoice"),
			(Reason.UNSUPPORTED_FORMAT, "not_an_einvoice"),
			(Reason.UNREADABLE_PDF, "unreadable_pdf"),
			(Reason.ENCRYPTED_PDF, "encrypted_pdf"),
			(Reason.NO_EMBEDDED_XML, "no_embedded_xml"),
		):
			with self.subTest(reason=reason):
				self.assertEqual(document_data(Refusal(reason)), (None, expected))
				self.assertEqual(structure(Refusal(reason)), (None, expected))

	def test_the_document_data_view_refuses_on_the_findings_bankbote_refused_on(self) -> None:
		document = Document(number="X-1")
		for findings, expected in (
			((FindingCode.INCOMPLETE,), "incomplete"),
			((FindingCode.TOO_MANY_LINES, FindingCode.INCOMPLETE), "too_many_lines"),
			((FindingCode.INCOMPLETE, FindingCode.UNREADABLE_AMOUNT), "unreadable_amount"),
		):
			with self.subTest(expected=expected):
				result = reading(document, *(Finding(code) for code in findings))
				self.assertEqual(document_data(result), (None, expected))
				self.assertIsNotNone(structure(result)[0])

	def test_a_reduced_profile_refuses_in_neither_view(self) -> None:
		result = reading(Document(number="X-1"), Finding(FindingCode.REDUCED_PROFILE))
		self.assertIsNotNone(document_data(result)[0])
		self.assertIsNotNone(structure(result)[0])

	def test_the_structure_names_a_syntax_it_has_no_spelling_for_in_capitals(self) -> None:
		result = Reading(document=Document(number="X-1"), format=Format("example", "Bill"))
		data, _reason = structure(result)
		assert data is not None
		meta: Any = data["_meta"]
		self.assertEqual(meta["syntax"], "EXAMPLE")
