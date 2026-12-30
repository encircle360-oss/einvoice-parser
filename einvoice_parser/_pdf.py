"""The XML a PDF carries, as the hybrid formats (ZUGFeRD 2, Factur-X, XRechnung in a PDF) embed it.

The name tree of the embedded files is walked by hand, with a bound on its depth and size and without visiting a
node twice. A file is named by its key in the tree, its /F and its /UF; it is taken when one of them ends in
``.xml``, ranked by the best of them, the names the hybrid formats use first, at most MAX_EMBEDDED files in all,
also under one repeated name.

The files are decoded one at a time, here and never beyond MAX_BYTES: FlateDecode, RunLengthDecode,
ASCIIHexDecode, ASCII85Decode, the PNG and TIFF predictors and an identity Crypt filter. A file whose declared size
is beyond the limit is refused without being decoded, and the size every step will produce is bounded before the
step runs. LZWDecode is left to the pure-Python decoder of the PDF library, and only when the file declares a size
within the limit; every other filter, such as the image filters, is refused, so that no decoder runs that could
start a program or write a file. All decoding of one PDF, also of files that fail, is bounded by
MAX_DECODED_PER_PDF, and the XML parsed of one PDF by MAX_PARSED_PER_PDF; a file that no longer fits is passed over
for later, smaller ones.

The first file that reads without findings is the answer, and so is the first whose findings concern details; a
reading whose data is missing (no number and no gross amount, an unreadable amount) is kept while later files are
tried, and is the answer when none reads better. When none reads, the refusal of the first one is the answer, since
the first is the one the hybrid format declares.

A PDF that only restricts printing or copying has an empty user password and is opened with it; one that needs a
password is refused."""

import base64
import binascii
import dataclasses
import io
import zlib
from collections.abc import Iterator

from pypdf import PasswordType, PdfReader
from pypdf.errors import LimitReachedError
from pypdf.generic import ArrayObject, DictionaryObject, PdfObject, StreamObject

from einvoice_parser._xml_reader import read_xml
from einvoice_parser.result import (
	MAX_BYTES,
	MAX_EMBEDDED,
	Container,
	FindingCode,
	Reading,
	Reason,
	Refusal,
	Skipped,
)

KNOWN_NAMES = ("factur-x.xml", "zugferd-invoice.xml", "xrechnung.xml", "ubl-invoice.xml")
"""The names the hybrid formats give the XML they embed, in the order they are tried; any other XML file after
them."""
MAX_TREE_DEPTH = 32
MAX_TREE_NODES = 10_000
"""How deep and how large the name tree of the embedded files may be before the rest of it is left unread."""
MAX_DECODED_PER_PDF = 4 * MAX_BYTES
"""The most bytes all decoding steps of one PDF may produce, over all its files, whatever their outcome."""
MAX_PARSED_PER_PDF = 2 * MAX_BYTES
"""The most bytes of XML parsed of one PDF: room for a large file that is no e-invoice, or one whose data is
missing, and an e-invoice after it."""
_FLATE = ("/FlateDecode", "/Fl")
_RUN_LENGTH = ("/RunLengthDecode", "/RL")
_LZW = ("/LZWDecode", "/LZW")
_HEX = ("/ASCIIHexDecode", "/AHx")
_A85 = ("/ASCII85Decode", "/A85")
_CRYPT = "/Crypt"
_PNG = range(10, 16)
_TIFF = 2
_PNG_BITS = (1, 2, 4, 8, 16)
_WORTH_ANOTHER_FILE = frozenset({FindingCode.INCOMPLETE, FindingCode.UNREADABLE_AMOUNT})
"""The findings that say the data of a reading is missing, so that a later embedded file is worth trying."""


class _TooLarge(Exception):
	pass


class _Unreadable(Exception):
	pass


def _rank(name: str) -> int:
	base = name.rsplit("/", 1)[-1].lower()
	return KNOWN_NAMES.index(base) if base in KNOWN_NAMES else len(KNOWN_NAMES)


def is_pdf(content: bytes) -> bool:
	"""Whether bytes are a PDF: the mark of a PDF in their first 1,024 bytes, as PDF readers accept a few bytes
	before it, unless they start as XML does."""
	if content.removeprefix(b"\xef\xbb\xbf").lstrip().startswith(b"<"):
		return False
	return b"%PDF-" in content[:1024]


def _resolved(value: object) -> object:
	return value.get_object() if isinstance(value, PdfObject) else value


def _entries(tree: object) -> Iterator[tuple[str, object]]:
	"""The (name, file specification) pairs of a name tree, each node visited once."""
	seen: set[int] = set()
	stack: list[tuple[object, int]] = [(tree, 0)]
	while stack and len(seen) < MAX_TREE_NODES:
		node, depth = stack.pop()
		node = _resolved(node)
		if not isinstance(node, DictionaryObject) or id(node) in seen or depth > MAX_TREE_DEPTH:
			continue
		seen.add(id(node))
		names = _resolved(node.get("/Names"))
		if isinstance(names, ArrayObject):
			for index in range(0, len(names) - 1, 2):
				yield str(_resolved(names[index])), names[index + 1]
		kids = _resolved(node.get("/Kids"))
		if isinstance(kids, ArrayObject):
			stack.extend((kid, depth + 1) for kid in reversed(kids))


def _files(reader: PdfReader) -> list[tuple[str, int, object]]:
	"""The embedded XML files of a PDF as (name, rank, file specification), in rank order: the name is the best
	ranked of its key, /F and /UF that ends in ``.xml``."""
	root = _resolved(reader.trailer.get("/Root"))
	names = _resolved(root.get("/Names")) if isinstance(root, DictionaryObject) else None
	tree = names.get("/EmbeddedFiles") if isinstance(names, DictionaryObject) else None
	found: list[tuple[str, int, object]] = []
	for key, value in _entries(tree):
		specification = _resolved(value)
		if not isinstance(specification, DictionaryObject):
			continue
		candidates = [
			key,
			*(str(_resolved(specification.get(field))) for field in ("/F", "/UF") if field in specification),
		]
		xml = sorted((name for name in candidates if name.lower().endswith(".xml")), key=_rank)
		if xml:
			found.append((xml[0], _rank(xml[0]), specification))
	return sorted(found, key=lambda item: item[1])


def _names(reader: PdfReader) -> list[str]:
	root = _resolved(reader.trailer.get("/Root"))
	names = _resolved(root.get("/Names")) if isinstance(root, DictionaryObject) else None
	tree = names.get("/EmbeddedFiles") if isinstance(names, DictionaryObject) else None
	return sorted(key for key, _value in _entries(tree))


def _listed(value: object) -> list[object]:
	value = _resolved(value)
	if value is None:
		return []
	return [_resolved(item) for item in value] if isinstance(value, ArrayObject) else [value]


def _steps(stream: StreamObject) -> list[tuple[str, DictionaryObject | None]]:
	"""The filters of a stream with their parameters; null or empty parameters and predictor 1 count as none."""
	filters = [str(item) for item in _listed(stream.get("/Filter"))]
	given = _listed(stream.get("/DecodeParms"))
	steps = []
	for index, name in enumerate(filters):
		parms = given[index] if index < len(given) else None
		if (
			not isinstance(parms, DictionaryObject)
			or not parms
			or (name != _CRYPT and _resolved(parms.get("/Predictor", 1)) == 1)
		):
			parms = None
		steps.append((name, parms))
	return steps


class _Budget:
	"""What one PDF may still decode: every step charges what it produces, whatever becomes of the file."""

	def __init__(self) -> None:
		self.decoded = MAX_DECODED_PER_PDF

	def allowed(self) -> int:
		"""The most bytes the next step may produce: the limit of a file, and what the PDF has left."""
		return min(MAX_BYTES, self.decoded)

	def charge(self, size: int) -> None:
		self.decoded -= size
		if size > MAX_BYTES:
			raise _TooLarge(f"decodes beyond {MAX_BYTES} bytes")
		if self.decoded < 0:
			raise _TooLarge(f"the decoding of this PDF reaches {MAX_DECODED_PER_PDF} bytes")

	def bound(self, size: int) -> None:
		"""Refuses a step before it runs when it would produce more than allowed."""
		if size > self.allowed():
			self.charge(self.allowed() + 1)


def _inflated(data: bytes, budget: _Budget) -> bytes:
	inflater = zlib.decompressobj()
	try:
		found = inflater.decompress(data, budget.allowed() + 1)
	except zlib.error as error:
		raise _Unreadable(str(error)) from None
	budget.charge(len(found))
	return found


def _run_length(data: bytes, budget: _Budget) -> bytes:
	"""RunLengthDecode: a length byte below 128 copies that many bytes and one more, one above 128 repeats the next
	byte 257 minus it times, 128 ends the data; the output is bounded while it grows."""
	out = bytearray()
	allowed = budget.allowed()
	index = 0
	while index < len(data) and data[index] != 128:
		length = data[index]
		if length < 128:
			out += data[index + 1 : index + 2 + length]
			index += 2 + length
		else:
			out += data[index + 1 : index + 2] * (257 - length)
			index += 2
		if len(out) > allowed:
			break
	budget.charge(len(out))
	return bytes(out)


def _hex(data: bytes, budget: _Budget) -> bytes:
	text = b"".join(data.split()).split(b">", 1)[0]
	budget.bound((len(text) + 1) // 2)
	try:
		found = binascii.unhexlify(text + b"0" * (len(text) % 2))
	except binascii.Error as error:
		raise _Unreadable(str(error)) from None
	budget.charge(len(found))
	return found


def _ascii85(data: bytes, budget: _Budget) -> bytes:
	text = b"".join(data.split())
	text = text.removeprefix(b"<~").split(b"~>", 1)[0]
	zeros = text.count(b"z")
	budget.bound(4 * zeros + (len(text) - zeros) * 4 // 5 + 4)
	try:
		found = base64.a85decode(text)
	except ValueError as error:
		raise _Unreadable(str(error)) from None
	budget.charge(len(found))
	return found


def _parameter(parms: DictionaryObject, name: str, default: int) -> int:
	"""A predictor parameter, also one given as a reference to another object: a positive integer."""
	value = _resolved(parms.get(name, default))
	if not isinstance(value, int) or isinstance(value, bool) or value < 1:
		raise _Unreadable(f"{name} {value}")
	return value


def _predicted(data: bytes, parms: DictionaryObject | None, budget: _Budget) -> bytes:
	"""The data with the PNG or TIFF predictor of its parameters undone: PNG for 1, 2, 4, 8 or 16 bits per
	component, TIFF for 8. The TIFF predictor for other depths works on single components, not on bytes, and is not
	decoded. The parameters are checked against the data before anything is decoded, so that a declared row width
	cannot make the work larger than the data."""
	if parms is None:
		return data
	predictor = _parameter(parms, "/Predictor", 1)
	colors = _parameter(parms, "/Colors", 1)
	bits = _parameter(parms, "/BitsPerComponent", 8)
	columns = _parameter(parms, "/Columns", 1)
	if predictor != _TIFF and predictor not in _PNG:
		raise _Unreadable(f"predictor {predictor}")
	if bits not in _PNG_BITS or (predictor == _TIFF and bits != 8):
		raise _Unreadable(f"predictor {predictor} with {bits} bits per component")
	width = (columns * colors * bits + 7) // 8
	if width + (predictor != _TIFF) > len(data):
		raise _Unreadable(f"a row of {width} bytes does not fit {len(data)} bytes")
	budget.charge(len(data))
	if predictor == _TIFF:
		return _tiff(data, width, colors)
	# The bytes of a pixel, and one for a pixel of less than a byte, as the PDF library counts them.
	return _png(data, width, max(1, width // columns))


def _tiff(data: bytes, width: int, colors: int) -> bytes:
	out = bytearray(data)
	for row in range(0, len(out), width):
		for index in range(row + colors, min(row + width, len(out))):
			out[index] = (out[index] + out[index - colors]) & 0xFF
	return bytes(out)


def _added(first: bytes, second: bytes) -> bytes:
	"""The bytes of two rows added one by one modulo 256, at once on the whole row."""
	size = len(first)
	high = int.from_bytes(b"\x80" * size, "big")
	low = int.from_bytes(b"\x7f" * size, "big")
	a, b = int.from_bytes(first, "big"), int.from_bytes(second, "big")
	return (((a & low) + (b & low)) ^ ((a ^ b) & high)).to_bytes(size, "big")


def _png(data: bytes, width: int, step: int) -> bytes:
	"""PNG rows of one type byte and up to ``width`` bytes; the last row may be shorter. The rows of type None and
	Up cost one operation on the whole row, the others one per byte."""
	out = bytearray()
	previous = bytes(width)
	for start in range(0, len(data), width + 1):
		kind = data[start]
		raw = data[start + 1 : start + 1 + width]
		above = previous[: len(raw)]
		if kind == 0:
			row = bytes(raw)
		elif kind == 2:
			row = _added(raw, above) if raw else b""
		elif kind in (1, 3, 4):
			row = _sequential(kind, bytearray(raw), above, step)
		else:
			raise _Unreadable(f"png row type {kind}")
		out += row
		previous = row + previous[len(row) :]
	return bytes(out)


def _sequential(kind: int, row: bytearray, above: bytes, step: int) -> bytes:
	for index in range(len(row)):
		left = row[index - step] if index >= step else 0
		if kind == 1:
			row[index] = (row[index] + left) & 0xFF
		elif kind == 3:
			row[index] = (row[index] + (left + above[index]) // 2) & 0xFF
		else:
			corner = above[index - step] if index >= step else 0
			guess = left + above[index] - corner
			distances = (abs(guess - left), abs(guess - above[index]), abs(guess - corner))
			nearest = (
				left
				if distances[0] <= distances[1] and distances[0] <= distances[2]
				else (above[index] if distances[1] <= distances[2] else corner)
			)
			row[index] = (row[index] + nearest) & 0xFF
	return bytes(row)


def _content(specification: object, budget: _Budget | None = None) -> bytes:
	"""The bytes of an embedded file, decoded at most to MAX_BYTES and within what the PDF may still decode; raises
	_TooLarge beyond, _Unreadable for a file that is no stream or uses a filter that is not decoded."""
	budget = budget or _Budget()
	files = _resolved(specification.get("/EF")) if isinstance(specification, DictionaryObject) else None
	stream = _resolved(files.get("/F") or files.get("/UF")) if isinstance(files, DictionaryObject) else None
	if not isinstance(stream, StreamObject):
		raise _Unreadable("no embedded stream")
	params = _resolved(stream.get("/Params"))
	size = _resolved(params.get("/Size")) if isinstance(params, DictionaryObject) else None
	if isinstance(size, int) and size > MAX_BYTES:
		raise _TooLarge(f"declares {size} bytes")
	steps = _steps(stream)
	names = [name for name, _parms in steps]
	unknown = [name for name in names if name not in (*_FLATE, *_RUN_LENGTH, *_HEX, *_A85, _CRYPT)]
	if unknown:
		if any(name not in _LZW for name in unknown):
			raise _Unreadable(f"filter {' '.join(unknown)} is not decoded")
		if not isinstance(size, int) or size < 0:
			raise _Unreadable(f"filter {' '.join(unknown)} without a declared size")
		budget.bound(size)
		try:
			found: bytes = stream.get_data()
		except LimitReachedError as error:
			raise _TooLarge(str(error)) from None
		budget.charge(len(found))
		return found
	# pypdf offers no public accessor for the encoded bytes of a stream; get_data() would decode them unbounded.
	data: bytes = stream._data
	if not steps:
		budget.charge(len(data))
	for name, parms in steps:
		if name in _FLATE:
			data = _predicted(_inflated(data, budget), parms, budget)
		elif name in _RUN_LENGTH:
			data = _run_length(data, budget)
		elif name in _HEX:
			data = _hex(data, budget)
		elif name in _A85:
			data = _ascii85(data, budget)
		elif parms is not None and str(parms.get("/Name", "/Identity")) != "/Identity":
			raise _Unreadable(f"crypt filter {parms.get('/Name')}")
	return data


def _skipped(reading: Reading, skipped: list[Skipped]) -> Reading:
	return dataclasses.replace(reading, skipped=tuple(skipped)) if skipped else reading


def read_pdf(content: bytes) -> Reading | Refusal:
	"""The e-invoice embedded in a PDF, or why there is none."""
	try:
		reader = PdfReader(io.BytesIO(content))
		if reader.is_encrypted and reader.decrypt("") == PasswordType.NOT_DECRYPTED:
			return Refusal(Reason.ENCRYPTED_PDF)
		embedded = _files(reader)
		others = _names(reader) if not embedded else []
	except Exception as error:  # a damaged file can fail with any error of the PDF library
		return Refusal(Reason.UNREADABLE_PDF, f"{type(error).__name__}: {error}"[:200])
	if not embedded:
		return Refusal(Reason.NO_EMBEDDED_XML, ", ".join(others))
	refusals: list[Refusal] = []
	skipped: list[Skipped] = []
	kept: Reading | None = None
	budget = _Budget()
	parsed = MAX_PARSED_PER_PDF
	for name, _rank_of_name, specification in embedded[:MAX_EMBEDDED]:
		try:
			data = _content(specification, budget)
		except _TooLarge as error:
			refusals.append(Refusal(Reason.TOO_LARGE, f"{name}: {error}"))
			skipped.append(Skipped(name, Reason.TOO_LARGE, str(error)))
			continue
		except Exception as error:  # a damaged stream can fail with any error of the PDF library
			refusals.append(Refusal(Reason.UNREADABLE_PDF, f"{name}: {type(error).__name__}: {error}"[:200]))
			continue
		if len(data) > parsed:
			found = f"{len(data)} bytes do not fit the {parsed} bytes this PDF may still parse"
			refusals.append(Refusal(Reason.TOO_LARGE, f"{name}: {found}"))
			skipped.append(Skipped(name, Reason.TOO_LARGE, found))
			continue
		parsed -= len(data)
		result = read_xml(data, Container.PDF, name)
		if isinstance(result, Refusal):
			refusals.append(Refusal(result.reason, f"{name}: {result.found}"))
		elif not any(finding.code in _WORTH_ANOTHER_FILE for finding in result.findings):
			return _skipped(result, skipped)
		elif kept is None:
			kept = _skipped(result, skipped)
	return kept if kept is not None else refusals[0]
