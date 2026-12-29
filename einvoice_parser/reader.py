"""The interface: `read` takes the bytes of a file and answers a `Reading` or a `Refusal`; it never raises on its
input and touches neither the network nor the file system."""

from einvoice_parser.pdf import is_pdf, read_pdf
from einvoice_parser.result import MAX_BYTES, Container, Reading, Reason, Refusal
from einvoice_parser.xml_reader import read_xml


def read(content: object) -> Reading | Refusal:
	"""The e-invoice of the bytes of a file: an XML document of a format the library reads, or a PDF with one
	embedded. Bytes larger than MAX_BYTES and anything that is not bytes are refused as too large; bytes that are
	no PDF are parsed as XML."""
	if not isinstance(content, bytes | bytearray):
		return Refusal(Reason.TOO_LARGE, f"{type(content).__name__}, not bytes")
	if len(content) > MAX_BYTES:
		return Refusal(Reason.TOO_LARGE, f"{len(content)} bytes")
	data = bytes(content)
	return read_pdf(data) if is_pdf(data) else read_xml(data)


def attached_names(content: object) -> tuple[str, ...]:
	"""The file names of the additional documents an XML e-invoice says it is sent with (BT-125); empty for a PDF
	and for what is no e-invoice. It never raises."""
	reading = read(content)
	if isinstance(reading, Refusal) or reading.container != Container.XML:
		return ()
	return reading.document.attached_names
