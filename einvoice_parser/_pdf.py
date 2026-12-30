"""The XML a PDF carries, as the hybrid formats (ZUGFeRD 2, Factur-X, XRechnung in a PDF) embed it.

The embedded files of the PDF whose names end in ``.xml`` are looked at, the names the hybrid formats use first,
at most MAX_EMBEDDED of them, every file under a repeated name. The first that is an e-invoice is read; when none
is, the refusal of the first one is the answer, since the first is the one the hybrid format declares. A PDF that
only restricts printing or copying has an empty user password and is opened with it; one that needs a password is
refused. Each embedded file is checked against MAX_BYTES on its own, as what a PDF inflates to counts, not what it
weighs."""

import io

from pypdf import PasswordType, PdfReader

from einvoice_parser._xml_reader import read_xml
from einvoice_parser.result import MAX_BYTES, MAX_EMBEDDED, Container, Reading, Reason, Refusal

KNOWN_NAMES = ("factur-x.xml", "zugferd-invoice.xml", "xrechnung.xml", "ubl-invoice.xml")
"""The names the hybrid formats give the XML they embed, in the order they are tried; any other XML file after
them."""


def _rank(name: str) -> int:
	base = name.rsplit("/", 1)[-1].lower()
	return KNOWN_NAMES.index(base) if base in KNOWN_NAMES else len(KNOWN_NAMES)


def is_pdf(content: bytes) -> bool:
	"""Whether bytes are a PDF: the mark of a PDF in their first 1,024 bytes, as PDF readers accept a few bytes
	before it, unless they start as XML does."""
	if content.removeprefix(b"\xef\xbb\xbf").lstrip().startswith(b"<"):
		return False
	return b"%PDF-" in content[:1024]


def read_pdf(content: bytes) -> Reading | Refusal:
	"""The e-invoice embedded in a PDF, or why there is none."""
	try:
		reader = PdfReader(io.BytesIO(content))
		if reader.is_encrypted and reader.decrypt("") == PasswordType.NOT_DECRYPTED:
			return Refusal(Reason.ENCRYPTED_PDF)
		files = reader.attachments
		names = sorted((name for name in files if name.lower().endswith(".xml")), key=_rank)[:MAX_EMBEDDED]
		embedded = [(name, blob) for name in names for blob in files[name]]
		others = sorted(name for name in files if name not in names)
	except Exception as error:  # a damaged file can fail with any error of the PDF library
		return Refusal(Reason.UNREADABLE_PDF, type(error).__name__)
	if not embedded:
		return Refusal(Reason.NO_EMBEDDED_XML, ", ".join(others))
	refusals: list[Refusal] = []
	for name, blob in embedded:
		if len(blob) > MAX_BYTES:
			refusals.append(Refusal(Reason.TOO_LARGE, f"{name}: {len(blob)} bytes"))
			continue
		result = read_xml(blob, Container.PDF, name)
		if isinstance(result, Reading):
			return result
		refusals.append(Refusal(result.reason, f"{name}: {result.found}"))
	return refusals[0]
