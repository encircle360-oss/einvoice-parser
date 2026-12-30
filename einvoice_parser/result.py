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
MAX_ELEMENTS = 500_000
"""The most XML elements a document may have; an invoice of a thousand lines has well under a tenth of that."""


class Reason(StrEnum):
	"""Why bytes are refused. The values are stable: a consumer may store and compare them."""

	NOT_BYTES = "not_bytes"
	"""The input is not `bytes` or `bytearray`."""
	TOO_LARGE = "too_large"
	"""Larger than MAX_BYTES, or an XML document with more than MAX_ELEMENTS elements."""
	NOT_XML = "not_xml"
	"""No PDF and no well-formed XML, or XML in an encoding the parser cannot read."""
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
	INTERNAL_ERROR = "internal_error"
	"""The library failed on the input in a way it does not foresee; `Refusal.found` names the error. Please report
	it with an invented document that shows it."""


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
	UNREADABLE_DATE = "unreadable_date"
	"""A date that is no valid date, or a CII date in a format other than 102; the value is None in the data."""
	INVALID_COUNTRY = "invalid_country"
	"""A country that is no ISO 3166-1 alpha-2 code; `Address.country` is "" and `country_text` keeps it."""


class Syntax(StrEnum):
	"""The syntax of a document. The values are stable."""

	CII = "cii"
	UBL = "ubl"


class Profile(StrEnum):
	"""The profile a document declares, by its specification identifier. The values are stable."""

	EN16931 = "en16931"
	BASIC = "basic"
	EXTENDED = "extended"
	BASIC_WL = "basic-wl"
	MINIMUM = "minimum"
	XRECHNUNG = "xrechnung"
	XRECHNUNG_EXTENSION = "xrechnung-extension"
	PEPPOL_BIS_BILLING_3 = "peppol-bis-billing-3"
	UNKNOWN = "unknown"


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
	"""What the document is: its ``syntax``, the local name of its ``root``, the ``specification`` identifier it
	declares as written (CII GuidelineSpecifiedDocumentContextParameter, UBL CustomizationID) and the ``profile``
	that identifier names, `Profile.UNKNOWN` for one the library does not know. A format module the library does
	not ship may give a syntax of its own."""

	syntax: Syntax | str
	root: str
	specification: str = ""
	profile: Profile = Profile.UNKNOWN


@dataclass(frozen=True, slots=True)
class Skipped:
	"""An embedded file of a PDF that was tried before the one read and passed over: its ``name``, the ``reason``
	it was not read and what was ``found``. It says nothing about the document read, so it is no finding."""

	name: str
	reason: Reason
	found: str = ""


@dataclass(frozen=True, slots=True)
class Reading:
	"""A read e-invoice: the data, its format, its ``container``, its ``findings`` and, for an XML embedded in a
	PDF, the name of the ``attachment`` it was read from and the embedded files ``skipped`` before it."""

	document: Document
	format: Format
	container: Container = Container.XML
	attachment: str = ""
	findings: tuple[Finding, ...] = ()
	skipped: tuple[Skipped, ...] = ()

	def has(self, code: FindingCode) -> bool:
		return any(finding.code == code for finding in self.findings)


@dataclass(frozen=True, slots=True)
class Refusal:
	"""Bytes that are no readable e-invoice: the ``reason`` and what was ``found`` instead, such as the root of
	the XML, the format recognised or the error of the parser."""

	reason: Reason
	found: str = ""
