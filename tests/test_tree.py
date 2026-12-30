"""Texts, numbers, dates and payment terms as the formats read them, and the time they take on hostile input."""

import datetime
import time
import xml.etree.ElementTree as ET
from decimal import Decimal
from unittest import TestCase

from einvoice_parser._tree import (
	MAX_PLACES,
	all_of,
	attribute,
	block,
	find,
	first,
	iso_date,
	number,
	payment_terms,
	text,
)
from einvoice_parser._xml import parse
from einvoice_parser.formats import Findings
from einvoice_parser.model import Address, DiscountTerm
from einvoice_parser.result import MAX_BYTES, FindingCode


class NumberTest(TestCase):
	def test_a_number_keeps_its_places_and_its_sign(self) -> None:
		for value, expected in (
			("2.500", "2.500"),
			("-5.50", "-5.50"),
			(" 19 ", "19"),
			("+.5", "0.5"),
			("5.", "5"),
		):
			with self.subTest(value=value):
				self.assertEqual(number(value), Decimal(expected))
		self.assertEqual(str(number("2.500")), "2.500")

	def test_only_what_xs_decimal_writes_is_a_number(self) -> None:
		for value in (
			"12,50",
			"abc",
			"NaN",
			"Infinity",
			"-inf",
			"",
			".",
			"-",
			"1 000",
			"1_000.00",
			"1e3",
			"1E+2",
			chr(0xFF11) + chr(0xFF12),
			chr(0x0661) + chr(0x0662),
			"0x10",
		):
			with self.subTest(value=value):
				self.assertIsNone(number(value))

	def test_a_number_with_too_many_places_is_none(self) -> None:
		self.assertIsNotNone(number("1" * MAX_PLACES))
		self.assertIsNotNone(number("0." + "1" * MAX_PLACES))
		self.assertIsNone(number("1" * (MAX_PLACES + 1)))
		self.assertIsNone(number("0." + "1" * (MAX_PLACES + 1)))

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
			("".join(chr(0x0660 + int(digit)) for digit in "20260115"), None),
			("", None),
		):
			with self.subTest(value=value):
				self.assertEqual(iso_date(value), expected)

	def test_a_date_that_is_none_is_a_finding(self) -> None:
		findings = Findings()
		self.assertIsNone(findings.date("", "issue_date"))
		self.assertIsNone(findings.date("20270230", "issue_date"))
		self.assertEqual(findings.date("2027-02-01", "issue_date"), datetime.date(2027, 2, 1))
		self.assertEqual(
			[(item.code, item.where, item.value) for item in findings.items],
			[(FindingCode.UNREADABLE_DATE, "issue_date", "20270230")],
		)


class CiiDateTest(TestCase):
	def date(self, inner: str) -> tuple[datetime.date | None, list[tuple[str, str]]]:
		findings = Findings()
		found = findings.cii_date(parse(f"<r><d>{inner}</d></r>".encode()), "d", where="issue_date")
		return found, [(item.code.value, item.value) for item in findings.items]

	def test_format_102_or_none(self) -> None:
		self.assertEqual(
			self.date('<s:DateTimeString xmlns:s="urn:s" format="102">20270201</s:DateTimeString>'),
			(datetime.date(2027, 2, 1), []),
		)
		self.assertEqual(
			self.date("<DateTimeString>2027-01-05</DateTimeString>"), (datetime.date(2027, 1, 5), [])
		)

	def test_another_format_and_an_invalid_date_are_left_out_as_findings(self) -> None:
		self.assertEqual(
			self.date('<DateTimeString format="610">202701</DateTimeString>'),
			(None, [("unreadable_date", "202701 (format 610)")]),
		)
		self.assertEqual(
			self.date('<DateTimeString format="102">20270230</DateTimeString>'),
			(None, [("unreadable_date", "20270230")]),
		)

	def test_a_missing_or_empty_date_is_no_finding(self) -> None:
		self.assertEqual(self.date(""), (None, []))
		self.assertEqual(self.date('<DateTimeString format="610"> </DateTimeString>'), (None, []))


class CountryTest(TestCase):
	def test_a_country_that_is_no_code_is_a_finding(self) -> None:
		findings = Findings()
		for country in ("DE", "", "Germany"):
			findings.address(Address(country_text=country), "seller.address")
		self.assertEqual(
			[(item.code, item.where, item.value) for item in findings.items],
			[(FindingCode.INVALID_COUNTRY, "seller.address.country", "Germany")],
		)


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

	def test_the_closing_mark_may_be_missing_at_the_end_of_the_line(self) -> None:
		for line in ("#SKONTO#TAGE=14#PROZENT=2.00", "Zahlbar #SKONTO#TAGE=14#PROZENT=2.00 netto"):
			with self.subTest(line=line):
				self.assertEqual(
					payment_terms(line)[1], (DiscountTerm(days=Decimal(14), percent=Decimal("2.00")),)
				)

	def test_a_mark_that_closes_later_on_the_line(self) -> None:
		self.assertEqual(payment_terms("#SKONTO#TAGE=7#x #SKONTO#")[1], (DiscountTerm(days=Decimal(7)),))

	def test_terms_without_a_discount(self) -> None:
		self.assertEqual(payment_terms("Zahlbar sofort"), ("Zahlbar sofort", ()))
		self.assertEqual(payment_terms("#SKONTO#OTHER=1#"), ("", (DiscountTerm(),)))
		self.assertEqual(payment_terms("#SKONTO#OTHER=1"), ("#SKONTO#OTHER=1", ()))
		self.assertEqual(payment_terms("# SKONTO # and #SKONTI#"), ("# SKONTO # and #SKONTI#", ()))

	def test_terms_of_ten_mebibytes_of_marks_take_linear_time(self) -> None:
		for terms in (
			"#SKONTO#" * (MAX_BYTES // 8) + "x",
			("#SKONTO#TAGE=1" * (MAX_BYTES // 14)),
			"#" * MAX_BYTES,
			("#SKONTO#\n" * (MAX_BYTES // 9)),
		):
			with self.subTest(start=terms[:16]):
				started = time.perf_counter()
				payment_terms(terms)
				self.assertLess(time.perf_counter() - started, 10)

	def test_dates_and_numbers_of_ten_mebibytes_take_linear_time(self) -> None:
		for value in ("2026-01-15T" + "9" * MAX_BYTES, "1" * MAX_BYTES + "x", "-" + "1" * MAX_BYTES):
			with self.subTest(start=value[:12]):
				started = time.perf_counter()
				iso_date(value)
				number(value)
				self.assertLess(time.perf_counter() - started, 5)


class TextTest(TestCase):
	def setUp(self) -> None:
		self.root = parse(
			b'<r xmlns:p="urn:example:p"><p:a>  one \t two </p:a><p:b>line  one\n\n  line two  </p:b>'
			b'<p:c format=" 102 ">20270105</p:c><p:a>second</p:a></r>'
		)

	def test_a_text_has_its_whitespace_collapsed_and_a_block_keeps_its_lines(self) -> None:
		self.assertEqual(text(self.root, "a"), "one two")
		self.assertEqual(block(self.root, "b"), "line one\nline two")
		self.assertEqual((text(self.root, "missing"), block(self.root, "missing")), ("", ""))

	def test_children_are_found_by_their_local_name_in_order(self) -> None:
		self.assertEqual([item.text for item in all_of(self.root, "a")], ["  one \t two ", "second"])
		self.assertEqual(all_of(self.root, "a"), all_of(self.root, "a"))

	def test_an_element_built_elsewhere_is_searched_all_the_same(self) -> None:
		built = ET.Element("r")
		ET.SubElement(built, "{urn:example:p}a").text = "one"
		self.assertEqual([text(built, "a"), text(built, "a")], ["one", "one"])

	def test_an_attribute_is_trimmed(self) -> None:
		self.assertEqual(attribute(find(self.root, "c"), "format"), "102")
		self.assertEqual(attribute(find(self.root, "c"), "missing"), "")

	def test_the_first_value_that_is_not_empty(self) -> None:
		self.assertEqual(first(["", "x", "y"]), "x")
		self.assertEqual(first([]), "")
