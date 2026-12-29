"""What `read` answers: a reading of the document, or a refusal with a stable reason.

A refusal means there is no document to read: the bytes are too large, no XML, dangerous, no e-invoice, a format
that is recognised but not read, or a PDF without a readable e-invoice. A reading may still carry findings: what
keeps the data from being complete. A strict consumer refuses a reading with findings, a tolerant one reads on;
the findings are the same for both."""

from dataclasses import dataclass
from enum import StrEnum

from einvoice_parser.model import Document

MAX_BYTES = 10 * 1024 * 1024
"""The largest input read, and the largest XML embedded in a PDF that is parsed."""
MAX_DEPTH = 256
"""The deepest nesting of XML elements read; an e-invoice of EN 16931 needs about a dozen levels."""
MAX_EMBEDDED = 20
"""How many embedded XML files of a PDF are looked at, the names the hybrid formats use first."""
MAX_LINES = 1000
"""How many lines a document may have before the reading carries the finding `too_many_lines`."""


class Reason(StrEnum):
	"""Why bytes are refused. The values are stable: a consumer may store and compare them."""

	TOO_LARGE = "too_large"
	"""Larger than MAX_BYTES, or not bytes at all."""
	NOT_XML = "not_xml"
	"""No PDF and no well-formed XML."""
	DOCTYPE = "doctype"
	"""An XML document with a DOCTYPE, the only place entities can be declared; it is refused before anything in
	it is read."""
	TOO_DEEP = "too_deep"
	"""XML nested deeper than MAX_DEPTH."""
	NOT_AN_EINVOICE = "not_an_einvoice"
	"""Well-formed XML whose root is no e-invoice the library knows; `Refusal.found` names the root."""
	UNSUPPORTED_FORMAT = "unsupported_format"
	"""An e-invoice of a format the library recognises but does not read; `Refusal.found` names it."""
	UNREADABLE_PDF = "unreadable_pdf"
	"""A PDF that cannot be opened."""
	ENCRYPTED_PDF = "encrypted_pdf"
	"""A PDF that needs a password to be opened."""
	NO_EMBEDDED_XML = "no_embedded_xml"
	"""A PDF that carries no embedded XML file."""


class FindingCode(StrEnum):
	"""What keeps a reading from being complete. The values are stable."""

	INCOMPLETE = "incomplete"
	"""The document has neither a number nor a gross amount."""
	UNREADABLE_AMOUNT = "unreadable_amount"
	"""An amount, quantity or rate that is no finite decimal number; the value is None in the data."""
	TOO_MANY_LINES = "too_many_lines"
	"""More lines than MAX_LINES; all of them are read."""
	REDUCED_PROFILE = "reduced_profile"
	"""A profile below EN 16931 (MINIMUM or BASIC WL), which carries no lines and is no complete invoice."""


class Container(StrEnum):
	XML = "xml"
	PDF = "pdf"


@dataclass(frozen=True, slots=True)
class Finding:
	"""A finding: its ``code``, ``where`` in the data it is (such as ``totals.gross`` or ``lines[2].quantity``),
	and the ``value`` the document gives there."""

	code: FindingCode
	where: str = ""
	value: str = ""


@dataclass(frozen=True, slots=True)
class Format:
	"""What the document is: its ``syntax`` ("cii" or "ubl"), the local name of its ``root``, the
	``specification`` identifier it declares (CII GuidelineSpecifiedDocumentContextParameter, UBL
	CustomizationID) and the ``profile`` the library recognises in it, "" for an unknown one."""

	syntax: str
	root: str
	specification: str = ""
	profile: str = ""


@dataclass(frozen=True, slots=True)
class Reading:
	"""A read e-invoice: the data, its format, its ``container`` and, for an XML embedded in a PDF, the name of
	the ``attachment`` it was read from."""

	document: Document
	format: Format
	container: Container = Container.XML
	attachment: str = ""
	findings: tuple[Finding, ...] = ()

	def has(self, code: FindingCode) -> bool:
		return any(finding.code == code for finding in self.findings)


@dataclass(frozen=True, slots=True)
class Refusal:
	"""Bytes that are no readable e-invoice: the ``reason`` and what was ``found`` instead, such as the root of
	the XML, the format recognised or the error of the parser."""

	reason: Reason
	found: str = ""
