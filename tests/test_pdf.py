"""The XML a PDF carries: the names of the hybrid formats first, encrypted PDFs, damaged PDFs, several embedded
files and the limits. The cases are those the two readers the library replaces prove."""

import io
import os
import tempfile
import time
from pathlib import Path
from typing import Any
from unittest import TestCase, mock

from pypdf import PdfReader
from pypdf.errors import LimitReachedError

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
				Refusal(Reason.TOO_LARGE, f"factur-x.xml: decodes beyond {len(small)} bytes"),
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
			[(item.name, item.reason) for item in result.skipped],
			[("factur-x.xml", Reason.TOO_LARGE)],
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
		hex_stream = (
			b"<< /Type /EmbeddedFile /Filter /DCTDecode /Length 4 >>\nstream\n\xff\xd8\xff\xd9\nendstream"
		)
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


class NamesTest(TestCase):
	"""A file is named by its key in the name tree, its /F and its /UF; it is taken when any of them ends in
	``.xml`` and ranked by the best of them."""

	def test_a_file_whose_unicode_name_is_no_xml_is_taken_by_its_other_names(self) -> None:
		found = handmade.objects([("factur-x.xml", handmade.stream(handmade.invoice()))])
		found[11] = b"<< /Type /Filespec /F (factur-x.xml) /UF (Rechnung.pdf) /EF << /F 10 0 R >> >>"
		self.assertEqual(reading(handmade.build(found)).attachment, "factur-x.xml")

	def test_the_key_alone_can_name_it(self) -> None:
		found = handmade.objects([("xrechnung.xml", handmade.stream(handmade.invoice()))])
		found[11] = b"<< /Type /Filespec /F (Anhang.bin) /EF << /F 10 0 R >> >>"
		self.assertEqual(reading(handmade.build(found)).attachment, "xrechnung.xml")

	def test_the_best_of_the_names_ranks_the_file(self) -> None:
		found = handmade.objects(
			[
				("a-other.xml", handmade.stream(handmade.invoice("OTHER"))),
				("b.xml", handmade.stream(handmade.invoice("HYBRID"))),
			]
		)
		found[13] = b"<< /Type /Filespec /F (b.xml) /UF (factur-x.xml) /EF << /F 12 0 R >> >>"
		result = reading(handmade.build(found))
		self.assertEqual((result.document.number, result.attachment), ("HYBRID", "factur-x.xml"))


class FiltersTest(TestCase):
	"""The filters and parameters the PDF library of the former readers decoded are decoded too, within the
	limit."""

	def number(self, stream: bytes) -> str:
		return reading(handmade.pdf([("factur-x.xml", stream)])).document.number

	def test_parameters_that_say_nothing_count_as_none(self) -> None:
		for parms in ("null", "<< >>", "<< /Predictor 1 >>", "[null]"):
			with self.subTest(parms=parms):
				self.assertEqual(
					self.number(handmade.encoded(handmade.invoice(), ["/FlateDecode"], parms)), "R-1"
				)

	def test_a_png_predictor_after_flate(self) -> None:
		columns = 16
		predicted = handmade.png_up(handmade.invoice(), columns)
		stream = handmade.encoded(predicted, ["/FlateDecode"], f"<< /Predictor 12 /Columns {columns} >>")
		self.assertEqual(self.number(stream), "R-1")

	def test_every_png_predictor_type(self) -> None:
		for kinds, colors in (((0, 1, 2, 3, 4), 1), ((4, 3, 1), 2)):
			with self.subTest(kinds=kinds, colors=colors):
				columns = 12
				predicted = handmade.png(handmade.invoice(), columns, kinds, step=colors)
				parms = f"<< /Predictor 15 /Colors {colors} /Columns {columns // colors} >>"
				self.assertEqual(self.number(handmade.encoded(predicted, ["/FlateDecode"], parms)), "R-1")

	def test_ascii_text_that_is_no_hex_or_ascii85_is_unreadable(self) -> None:
		for filters, body in ((["/ASCIIHexDecode"], b"3C6Z>"), (["/ASCII85Decode"], b"v~>")):
			with self.subTest(filters=filters):
				stream = (
					b"<< /Type /EmbeddedFile /Filter "
					+ filters[0].encode()
					+ b" /Length %d >>\nstream\n" % len(body)
					+ body
					+ b"\nendstream"
				)
				self.assertEqual(
					refusal(handmade.pdf([("factur-x.xml", stream)])).reason, Reason.UNREADABLE_PDF
				)

	def test_a_limit_of_the_pdf_library_is_too_large(self) -> None:
		stream = handmade.encoded(handmade.invoice(), ["/LZWDecode"], size=100)
		with mock.patch("pypdf.generic.StreamObject.get_data", side_effect=LimitReachedError("limit")):
			self.assertEqual(refusal(handmade.pdf([("factur-x.xml", stream)])).reason, Reason.TOO_LARGE)

	def test_a_tiff_predictor_after_flate(self) -> None:
		data = handmade.invoice()
		differenced = bytes([data[0]]) + bytes(
			(data[index] - data[index - 1]) % 256 for index in range(1, len(data))
		)
		stream = handmade.encoded(differenced, ["/FlateDecode"], f"<< /Predictor 2 /Columns {len(data)} >>")
		self.assertEqual(self.number(stream), "R-1")

	def test_ascii_hex_and_ascii85_alone_and_chained_with_flate_in_either_order(self) -> None:
		for filters in (
			["/ASCIIHexDecode"],
			["/ASCII85Decode"],
			["/ASCIIHexDecode", "/FlateDecode"],
			["/FlateDecode", "/ASCII85Decode"],
			["/ASCII85Decode", "/FlateDecode", "/ASCIIHexDecode"],
		):
			with self.subTest(filters=filters):
				self.assertEqual(self.number(handmade.encoded(handmade.invoice(), filters)), "R-1")

	def test_an_identity_crypt_filter(self) -> None:
		for parms in ("", "[<< /Name /Identity >> null]"):
			with self.subTest(parms=parms):
				stream = handmade.encoded(handmade.invoice(), ["/Crypt", "/FlateDecode"], parms)
				self.assertEqual(self.number(stream), "R-1")
		named = handmade.encoded(handmade.invoice(), ["/Crypt"], "<< /Name /StdCF >>")
		self.assertEqual(refusal(handmade.pdf([("factur-x.xml", named)])).reason, Reason.UNREADABLE_PDF)

	def test_lzw_is_decoded_when_a_declared_size_within_the_limit_exists(self) -> None:
		data = handmade.invoice()
		self.assertEqual(self.number(handmade.encoded(data, ["/LZWDecode"], size=len(data))), "R-1")
		self.assertEqual(
			refusal(handmade.pdf([("factur-x.xml", handmade.encoded(data, ["/LZWDecode"]))])).reason,
			Reason.UNREADABLE_PDF,
		)
		lying = handmade.encoded(b"<a>" + b" " * MAX_BYTES + b"</a>", ["/RunLengthDecode"], size=100)
		self.assertEqual(refusal(handmade.pdf([("factur-x.xml", lying)])).reason, Reason.TOO_LARGE)
		honest = handmade.encoded(data, ["/RunLengthDecode", "/FlateDecode"], size=len(data))
		self.assertEqual(self.number(honest), "R-1")

	def test_a_hex_bomb_is_bounded_by_the_size_of_the_pdf(self) -> None:
		stream = handmade.encoded(b"<a>" + b" " * MAX_BYTES + b"</a>", ["/ASCIIHexDecode", "/FlateDecode"])
		self.assertEqual(refusal(handmade.pdf([("factur-x.xml", stream)])).reason, Reason.TOO_LARGE)

	def test_a_predictor_bomb_is_bounded(self) -> None:
		predicted = handmade.png_up(b" " * (MAX_BYTES + 100), 1000)
		stream = handmade.encoded(predicted, ["/FlateDecode"], "<< /Predictor 12 /Columns 1000 >>")
		self.assertEqual(refusal(handmade.pdf([("factur-x.xml", stream)])).reason, Reason.TOO_LARGE)

	def test_a_predictor_the_reader_does_not_know_is_unreadable(self) -> None:
		for parms in ("<< /Predictor 12 /Columns 4 /BitsPerComponent 4 >>", "<< /Predictor 3 >>"):
			with self.subTest(parms=parms):
				stream = handmade.encoded(handmade.invoice(), ["/FlateDecode"], parms)
				self.assertEqual(
					refusal(handmade.pdf([("factur-x.xml", stream)])).reason, Reason.UNREADABLE_PDF
				)


class BudgetTest(TestCase):
	"""What is parsed of one PDF is bounded: at most MAX_BYTES of inflated XML in all, and a reading is passed
	over for a later file only when its findings say the data is missing."""

	def test_twenty_large_files_with_findings_take_bounded_time(self) -> None:
		incomplete = (
			f'<CrossIndustryInvoice xmlns="{handmade.CII}">'.encode()
			+ b" " * (MAX_BYTES - 200)
			+ b"</CrossIndustryInvoice>"
		)
		files = [
			(f"f{index:02d}.xml", handmade.stream(incomplete, deflate=1)) for index in range(MAX_EMBEDDED)
		]
		started = time.perf_counter()
		result = reading(handmade.pdf(files))
		self.assertLess(time.perf_counter() - started, 10)
		self.assertEqual(
			(result.attachment, [finding.code for finding in result.findings]),
			("f00.xml", [FindingCode.INCOMPLETE]),
		)

	def test_a_reading_with_findings_about_details_is_taken_at_once(self) -> None:
		dated = handmade.invoice(
			extra="<ExchangedDocument><IssueDateTime><DateTimeString>20270230</DateTimeString></IssueDateTime></ExchangedDocument>"
		)
		files = [
			("factur-x.xml", handmade.stream(dated)),
			("z.xml", handmade.stream(handmade.invoice("R-2"))),
		]
		result = reading(handmade.pdf(files))
		self.assertEqual(result.attachment, "factur-x.xml")

	def test_an_unreadable_amount_makes_the_next_file_worth_trying(self) -> None:
		broken = handmade.invoice(
			extra="<SupplyChainTradeTransaction><ApplicableHeaderTradeSettlement><SpecifiedTradeSettlementHeaderMonetarySummation>"
			"<GrandTotalAmount>12,50</GrandTotalAmount></SpecifiedTradeSettlementHeaderMonetarySummation>"
			"</ApplicableHeaderTradeSettlement></SupplyChainTradeTransaction>"
		)
		files = [
			("factur-x.xml", handmade.stream(broken)),
			("z.xml", handmade.stream(handmade.invoice("R-2"))),
		]
		self.assertEqual(reading(handmade.pdf(files)).attachment, "z.xml")

	def test_a_large_file_that_is_no_invoice_leaves_room_for_the_invoice_after_it(self) -> None:
		other = b"<report>" + b"<row>x</row>" * ((MAX_BYTES - 2_000_000) // 12) + b"</report>"
		invoice = handmade.invoice(extra="<!--" + "x" * 3_000_000 + "-->")
		files = [
			("attachments/report.xml", handmade.stream(other, deflate=1)),
			("invoice.xml", handmade.stream(invoice, deflate=1)),
		]
		self.assertEqual(reading(handmade.pdf(files)).attachment, "invoice.xml")

	def test_a_large_incomplete_invoice_leaves_room_for_a_readable_one_after_it(self) -> None:
		incomplete = handmade.invoice("", extra="<!--" + "x" * 8_000_000 + "-->")
		invoice = handmade.invoice("R-2", extra="<!--" + "x" * 3_000_000 + "-->")
		files = [
			("factur-x.xml", handmade.stream(incomplete, deflate=1)),
			("xrechnung.xml", handmade.stream(invoice, deflate=1)),
		]
		result = reading(handmade.pdf(files))
		self.assertEqual((result.attachment, result.findings), ("xrechnung.xml", ()))

	def test_a_file_that_no_longer_fits_is_passed_over_for_a_smaller_one(self) -> None:
		incomplete = handmade.invoice("", extra="<!--" + "x" * (MAX_BYTES - 1000) + "-->")
		files = [(f"f{index}.xml", handmade.stream(incomplete, deflate=1)) for index in range(3)]
		files.append(("z.xml", handmade.stream(handmade.invoice("R-9"))))
		result = reading(handmade.pdf(files))
		self.assertEqual((result.document.number, result.attachment), ("R-9", "z.xml"))
		self.assertEqual([item.name for item in result.skipped], ["f2.xml"])


def predicted(
	columns: object, colors: object = 1, predictor: int = 12, size: int = 1000, bits: int = 8
) -> bytes:
	"""A PDF whose embedded file is ``size`` bytes of 2 deflated, with predictor parameters as given."""
	parms = f"<< /Predictor {predictor} /Colors {colors} /Columns {columns} /BitsPerComponent {bits} >>"
	return handmade.pdf([("factur-x.xml", handmade.encoded(b"\x02" * size, ["/FlateDecode"], parms))])


class DecoderBoundsTest(TestCase):
	"""Parameters and encodings that would make a decoder loop or allocate beyond the data are refused before the
	decoder runs, and every decoding of one PDF counts against what it may decode."""

	def test_row_widths_that_do_not_fit_the_data_are_refused_at_once(self) -> None:
		for columns, colors, predictor in (
			(2**31, 1, 12),
			(1, 2**31, 12),
			(10**9, 1, 12),
			(10**8, 1, 12),
			(2**40, 1, 2),
			(600, 2, 12),
			(1000, 1, 12),
			(0, 1, 12),
			(-5, 1, 12),
			("2.5", 1, 12),
			("/X", 1, 12),
		):
			with self.subTest(columns=columns, colors=colors):
				started = time.perf_counter()
				found = refusal(predicted(columns, colors, predictor))
				self.assertLess(time.perf_counter() - started, 1)
				self.assertEqual(found.reason, Reason.UNREADABLE_PDF)

	def test_a_huge_row_width_takes_no_memory(self) -> None:
		_seconds, mebibytes, answer = measured(
			"import einvoice_parser\n"
			"from tests.test_pdf import predicted\n"
			"print(einvoice_parser.read(predicted(2**31)).reason.value)\n"
		)
		self.assertEqual(answer, "unreadable_pdf")
		self.assertLess(mebibytes, 150)

	def test_a_png_row_type_outside_the_five_is_unreadable(self) -> None:
		stream = handmade.encoded(b"\x07" + b"A" * 16, ["/FlateDecode"], "<< /Predictor 12 /Columns 16 >>")
		self.assertEqual(refusal(handmade.pdf([("factur-x.xml", stream)])).reason, Reason.UNREADABLE_PDF)

	def test_sixteen_bits_per_component_and_a_short_last_row(self) -> None:
		data = handmade.invoice()
		for columns, bits in ((8, 16), (16, 8)):
			with self.subTest(bits=bits):
				encoded = handmade.png(data, columns * bits // 8, (4, 1, 2), step=bits // 8)
				parms = f"<< /Predictor 15 /Columns {columns} /BitsPerComponent {bits} >>"
				stream = handmade.encoded(encoded, ["/FlateDecode"], parms)
				self.assertEqual(reading(handmade.pdf([("factur-x.xml", stream)])).document.number, "R-1")
		rows = handmade.png(data + b"\n", 16)
		short = rows[: -(16 - (len(data) + 1) % 16)] if (len(data) + 1) % 16 else rows
		stream = handmade.encoded(short, ["/FlateDecode"], "<< /Predictor 12 /Columns 16 >>")
		self.assertEqual(reading(handmade.pdf([("factur-x.xml", stream)])).document.number, "R-1")

	def test_twenty_hostile_files_take_bounded_time_and_memory(self) -> None:
		cases = {
			"png": "rows = (b'\\x04' + b'\\0' * 1024) * (MAX_BYTES // 1024 - 1)\n"
			"stream = handmade.encoded(rows, ['/FlateDecode'], '<< /Predictor 12 /Columns 1024 >>')\n",
			"tiff": "stream = handmade.encoded(b'\\0' * (MAX_BYTES - 10), ['/FlateDecode'], '<< /Predictor 2 /Columns 1024 >>')\n",
			"ascii85": "body = zlib.compress(b'z' * (MAX_BYTES - 1000) + b'~>', 9)\n"
			"stream = b'<< /Type /EmbeddedFile /Filter [/FlateDecode /ASCII85Decode] /Length %d >>\\nstream\\n%s\\nendstream' % (len(body), body)\n",
			"hex": "body = zlib.compress(b'30' * (MAX_BYTES // 2 - 1000) + b'>', 9)\n"
			"stream = b'<< /Type /EmbeddedFile /Filter [/FlateDecode /ASCIIHexDecode] /Length %d >>\\nstream\\n%s\\nendstream' % (len(body), body)\n",
			"flate": "stream = handmade.bomb(11)\n",
			"run length": "stream = handmade.encoded(b' ' * (MAX_BYTES + 10), ['/RunLengthDecode'])\n",
		}
		for label, build in cases.items():
			with self.subTest(case=label):
				seconds, mebibytes, answer = measured(
					"import zlib\n"
					"import einvoice_parser\n"
					"from einvoice_parser import MAX_BYTES\n"
					"from tests.samples import handmade\n"
					+ build
					+ "result = einvoice_parser.read(handmade.pdf([(f'f{index:02d}.xml', stream) for index in range(20)]))\n"
					"print(getattr(result, 'reason', 'read'))\n"
				)
				self.assertNotEqual(answer, "read")
				self.assertLess(seconds, 20)
				self.assertLess(mebibytes, 400)

	def test_ten_mebibytes_of_ascii85_zeros_are_refused_before_decoding(self) -> None:
		_seconds, mebibytes, answer = measured(
			"import einvoice_parser\n"
			"from einvoice_parser import MAX_BYTES\n"
			"from tests.samples import handmade\n"
			"body = b'z' * (MAX_BYTES - 1000) + b'~>'\n"
			"stream = b'<< /Type /EmbeddedFile /Filter /ASCII85Decode /Length %d >>\\nstream\\n%s\\nendstream' % (len(body), body)\n"
			"print(einvoice_parser.read(handmade.pdf([('factur-x.xml', stream)])).reason.value)\n"
		)
		self.assertEqual(answer, "too_large")
		self.assertLess(mebibytes, 200)

	def test_ascii85_zeros_beyond_the_limit_are_refused_by_their_count(self) -> None:
		body = b"z" * (MAX_BYTES // 4 + 1) + b"~>"
		stream = b"<< /Type /EmbeddedFile /Filter /ASCII85Decode /Length %d >>\nstream\n%s\nendstream" % (
			len(body),
			body,
		)
		with mock.patch("base64.a85decode", side_effect=AssertionError("decoded")):
			self.assertEqual(refusal(handmade.pdf([("factur-x.xml", stream)])).reason, Reason.TOO_LARGE)

	def test_run_length_is_decoded_here_and_bounded(self) -> None:
		data = handmade.invoice()
		self.assertEqual(
			reading(
				handmade.pdf([("factur-x.xml", handmade.encoded(data, ["/RunLengthDecode"]))])
			).document.number,
			"R-1",
		)
		bomb = handmade.encoded(b" " * (MAX_BYTES + 200), ["/RunLengthDecode"])
		self.assertEqual(refusal(handmade.pdf([("factur-x.xml", bomb)])).reason, Reason.TOO_LARGE)


class NoProgramTest(TestCase):
	"""Only decoders written in Python run: an image filter is refused without being handed to the PDF library, so
	that no program is started and no file is written."""

	def test_jbig2_starts_no_program_even_when_one_is_on_the_path(self) -> None:
		with tempfile.TemporaryDirectory() as folder:
			marker = Path(folder) / "started"
			program = Path(folder) / "jbig2dec"
			program.write_text(f"#!/bin/sh\ntouch {marker}\n")
			program.chmod(0o755)
			stream = handmade.encoded(b"\x97JB2\r\n\x1a\n" + b"x" * 50, [], size=10).replace(
				b"/Type /EmbeddedFile ", b"/Type /EmbeddedFile /Filter /JBIG2Decode "
			)
			with (
				mock.patch.dict(os.environ, {"PATH": f"{folder}:{os.environ.get('PATH', '')}"}),
				mock.patch("subprocess.Popen", side_effect=AssertionError("a program was started")),
				mock.patch("tempfile.NamedTemporaryFile", side_effect=AssertionError("a file was written")),
			):
				found = refusal(handmade.pdf([("factur-x.xml", stream)]))
			self.assertFalse(marker.exists())
		self.assertEqual(found.reason, Reason.UNREADABLE_PDF)
		self.assertIn("/JBIG2Decode", found.found)

	def test_the_image_filters_are_refused_without_the_pdf_library(self) -> None:
		for name in ("/DCTDecode", "/JPXDecode", "/CCITTFaxDecode", "/JBIG2Decode", "/DCT"):
			with self.subTest(filter=name):
				stream = handmade.encoded(b"\xff\xd8" + b"x" * 20, [], size=10).replace(
					b"/Type /EmbeddedFile ", b"/Type /EmbeddedFile /Filter " + name.encode() + b" "
				)
				with mock.patch("pypdf.generic.StreamObject.get_data", side_effect=AssertionError("decoded")):
					found = refusal(handmade.pdf([("factur-x.xml", stream)]))
				self.assertEqual((found.reason, name in found.found), (Reason.UNREADABLE_PDF, True))


def packed_png(
	data: bytes, columns: int, colors: int, bits: int, kinds: tuple[int, ...]
) -> tuple[bytes, int]:
	"""``data`` as rows of ``columns`` pixels of ``colors`` components of ``bits`` bits, packed into bytes as PNG
	does, with the PNG row types applied in turn; and the number of bytes of a row."""
	width = (columns * colors * bits + 7) // 8
	return handmade.png(data, width, kinds, step=max(1, colors * bits // 8)), width


class PredictorParameterTest(TestCase):
	"""Predictor parameters given as references to other objects, and PNG predictors for fewer than 8 bits per
	component."""

	def test_parameters_given_as_references_are_resolved(self) -> None:
		columns = 16
		predicted = handmade.png(handmade.invoice(), columns)
		found = handmade.objects(
			[
				(
					"factur-x.xml",
					handmade.encoded(predicted, ["/FlateDecode"], "<< /Predictor 98 0 R /Columns 99 0 R >>"),
				)
			]
		)
		found[98], found[99] = b"12", str(columns).encode()
		self.assertEqual(reading(handmade.build(found)).document.number, "R-1")
		found[99] = b"(sixteen)"
		self.assertEqual(refusal(handmade.build(found)).reason, Reason.UNREADABLE_PDF)

	def test_png_rows_of_fewer_than_8_bits_per_component_as_the_pdf_library_decodes_them(self) -> None:
		data = handmade.invoice()
		for bits, colors, columns, kinds in (
			(4, 2, 30, (0, 1, 2, 3, 4)),
			(2, 4, 30, (4, 3, 2, 1)),
			(1, 8, 30, (1, 4)),
			(4, 1, 40, (0, 2)),
			(1, 1, 64, (2, 0)),
			(2, 1, 48, (0,)),
		):
			with self.subTest(bits=bits, colors=colors):
				predicted, width = packed_png(data, columns, colors, bits, kinds)
				parms = f"<< /Predictor 15 /Colors {colors} /BitsPerComponent {bits} /Columns {columns} >>"
				content = handmade.pdf(
					[("factur-x.xml", handmade.encoded(predicted, ["/FlateDecode"], parms))]
				)
				library = PdfReader(io.BytesIO(content)).attachments["factur-x.xml"][0]
				ours = pdf._content(pdf._files(PdfReader(io.BytesIO(content)))[0][2])
				self.assertEqual(ours, library)
				self.assertEqual(ours[: len(data)], data)

	def test_a_png_row_of_fewer_bits_is_bounded_like_the_others(self) -> None:
		for columns in (2**31, 10**9):
			with self.subTest(columns=columns):
				started = time.perf_counter()
				self.assertEqual(refusal(predicted(columns, bits=1)).reason, Reason.UNREADABLE_PDF)
				self.assertLess(time.perf_counter() - started, 1)

	def test_the_tiff_predictor_takes_8_bits_per_component_only(self) -> None:
		for bits in (1, 2, 4, 16):
			with self.subTest(bits=bits):
				self.assertEqual(refusal(predicted(8, predictor=2, bits=bits)).reason, Reason.UNREADABLE_PDF)

	def test_bits_per_component_the_predictors_do_not_know(self) -> None:
		for bits in (3, 5, 32):
			with self.subTest(bits=bits):
				self.assertEqual(refusal(predicted(8, bits=bits)).reason, Reason.UNREADABLE_PDF)
