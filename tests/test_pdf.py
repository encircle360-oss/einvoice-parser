"""The XML a PDF carries: the names of the hybrid formats first, encrypted PDFs, damaged PDFs, several embedded
files and the limits. The cases are those the two readers the library replaces prove."""

import io
from typing import Any
from unittest import TestCase, mock

from pypdf import PdfReader

import einvoice_parser
from einvoice_parser import _pdf as pdf
from einvoice_parser.result import MAX_EMBEDDED, Reading, Reason, Refusal
from tests.samples import compact as files
from tests.samples import documents as samples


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
			files.pdf(["Rechnung"]), {"a-other.xml": files.ubl(), "dir/XRechnung.xml": files.cii()}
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
