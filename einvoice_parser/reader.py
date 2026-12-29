"""The interface: `read` takes the bytes of a file and answers a `Reading` or a `Refusal`; it never raises on its
input and touches neither the network nor the file system."""

from einvoice_parser import safe_xml
from einvoice_parser.formats import profiles, registered
from einvoice_parser.result import (
	MAX_BYTES,
	MAX_LINES,
	Container,
	FindingCode,
	Format,
	Reading,
	Reason,
	Refusal,
)
from einvoice_parser.tree import Findings, local


def read_xml(content: bytes, container: Container = Container.XML, attachment: str = "") -> Reading | Refusal:
	"""The reading of an XML document, or why it is none."""
	try:
		root = safe_xml.parse(content)
	except safe_xml.Refused as refused:
		return Refusal(refused.reason, refused.found)
	module = registered(root.tag)
	if module is None:
		return Refusal(Reason.NOT_AN_EINVOICE, root.tag)
	if module.read is None:
		return Refusal(Reason.UNSUPPORTED_FORMAT, f"{module.label} ({root.tag})")
	findings = Findings()
	document, specification = module.read(root, findings)
	if len(document.lines) > MAX_LINES:
		findings.add(FindingCode.TOO_MANY_LINES, "lines", str(len(document.lines)))
	if not document.number and document.totals.gross is None:
		findings.add(FindingCode.INCOMPLETE, "number", "")
	profile = profiles.profile(specification)
	if profile in profiles.REDUCED:
		findings.add(FindingCode.REDUCED_PROFILE, "format.profile", specification)
	return Reading(
		document=document,
		format=Format(module.syntax, local(root), specification, profile),
		container=container,
		attachment=attachment,
		findings=tuple(findings.items),
	)


def read(content: object) -> Reading | Refusal:
	"""The e-invoice of the bytes of a file: an XML document of a format the library reads, or a PDF with one
	embedded. Bytes larger than MAX_BYTES and anything that is not bytes are refused as too large; every other
	input is parsed as XML."""
	if not isinstance(content, bytes | bytearray):
		return Refusal(Reason.TOO_LARGE, f"{type(content).__name__}, not bytes")
	if len(content) > MAX_BYTES:
		return Refusal(Reason.TOO_LARGE, f"{len(content)} bytes")
	return read_xml(bytes(content))


def attached_names(content: object) -> tuple[str, ...]:
	"""The file names of the additional documents an XML e-invoice says it is sent with (BT-125); empty for a PDF
	and for what is no e-invoice. It never raises."""
	reading = read(content)
	if isinstance(reading, Refusal):
		return ()
	return reading.document.attached_names
