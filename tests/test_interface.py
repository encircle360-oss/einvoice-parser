"""The interface: what is refused and why, what is dangerous, and how a format registered in one place is read.
The refusals and the safety cases are those of the readers the library replaces."""

import time
import xml.etree.ElementTree as ET
from decimal import Decimal
from unittest import TestCase, mock

import einvoice_parser
from einvoice_parser import formats
from einvoice_parser.formats import Findings, FormatModule
from einvoice_parser.model import Document, Line, Totals
from einvoice_parser.result import (
	MAX_BYTES,
	MAX_DEPTH,
	MAX_ELEMENTS,
	MAX_LINES,
	FindingCode,
	Reading,
	Reason,
	Refusal,
)
from tests.bounds import measured
from tests.samples import documents as samples

CII_NS = "urn:un:unece:uncefact:data:standard:CrossIndustryInvoice:100"


def refusal(content: object) -> Refusal:
	result = einvoice_parser.read(content)
	assert isinstance(result, Refusal), result
	return result


class RefusalTest(TestCase):
	def test_what_is_no_xml(self) -> None:
		for content in (b"", b"plain text", b"<unclosed>", b"\xff\xfe\x00", b"<a>&undefined;</a>", b"hello"):
			with self.subTest(content=content):
				self.assertEqual(refusal(content).reason, Reason.NOT_XML)

	def test_xml_that_is_no_e_invoice_names_its_root(self) -> None:
		for content, root in (
			(b"<root/>", "root"),
			(b"<order><id>1</id></order>", "order"),
			(b'<Invoice xmlns="urn:example:other"/>', "{urn:example:other}Invoice"),
			(
				samples.document(samples.CII_ROOT.replace("CrossIndustryInvoice:100", "Other:100"), ""),
				"{urn:un:unece:uncefact:data:standard:Other:100}CrossIndustryInvoice",
			),
		):
			with self.subTest(root=root):
				self.assertEqual(refusal(content), Refusal(Reason.NOT_AN_EINVOICE, root))

	def test_a_file_above_the_limit_is_not_read(self) -> None:
		self.assertEqual(refusal(b" " * (MAX_BYTES + 1)), Refusal(Reason.TOO_LARGE, f"{MAX_BYTES + 1} bytes"))

	def test_something_that_is_no_bytes(self) -> None:
		for content in ("<a/>", None, 7, memoryview(b"<a/>")):
			with self.subTest(content=content):
				self.assertEqual(refusal(content).reason, Reason.NOT_BYTES)
		self.assertEqual(refusal(None).found, "NoneType")

	def test_a_bytearray_is_read_like_bytes(self) -> None:
		self.assertEqual(refusal(bytearray(b"<root/>")).reason, Reason.NOT_AN_EINVOICE)

	def test_the_error_of_the_parser_is_named(self) -> None:
		self.assertIn("line 1", refusal(b"<a>").found)

	def test_zugferd_1_is_recognised_and_refused_by_name(self) -> None:
		content = (
			b'<rsm:CrossIndustryDocument xmlns:rsm="urn:ferd:CrossIndustryDocument:invoice:1p0">'
			b"<rsm:HeaderExchangedDocument/></rsm:CrossIndustryDocument>"
		)
		found = refusal(content)
		self.assertEqual(found.reason, Reason.UNSUPPORTED_FORMAT)
		self.assertTrue(found.found.startswith("ZUGFeRD 1.0 ({urn:ferd:CrossIndustryDocument:invoice:1p0}"))

	def test_the_reason_codes_are_stable(self) -> None:
		self.assertEqual(
			[reason.value for reason in Reason],
			[
				"not_bytes",
				"too_large",
				"not_xml",
				"doctype",
				"too_deep",
				"not_an_einvoice",
				"unsupported_format",
				"unreadable_pdf",
				"encrypted_pdf",
				"no_embedded_xml",
				"internal_error",
			],
		)
		self.assertEqual(
			[code.value for code in FindingCode],
			[
				"incomplete",
				"unreadable_amount",
				"too_many_lines",
				"reduced_profile",
				"unreadable_date",
				"invalid_country",
			],
		)


ENCODINGS_NOT_READ = (
	"shift_jis",
	"utf-7",
	"euc-jp",
	"big5",
	"gbk",
	"gb18030",
	"cp932",
	"utf-32",
	"utf_16_le",
	"punycode",
	"zlib",
	"rot13",
	"base64",
	"hex",
	"quopri",
	"uu",
	"bz2",
	"x-nonexistent",
	"mbcs",
	"idna",
	"undefined",
)
"""Declared encodings expat cannot read: multi-byte encodings, codecs that are no text encoding, unknown names."""
ENCODINGS_ANSWERED = ("iso-2022-jp", "hz", "cp037", "utf-16-be")
"""Declared encodings whose bytes, here ASCII, may or may not parse; whatever they give, it is an answer."""
ENCODINGS_READ = ("utf-8", "utf-8-sig", "ISO-8859-1", "US-ASCII", "koi8-r", "mac-roman", "windows-1252")


def declared(encoding: str, body: bytes = b"<root/>") -> bytes:
	return f'<?xml version="1.0" encoding="{encoding}"?>'.encode() + body


class EncodingTest(TestCase):
	"""Whatever encoding a document declares, the answer is a reading or a refusal; never an exception."""

	def test_an_encoding_the_parser_cannot_read_is_no_xml(self) -> None:
		for encoding in ENCODINGS_NOT_READ:
			with self.subTest(encoding=encoding):
				self.assertEqual(refusal(declared(encoding)).reason, Reason.NOT_XML)
				self.assertEqual(einvoice_parser.attached_names(declared(encoding)), ())

	def test_an_encoding_the_parser_reads_is_parsed(self) -> None:
		for encoding in ENCODINGS_READ:
			with self.subTest(encoding=encoding):
				self.assertEqual(refusal(declared(encoding)), Refusal(Reason.NOT_AN_EINVOICE, "root"))

	def test_any_declared_encoding_gives_an_answer(self) -> None:
		for encoding in ENCODINGS_ANSWERED:
			with self.subTest(encoding=encoding):
				self.assertIsInstance(einvoice_parser.read(declared(encoding)), Reading | Refusal)

	def test_a_doctype_in_a_single_byte_encoding_is_refused(self) -> None:
		for encoding in ("windows-1252", "koi8-r"):
			with self.subTest(encoding=encoding):
				content = f'<?xml version="1.0" encoding="{encoding}"?><!DOCTYPE d><d/>'.encode(encoding)
				self.assertEqual(refusal(content).reason, Reason.DOCTYPE)


class BackstopTest(TestCase):
	"""What the library does not foresee is a refusal that names it, never an exception and never silence."""

	def test_an_error_inside_the_library_is_a_refusal_of_its_own(self) -> None:
		with mock.patch.object(einvoice_parser._reader, "read_xml", side_effect=RecursionError("deep")):
			self.assertEqual(refusal(b"<root/>"), Refusal(Reason.INTERNAL_ERROR, "RecursionError: deep"))
			self.assertEqual(einvoice_parser.attached_names(b"<root/>"), ())


class SafetyTest(TestCase):
	"""An XML document that declares entities or a DOCTYPE is refused before anything is expanded or fetched."""

	def test_an_entity_expansion_bomb(self) -> None:
		bomb = (
			'<?xml version="1.0"?><!DOCTYPE lolz [<!ENTITY lol "lol"><!ENTITY lol2 "&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;">'
			'<!ENTITY lol3 "&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;">]>'
			f'<rsm:CrossIndustryInvoice xmlns:rsm="{CII_NS}">&lol3;</rsm:CrossIndustryInvoice>'
		)
		self.assertEqual(refusal(bomb.encode()), Refusal(Reason.DOCTYPE, "lolz"))

	def test_an_external_entity(self) -> None:
		hostile = (
			'<?xml version="1.0"?><!DOCTYPE d [<!ENTITY file SYSTEM "file:///etc/hostname">]>'
			f'<rsm:CrossIndustryInvoice xmlns:rsm="{CII_NS}">'
			"<rsm:ExchangedDocument>&file;</rsm:ExchangedDocument></rsm:CrossIndustryInvoice>"
		)
		self.assertEqual(refusal(hostile.encode()).reason, Reason.DOCTYPE)

	def test_an_external_dtd_is_neither_fetched_nor_read(self) -> None:
		hostile = b'<!DOCTYPE d SYSTEM "http://example.com/d.dtd"><d/>'
		self.assertEqual(refusal(hostile).reason, Reason.DOCTYPE)

	def test_a_doctype_in_another_encoding(self) -> None:
		text = '<?xml version="1.0" encoding="UTF-16"?><!DOCTYPE d [<!ENTITY e "x">]><d>&e;</d>'
		self.assertEqual(refusal(text.encode("utf-16")).reason, Reason.DOCTYPE)

	def test_a_doctype_without_entities_is_refused_too(self) -> None:
		self.assertEqual(refusal(b"<!DOCTYPE d><d/>").reason, Reason.DOCTYPE)

	def test_deeply_nested_elements_are_refused(self) -> None:
		deep = b"<a>" * 5000 + b"</a>" * 5000
		self.assertEqual(refusal(deep), Refusal(Reason.TOO_DEEP, f"deeper than {MAX_DEPTH} elements"))

	def test_more_elements_than_the_limit_are_refused(self) -> None:
		allowed = b"<r>" + b"<a/>" * (MAX_ELEMENTS - 1) + b"</r>"
		self.assertEqual(refusal(allowed).reason, Reason.NOT_AN_EINVOICE)
		beyond = b"<r>" + b"<a/>" * MAX_ELEMENTS + b"</r>"
		self.assertEqual(refusal(beyond), Refusal(Reason.TOO_LARGE, f"more than {MAX_ELEMENTS} elements"))

	def test_ten_mebibytes_of_elements_take_bounded_time_and_memory(self) -> None:
		seconds, mebibytes, answer = measured(
			"import einvoice_parser\n"
			"from einvoice_parser import MAX_BYTES\n"
			"result = einvoice_parser.read(b'<r>' + b'<a/>' * ((MAX_BYTES - 7) // 4) + b'</r>')\n"
			"print(result.reason.value)\n"
		)
		self.assertEqual(answer, "too_large")
		self.assertLess(seconds, 10)
		self.assertLess(mebibytes, 400)

	def test_nesting_up_to_the_limit_is_parsed(self) -> None:
		allowed = b"<a>" * MAX_DEPTH + b"</a>" * MAX_DEPTH
		self.assertEqual(refusal(allowed).reason, Reason.NOT_AN_EINVOICE)
		beyond = b"<a>" * (MAX_DEPTH + 1) + b"</a>" * (MAX_DEPTH + 1)
		self.assertEqual(refusal(beyond).reason, Reason.TOO_DEEP)


EXAMPLE_ROOT = "{urn:example:format}Bill"


def _example(root: ET.Element, findings: Findings) -> tuple[Document, str]:
	"""A format module of a third party: it uses ElementTree and the public names of the library only."""

	def text(name: str) -> str:
		return (root.findtext(f"{{urn:example:format}}{name}") or "").strip()

	lines = tuple(Line(position=str(index)) for index in range(int(text("Lines") or 0)))
	gross = findings.number(text("Gross"), "totals.gross")
	return Document(number=text("Number"), lines=lines, totals=Totals(gross=gross)), text("Spec")


EXAMPLE = FormatModule(syntax="example", label="Example", roots=frozenset({EXAMPLE_ROOT}), read=_example)


def bill(*content: str) -> bytes:
	return ('<Bill xmlns="urn:example:format">' + "".join(content) + "</Bill>").encode()


class RegistryTest(TestCase):
	"""A further format is a module registered in one place; the interface reads it and adds the findings every
	format shares."""

	def setUp(self) -> None:
		patcher = mock.patch.object(formats, "REGISTRY", (*formats.REGISTRY, EXAMPLE))
		patcher.start()
		self.addCleanup(patcher.stop)

	def reading(self, content: bytes) -> Reading:
		result = einvoice_parser.read(content)
		assert isinstance(result, Reading), result
		return result

	def test_a_registered_format_is_read(self) -> None:
		reading = self.reading(bill("<Number>B-1</Number><Spec>urn:cen.eu:en16931:2017</Spec>"))
		self.assertEqual(reading.document.number, "B-1")
		self.assertEqual(
			(reading.format.syntax, reading.format.root, reading.format.profile),
			("example", "Bill", "en16931"),
		)
		self.assertEqual((reading.container, reading.attachment, reading.findings), ("xml", "", ()))

	def test_a_document_without_a_number_or_a_gross_amount_is_incomplete(self) -> None:
		reading = self.reading(bill())
		self.assertEqual([finding.code for finding in reading.findings], [FindingCode.INCOMPLETE])
		self.assertTrue(reading.has(FindingCode.INCOMPLETE))
		self.assertFalse(self.reading(bill("<Gross>5</Gross>")).findings)

	def test_an_unreadable_amount_is_a_finding_beside_the_data(self) -> None:
		reading = self.reading(bill("<Number>B-1</Number><Gross>12,50</Gross>"))
		(finding,) = reading.findings
		self.assertEqual(
			(finding.code, finding.where, finding.value), ("unreadable_amount", "totals.gross", "12,50")
		)
		self.assertIsNone(reading.document.totals.gross)

	def test_too_many_lines_are_read_and_a_finding(self) -> None:
		reading = self.reading(bill(f"<Number>B-1</Number><Lines>{MAX_LINES + 1}</Lines>"))
		self.assertEqual(len(reading.document.lines), MAX_LINES + 1)
		self.assertEqual(
			[(finding.code, finding.value) for finding in reading.findings],
			[(FindingCode.TOO_MANY_LINES, str(MAX_LINES + 1))],
		)
		self.assertFalse(self.reading(bill(f"<Number>B-1</Number><Lines>{MAX_LINES}</Lines>")).findings)

	def test_a_reduced_profile_is_a_finding_that_names_it(self) -> None:
		for specification, profile in (
			("urn:factur-x.eu:1p0:minimum", "minimum"),
			("urn:zugferd.de:2p0:basicwl", "basic-wl"),
		):
			with self.subTest(profile=profile):
				reading = self.reading(bill(f"<Number>B-1</Number><Spec>{specification}</Spec>"))
				self.assertEqual(reading.format.profile, profile)
				(finding,) = reading.findings
				self.assertEqual((finding.code, finding.value), (FindingCode.REDUCED_PROFILE, specification))

	def test_a_reading_of_xml_has_skipped_nothing(self) -> None:
		self.assertEqual(self.reading(bill("<Number>B-1</Number>")).skipped, ())

	def test_attached_names_of_what_is_no_e_invoice_are_none(self) -> None:
		for content in (b"not xml", b"<root/>", b"<!DOCTYPE d><d/>", b" " * (MAX_BYTES + 1), None):
			with self.subTest(content=content):
				self.assertEqual(einvoice_parser.attached_names(content), ())
		self.assertEqual(einvoice_parser.attached_names(bill("<Number>B-1</Number>")), ())


class WideDocumentTest(TestCase):
	"""A document with very many children is read in time: each element's children are indexed once."""

	def setUp(self) -> None:
		patcher = mock.patch.object(formats, "REGISTRY", (*formats.REGISTRY, EXAMPLE))
		patcher.start()
		self.addCleanup(patcher.stop)

	def test_the_most_children_a_document_may_have_are_looked_up_quickly(self) -> None:
		content = bill("<Number>B-1</Number>" + "<Other/>" * (MAX_ELEMENTS - 3), "<Gross>5</Gross>")
		started = time.perf_counter()
		result = einvoice_parser.read(content)
		self.assertLess(time.perf_counter() - started, 10)
		assert isinstance(result, Reading)
		self.assertEqual((result.document.number, result.document.totals.gross), ("B-1", Decimal(5)))
