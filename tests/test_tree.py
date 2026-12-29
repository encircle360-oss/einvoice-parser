"""Texts, numbers, dates and payment terms as the formats read them."""

import datetime
from decimal import Decimal
from unittest import TestCase

from einvoice_parser.model import DiscountTerm
from einvoice_parser.safe_xml import parse
from einvoice_parser.tree import (
	MAX_PLACES,
	Findings,
	attribute,
	block,
	cii_date,
	find,
	first,
	iso_date,
	number,
	payment_terms,
	text,
)


class NumberTest(TestCase):
	def test_a_number_keeps_its_places_and_its_sign(self) -> None:
		for value, expected in (("2.500", "2.500"), ("-5.50", "-5.50"), (" 19 ", "19"), ("1E+2", "1E+2")):
			with self.subTest(value=value):
				self.assertEqual(str(number(value)), expected)

	def test_what_is_no_finite_number_is_none(self) -> None:
		for value in ("12,50", "abc", "NaN", "Infinity", "-inf", "", "1 000"):
			with self.subTest(value=value):
				self.assertIsNone(number(value))

	def test_a_number_with_too_many_places_is_none(self) -> None:
		self.assertIsNotNone(number("1" * MAX_PLACES))
		self.assertIsNotNone(number("0." + "1" * MAX_PLACES))
		self.assertIsNone(number("1" * (MAX_PLACES + 1)))
		self.assertIsNone(number("0." + "1" * (MAX_PLACES + 1)))
		self.assertIsNone(number("1E+999999999"))
		self.assertIsNone(number("1E-999999999"))

	def test_findings_record_what_is_no_number_and_leave_out_what_is_empty(self) -> None:
		findings = Findings()
		self.assertIsNone(findings.number("  ", "totals.due"))
		self.assertEqual(findings.number("7", "totals.due"), Decimal(7))
		self.assertIsNone(findings.number(" two ", "lines[0].quantity"))
		self.assertEqual(
			[(item.code, item.where, item.value) for item in findings.items],
			[("unreadable_amount", "lines[0].quantity", "two")],
		)


class DateTest(TestCase):
	def test_the_forms_of_a_date(self) -> None:
		for value, expected in (
			("20260115", datetime.date(2026, 1, 15)),
			("2026-01-15", datetime.date(2026, 1, 15)),
			("2026-01-15Z", datetime.date(2026, 1, 15)),
			("2026-01-15+01:00", datetime.date(2026, 1, 15)),
			("2026-01-15T10:00:00", datetime.date(2026, 1, 15)),
			(" 20260115 ", datetime.date(2026, 1, 15)),
			("2026-02-30", None),
			("2027-13-45", None),
			("15.01.2026", None),
			("202701", None),
			("", None),
		):
			with self.subTest(value=value):
				self.assertEqual(iso_date(value), expected)


class PaymentTermsTest(TestCase):
	def test_the_lines_of_early_payment_discount_are_read_and_taken_out(self) -> None:
		text, terms = payment_terms(
			"Payable within 30 days.\n#SKONTO#TAGE=14#PROZENT=2.00#BASISBETRAG=1100.00#"
		)
		self.assertEqual(text, "Payable within 30 days.")
		self.assertEqual(
			terms, (DiscountTerm(days=Decimal(14), percent=Decimal("2.00"), base_amount=Decimal("1100.00")),)
		)

	def test_a_line_that_does_not_read_stays(self) -> None:
		text, terms = payment_terms("Pay soon.\n#SKONTO#TAGE=x#PROZENT=2#\n#SKONTO#TAGE=7#PROZENT=1.5#")
		self.assertEqual(text, "Pay soon.\n#SKONTO#TAGE=x#PROZENT=2#")
		self.assertEqual([term.days for term in terms], [Decimal(7)])

	def test_a_decimal_comma_and_small_letters_read_too(self) -> None:
		text, terms = payment_terms("Zahlbar in 14 Tagen #skonto#tage=8#prozent=2,00#")
		self.assertEqual(text, "")
		self.assertEqual(terms, (DiscountTerm(days=Decimal(8), percent=Decimal("2.00")),))

	def test_terms_without_a_discount(self) -> None:
		self.assertEqual(payment_terms("Zahlbar sofort"), ("Zahlbar sofort", ()))
		self.assertEqual(payment_terms("#SKONTO#OTHER=1#"), ("", (DiscountTerm(),)))


class TextTest(TestCase):
	def setUp(self) -> None:
		self.root = parse(
			b'<r xmlns:p="urn:example:p"><p:a>  one \t two </p:a><p:b>line  one\n\n  line two  </p:b>'
			b'<p:c format=" 102 ">20270105</p:c></r>'
		)

	def test_a_text_has_its_whitespace_collapsed_and_a_block_keeps_its_lines(self) -> None:
		self.assertEqual(text(self.root, "a"), "one two")
		self.assertEqual(block(self.root, "b"), "line one\nline two")
		self.assertEqual((text(self.root, "missing"), block(self.root, "missing")), ("", ""))

	def test_an_attribute_is_trimmed(self) -> None:
		self.assertEqual(attribute(find(self.root, "c"), "format"), "102")
		self.assertEqual(attribute(find(self.root, "c"), "missing"), "")

	def test_the_first_value_that_is_not_empty(self) -> None:
		self.assertEqual(first(["", "x", "y"]), "x")
		self.assertEqual(first([]), "")


class CiiDateTest(TestCase):
	def date(self, inner: str) -> datetime.date | None:
		return cii_date(parse(f"<r><d>{inner}</d></r>".encode()), "d")

	def test_format_102_or_none(self) -> None:
		self.assertEqual(
			self.date('<s:DateTimeString xmlns:s="urn:s" format="102">20270201</s:DateTimeString>'),
			datetime.date(2027, 2, 1),
		)
		self.assertEqual(self.date("<DateTimeString>2027-01-05</DateTimeString>"), datetime.date(2027, 1, 5))

	def test_another_format_an_invalid_date_and_a_missing_one_are_left_out(self) -> None:
		self.assertIsNone(self.date('<DateTimeString format="610">202701</DateTimeString>'))
		self.assertIsNone(self.date('<DateTimeString format="102">20270230</DateTimeString>'))
		self.assertIsNone(self.date(""))
