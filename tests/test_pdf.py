"""The XML a PDF carries: the names of the hybrid formats first, encrypted PDFs, damaged PDFs, several embedded
files and the limits. The cases are those the two readers the library replaces prove."""

import io
import time
from typing import Any
from unittest import TestCase, mock

from pypdf import PdfReader

import einvoice_parser
from einvoice_parser import _pdf as pdf
from einvoice_parser.result import MAX_BYTES, MAX_EMBEDDED, FindingCode, Reading, Reason, Refusal
from tests.bounds import measured
from tests.samples import compact as files
from tests.samples import documents as samples
from tests.samples import handmade
from tests.test_interface import ENCODINGS_NOT_READ, declared


def reading(content: bytes) -> Reading:
	result = einvoice_parser.read(content)
	assert isinstance(result, Reading), result
	return result


def refusal(content: bytes) -> Refusal:
	result = einvoice_parser.read(content)
	assert isinstance(result, Refusal), result
	return result


class EmbeddedTest(TestCase):
	def test_the_xml_embedded_under_each_name_the_hybrid_formats_use(self) -> None:
		for name in (
			"factur-x.xml",
			"zugferd-invoice.xml",
			"ZUGFeRD-invoice.xml",
			"xrechnung.xml",
			"invoice.XML",
		):
			with self.subTest(name=name):
				result = reading(samples.pdf((name, samples.cii())))
				self.assertEqual(
					(result.format.syntax, result.container, result.attachment, result.document.number),
					("cii", "pdf", name, "R-2027-0042"),
				)

	def test_ubl_inside_a_pdf(self) -> None:
		result = reading(samples.pdf(("ubl-invoice.xml", samples.ubl())))
		self.assertEqual((result.format.syntax, result.container), ("ubl", "pdf"))
		self.assertEqual(
			reading(files.with_files(files.pdf(["Rechnung"]), {"invoice.XML": files.ubl()})).format.syntax,
			"ubl",
		)

	def test_the_known_name_is_tried_before_any_other_embedded_xml(self) -> None:
		content = samples.pdf(
			("a-other.xml", samples.cii("OTHER-1")), ("factur-x.xml", samples.cii("HYBRID-1"))
		)
		self.assertEqual(reading(content).document.number, "HYBRID-1")

	def test_the_names_of_the_hybrid_formats_come_first_by_their_base_name(self) -> None:
		content = files.with_files(
			files.pdf(["Rechnung"]),
			{
				"a-other.xml": files.ubl(),
				"dir/XRechnung.xml": files.cii(),
				"zugferd-invoice.xml": files.ubl(),
			},
		)
		self.assertEqual(reading(content).attachment, "zugferd-invoice.xml")
		content = files.with_files(
			files.pdf(["Rechnung"]), {"a-other.xml": files.ubl(), "dir/XRechnung.xml": samples.cii()}
		)
		self.assertEqual(reading(content).attachment, "dir/XRechnung.xml")

	def test_an_embedded_xml_that_is_no_invoice_is_skipped(self) -> None:
		content = samples.pdf(
			("a.xml", b"<other/>"),
			("b.xml", b"not xml"),
			("c.txt", b"text"),
			("d.xml", samples.cii("LATER-1")),
		)
		result = reading(content)
		self.assertEqual((result.document.number, result.attachment), ("LATER-1", "d.xml"))

	def test_an_xml_that_only_the_name_tree_lists_is_found(self) -> None:
		content = files.with_files(files.pdf(["Rechnung"]), {"factur-x.xml": files.cii()})
		root: Any = PdfReader(io.BytesIO(content)).trailer["/Root"]
		self.assertIn("/EmbeddedFiles", root["/Names"])
		self.assertNotIn("/Annots", root["/Pages"]["/Kids"][0].get_object())
		self.assertEqual(reading(content).attachment, "factur-x.xml")

	def test_the_findings_of_the_embedded_xml_stay(self) -> None:
		result = reading(files.with_files(files.pdf(["Rechnung"]), {"factur-x.xml": files.cii()}))
		self.assertEqual([finding.where for finding in result.findings], ["lines[1].quantity"])

	def test_a_few_bytes_before_the_mark_of_the_pdf(self) -> None:
		content = b"\r\n\x00junk" + samples.pdf(("factur-x.xml", samples.cii()))
		self.assertEqual(reading(content).container, "pdf")

	def test_xml_that_mentions_the_mark_of_a_pdf_is_xml(self) -> None:
		content = samples.document(
			samples.CII_ROOT, samples.x("rsm:ExchangedDocument", samples.x("ram:ID", "%PDF-1"))
		)
		self.assertEqual(reading(content).container, "xml")

	def test_attached_names_of_a_pdf_are_none(self) -> None:
		self.assertEqual(
			einvoice_parser.attached_names(samples.pdf(("factur-x.xml", samples.cii(attachment="a.pdf")))), ()
		)


class RefusalTest(TestCase):
	def test_a_pdf_whose_only_xml_is_no_invoice_says_so(self) -> None:
		self.assertEqual(
			refusal(samples.pdf(("a.xml", b"<other/>"))), Refusal(Reason.NOT_AN_EINVOICE, "a.xml: other")
		)
		self.assertEqual(refusal(samples.pdf(("a.xml", b"not xml"))).reason, Reason.NOT_XML)

	def test_the_first_reason_wins_when_no_embedded_xml_reads(self) -> None:
		bad = b'<!DOCTYPE x [<!ENTITY a "b">]>' + files.cii()
		content = files.with_files(files.pdf(["Rechnung"]), {"factur-x.xml": bad, "b.xml": b"<order/>"})
		self.assertEqual(refusal(content).reason, Reason.DOCTYPE)

	def test_a_doctype_inside_an_embedded_xml(self) -> None:
		self.assertEqual(
			refusal(samples.pdf(("factur-x.xml", b'<!DOCTYPE d [<!ENTITY e "x">]><d>&e;</d>'))).reason,
			Reason.DOCTYPE,
		)

	def test_a_pdf_without_embedded_xml(self) -> None:
		self.assertEqual(refusal(samples.pdf()), Refusal(Reason.NO_EMBEDDED_XML, ""))
		self.assertEqual(
			refusal(samples.pdf(("note.txt", b"text"))), Refusal(Reason.NO_EMBEDDED_XML, "note.txt")
		)
		self.assertEqual(refusal(files.pdf(["Rechnung"])).reason, Reason.NO_EMBEDDED_XML)

	def test_a_pdf_that_needs_a_password(self) -> None:
		self.assertEqual(
			refusal(samples.pdf(("factur-x.xml", samples.cii()), password="secret")).reason,
			Reason.ENCRYPTED_PDF,
		)
		locked = files.locked(files.with_files(files.pdf(["x"]), {"factur-x.xml": files.cii()}), "secret")
		self.assertEqual(refusal(locked).reason, Reason.ENCRYPTED_PDF)

	def test_a_pdf_with_a_restricting_password_is_read(self) -> None:
		content = files.restricted(files.with_files(files.pdf(["Rechnung"]), {"factur-x.xml": files.cii()}))
		self.assertEqual(reading(content).document.number, "RE-2026-0042")

	def test_a_file_encrypted_with_an_owner_password_only_is_read(self) -> None:
		content = files.owner_locked(files.with_files(files.pdf(["Rechnung"]), {"factur-x.xml": files.cii()}))
		self.assertEqual(reading(content).document.number, "RE-2026-0042")

	def test_a_damaged_pdf(self) -> None:
		for content in (
			b"%PDF-1.7\nnot a pdf at all",
			b"%PDF-1.4\nnot a document",
			samples.pdf(("factur-x.xml", samples.cii()))[:400],
		):
			with self.subTest(content=content[:20]):
				self.assertEqual(refusal(content).reason, Reason.UNREADABLE_PDF)

	def test_an_embedded_xml_beyond_the_limit_is_not_parsed(self) -> None:
		"""What a PDF inflates to counts, not what it weighs: the embedded file is checked on its own."""
		small = samples.document(
			samples.CII_ROOT, samples.x("rsm:ExchangedDocument", samples.x("ram:ID", "AFTER-1"))
		)
		oversized = b"<a>" + b" " * len(small) + b"</a>"
		with mock.patch.object(pdf, "MAX_BYTES", len(small)):
			after = samples.pdf(("factur-x.xml", oversized), ("z.xml", small))
			self.assertEqual(reading(after).document.number, "AFTER-1")
			self.assertEqual(
				refusal(samples.pdf(("factur-x.xml", oversized))),
				Refusal(Reason.TOO_LARGE, f"factur-x.xml: {len(oversized)} bytes"),
			)

	def test_only_the_first_embedded_files_are_looked_at(self) -> None:
		embedded = [(f"f{index:02d}.xml", b"<other/>") for index in range(MAX_EMBEDDED)]
		self.assertEqual(
			refusal(samples.pdf(*embedded, ("z-invoice.xml", samples.cii()))).reason, Reason.NOT_AN_EINVOICE
		)
		self.assertEqual(
			reading(samples.pdf(*embedded[1:], ("z-invoice.xml", samples.cii()))).attachment, "z-invoice.xml"
		)

	def test_many_other_files_before_the_xml_do_not_hide_it(self) -> None:
		others = [(f"f{index:02d}.txt", b"text") for index in range(MAX_EMBEDDED + 5)]
		self.assertEqual(
			reading(samples.pdf(*others, ("z-invoice.xml", samples.cii()))).attachment, "z-invoice.xml"
		)


class HostilePdfTest(TestCase):
	"""PDFs built to exhaust memory or time: the reader takes the embedded files one at a time in their order,
	refuses a file by its declared size before inflating it, stops inflating at the limit, and tries at most
	MAX_EMBEDDED files."""

	def test_a_bomb_under_the_known_name_is_too_large_and_the_next_file_is_read(self) -> None:
		result = reading(
			handmade.pdf(
				[("factur-x.xml", handmade.bomb(70)), ("z.xml", handmade.stream(handmade.invoice()))]
			)
		)
		self.assertEqual((result.document.number, result.attachment), ("R-1", "z.xml"))
		self.assertEqual(
			[(finding.code, finding.value) for finding in result.findings],
			[(FindingCode.SKIPPED_EMBEDDED_FILE, "factur-x.xml")],
		)

	def test_a_bomb_alone_is_too_large(self) -> None:
		found = refusal(handmade.pdf([("factur-x.xml", handmade.bomb(200))]))
		self.assertEqual(found.reason, Reason.TOO_LARGE)
		self.assertTrue(found.found.startswith("factur-x.xml: "))

	def test_a_declared_size_beyond_the_limit_is_refused_before_inflating(self) -> None:
		declared = handmade.stream(handmade.invoice(), size=MAX_BYTES + 1)
		self.assertEqual(refusal(handmade.pdf([("factur-x.xml", declared)])).reason, Reason.TOO_LARGE)
		honest = handmade.stream(handmade.invoice(), size=len(handmade.invoice()))
		self.assertEqual(reading(handmade.pdf([("factur-x.xml", honest)])).document.number, "R-1")

	def test_a_valid_first_invoice_reads_whatever_follows_it(self) -> None:
		files = [("factur-x.xml", handmade.stream(handmade.invoice(), deflate=1))]
		files += [(f"f{index}.xml", handmade.bomb(70)) for index in range(10)]
		self.assertEqual(reading(handmade.pdf(files)).document.number, "R-1")

	def test_bombs_take_bounded_time_and_memory(self) -> None:
		for listing in (
			"[('factur-x.xml', handmade.bomb(70))] * 10 + [('factur-x.xml', handmade.stream(handmade.invoice()))]",
			"[(f'f{index}.xml', handmade.bomb(70)) for index in range(10)]",
		):
			with self.subTest(listing=listing[:40]):
				seconds, mebibytes, answer = measured(
					"import einvoice_parser\n"
					"from tests.samples import handmade\n"
					f"result = einvoice_parser.read(handmade.pdf({listing}))\n"
					"print(getattr(result, 'reason', 'read'))\n"
				)
				self.assertIn(answer, ("read", "too_large"))
				self.assertLess(seconds, 20)
				self.assertLess(mebibytes, 300)

	def test_only_so_many_files_are_tried_also_under_one_name(self) -> None:
		files = [("factur-x.xml", handmade.stream(b"<order/>"))] * MAX_EMBEDDED
		files.append(("factur-x.xml", handmade.stream(handmade.invoice())))
		self.assertEqual(refusal(handmade.pdf(files)).reason, Reason.NOT_AN_EINVOICE)
		self.assertEqual(reading(handmade.pdf(files[1:])).document.number, "R-1")

	def test_a_chain_of_filters_is_inflated_within_the_limit(self) -> None:
		chained = handmade.stream(handmade.invoice(), deflate=50)
		self.assertEqual(reading(handmade.pdf([("factur-x.xml", chained)])).document.number, "R-1")

	def test_a_file_specification_without_a_stream_is_unreadable(self) -> None:
		found = handmade.objects([("factur-x.xml", handmade.stream(handmade.invoice()))])
		found[11] = b"<< /Type /Filespec /F (factur-x.xml) >>"
		self.assertEqual(refusal(handmade.build(found)).reason, Reason.UNREADABLE_PDF)
		found[3] = b"<< /EmbeddedFiles << /Names [(a.xml) 7] >> >>"
		self.assertEqual(refusal(handmade.build(found)).reason, Reason.NO_EMBEDDED_XML)

	def test_a_filter_the_reader_does_not_inflate_is_unreadable(self) -> None:
		hex_stream = b"<< /Type /EmbeddedFile /Filter /ASCIIHexDecode /Length 4 >>\nstream\n3C61\nendstream"
		self.assertEqual(refusal(handmade.pdf([("factur-x.xml", hex_stream)])).reason, Reason.UNREADABLE_PDF)
		broken = b"<< /Type /EmbeddedFile /Filter /FlateDecode /Length 4 >>\nstream\nnope\nendstream"
		self.assertEqual(refusal(handmade.pdf([("factur-x.xml", broken)])).reason, Reason.UNREADABLE_PDF)

	def test_name_trees_that_loop_or_nest_deep_do_not_hang(self) -> None:
		good = [("factur-x.xml", handmade.stream(handmade.invoice()))]
		cases: dict[str, dict[int, bytes]] = {}
		cycle = handmade.objects(good)
		cycle[3], cycle[4], cycle[5] = (
			b"<< /EmbeddedFiles 4 0 R >>",
			b"<< /Kids [4 0 R 5 0 R] >>",
			b"<< /Names [(factur-x.xml) 11 0 R] >>",
		)
		cases["cycle"] = cycle
		mutual = handmade.objects(good)
		mutual[3], mutual[4], mutual[5] = (
			b"<< /EmbeddedFiles 4 0 R >>",
			b"<< /Kids [5 0 R] >>",
			b"<< /Kids [4 0 R] >>",
		)
		cases["mutual"] = mutual
		deep = handmade.objects(good)
		deep[3] = b"<< /EmbeddedFiles 100 0 R >>"
		for number in range(100, 3100):
			deep[number] = f"<< /Kids [{number + 1} 0 R] >>".encode()
		deep[3100] = b"<< /Names [(factur-x.xml) 11 0 R] >>"
		cases["deep"] = deep
		for name, found in cases.items():
			with self.subTest(tree=name):
				started = time.perf_counter()
				result = einvoice_parser.read(handmade.build(found))
				self.assertLess(time.perf_counter() - started, 5)
				self.assertIsInstance(result, Reading | Refusal)
		self.assertEqual(reading(handmade.build(cycle)).document.number, "R-1")

	def test_an_embedded_file_in_an_encoding_the_parser_cannot_read_is_no_xml(self) -> None:
		for encoding in ENCODINGS_NOT_READ:
			with self.subTest(encoding=encoding):
				embedded = handmade.stream(declared(encoding, handmade.invoice()))
				self.assertEqual(refusal(handmade.pdf([("factur-x.xml", embedded)])).reason, Reason.NOT_XML)

	def test_hostile_payment_terms_in_a_small_pdf_take_linear_time(self) -> None:
		terms = "#SKONTO#" * (MAX_BYTES // 9)
		extra = (
			"<SupplyChainTradeTransaction><ApplicableHeaderTradeSettlement><SpecifiedTradePaymentTerms><Description>"
			+ terms
			+ "</Description></SpecifiedTradePaymentTerms></ApplicableHeaderTradeSettlement></SupplyChainTradeTransaction>"
		)
		content = handmade.pdf([("factur-x.xml", handmade.stream(handmade.invoice(extra=extra), deflate=1))])
		self.assertLess(len(content), 200_000)
		started = time.perf_counter()
		self.assertEqual(reading(content).document.number, "R-1")
		self.assertLess(time.perf_counter() - started, 10)


class SeveralInvoicesTest(TestCase):
	"""Of several e-invoices in one PDF, the first that reads without findings wins; when none is clean, the first
	that reads at all."""

	def test_a_clean_invoice_after_one_with_findings_wins(self) -> None:
		files = [
			("factur-x.xml", handmade.stream(handmade.invoice(""))),
			("z.xml", handmade.stream(handmade.invoice("R-2"))),
		]
		result = reading(handmade.pdf(files))
		self.assertEqual((result.document.number, result.attachment, result.findings), ("R-2", "z.xml", ()))

	def test_without_a_clean_one_the_first_that_reads_wins(self) -> None:
		files = [
			("factur-x.xml", handmade.stream(b"<order/>")),
			("y.xml", handmade.stream(handmade.invoice(""))),
			("z.xml", handmade.stream(handmade.invoice("", extra="<x/>"))),
		]
		result = reading(handmade.pdf(files))
		self.assertEqual(
			(result.attachment, [finding.code for finding in result.findings]),
			("y.xml", [FindingCode.INCOMPLETE]),
		)


class WithoutCryptographyTest(TestCase):
	def test_an_aes_encrypted_pdf_without_cryptography_is_unreadable_and_names_why(self) -> None:
		content = files.owner_locked(files.with_files(files.pdf(["Rechnung"]), {"factur-x.xml": files.cii()}))
		_seconds, _mebibytes, answer = measured(
			"import sys\n"
			"sys.modules['cryptography'] = None\n"
			"import einvoice_parser\n"
			f"result = einvoice_parser.read(bytes.fromhex('{content.hex()}'))\n"
			"print(result.reason.value, result.found)\n"
		)
		self.assertTrue(answer.startswith("unreadable_pdf "), answer)
		self.assertIn("cryptography", answer)
