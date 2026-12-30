"""The interface: `read` takes the bytes of a file and answers a `Reading` or a `Refusal`; it never raises and
touches neither the network nor the file system."""

from einvoice_parser._pdf import is_pdf, read_pdf
from einvoice_parser._xml_reader import read_xml
from einvoice_parser.result import MAX_BYTES, Container, Reading, Reason, Refusal


def _read(content: object) -> Reading | Refusal:
	if not isinstance(content, bytes | bytearray):
		return Refusal(Reason.NOT_BYTES, type(content).__name__)
	if len(content) > MAX_BYTES:
		return Refusal(Reason.TOO_LARGE, f"{len(content)} bytes")
	data = bytes(content)
	return read_pdf(data) if is_pdf(data) else read_xml(data)


def read(content: object) -> Reading | Refusal:
	"""The e-invoice of the bytes of a file: an XML document of a format the library reads, or a PDF with one
	embedded; bytes that are no PDF are parsed as XML. Anything that is not
	bytes is refused as `not_bytes`, bytes larger than MAX_BYTES as `too_large`. Whatever goes wrong inside the
	library is a refusal `internal_error` that names the error, never an exception."""
	try:
		return _read(content)
	except Exception as error:  # the promise of the interface: no input makes it raise
		return Refusal(Reason.INTERNAL_ERROR, f"{type(error).__name__}: {error}"[:200])


def attached_names(content: object) -> tuple[str, ...]:
	"""The file names of the additional documents an XML e-invoice says it is sent with (BT-125). Empty for a PDF,
	for an e-invoice that names none, and for whatever `read` refuses; whoever needs to tell these apart asks
	`read`, which gives the refusal and its reason. It never raises, as `read` never does."""
	reading = read(content)
	if isinstance(reading, Refusal) or reading.container != Container.XML:
		return ()
	return reading.document.attached_names
