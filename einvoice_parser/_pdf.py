"""The XML a PDF carries, as the hybrid formats (ZUGFeRD 2, Factur-X, XRechnung in a PDF) embed it.

The name tree of the embedded files is walked by hand, with a bound on its depth and size and without visiting a
node twice. A file is named by its key in the tree, its /F and its /UF; it is taken when one of them ends in
``.xml``, ranked by the best of them, the names the hybrid formats use first, at most MAX_EMBEDDED files in all,
also under one repeated name. They are decoded one at a time and never beyond MAX_BYTES: a file whose declared size
is beyond it is refused without being decoded; FlateDecode, ASCIIHexDecode, ASCII85Decode, the PNG and TIFF
predictors and an identity Crypt filter are decoded here with that bound; any other filter is left to the PDF
library only when the file declares a size within the limit, and its result is checked as well. At most MAX_BYTES
of decoded XML are parsed per PDF. The first file that reads without findings is the answer, and so is the first
whose findings concern details; a reading whose data is missing (no number and no gross amount, an unreadable
amount) is kept while later files are tried, and is the answer when none reads better. When none reads, the
refusal of the first one is the answer, since the first is the one the hybrid format declares.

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
_FLATE = ("/FlateDecode", "/Fl")
_HEX = ("/ASCIIHexDecode", "/AHx")
_A85 = ("/ASCII85Decode", "/A85")
_CRYPT = "/Crypt"
_PNG = range(10, 16)
_TIFF = 2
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
			or (parms.get("/Predictor", 1) == 1 and len(parms) == 1)
		):
			parms = None if name != _CRYPT or not isinstance(parms, DictionaryObject) else parms
		steps.append((name, parms))
	return steps


def _bounded(data: bytes) -> bytes:
	if len(data) > MAX_BYTES:
		raise _TooLarge(f"decodes beyond {MAX_BYTES} bytes")
	return data


def _inflated(data: bytes) -> bytes:
	inflater = zlib.decompressobj()
	try:
		return _bounded(inflater.decompress(data, MAX_BYTES + 1))
	except zlib.error as error:
		raise _Unreadable(str(error)) from None


def _hex(data: bytes) -> bytes:
	text = b"".join(data.split()).split(b">", 1)[0]
	try:
		return binascii.unhexlify(text + b"0" * (len(text) % 2))
	except binascii.Error as error:
		raise _Unreadable(str(error)) from None


def _ascii85(data: bytes) -> bytes:
	text = b"".join(data.split())
	text = text.removeprefix(b"<~").split(b"~>", 1)[0]
	try:
		return _bounded(base64.a85decode(text))
	except ValueError as error:
		raise _Unreadable(str(error)) from None


def _predicted(data: bytes, parms: DictionaryObject | None) -> bytes:
	"""The data with the PNG or TIFF predictor of its parameters undone, for 8 bits per component."""
	if parms is None or parms.get("/Predictor", 1) == 1:
		return data
	predictor = int(parms.get("/Predictor", 1))
	colors = int(parms.get("/Colors", 1))
	bits = int(parms.get("/BitsPerComponent", 8))
	columns = int(parms.get("/Columns", 1))
	if bits != 8 or colors < 1 or columns < 1 or (predictor != _TIFF and predictor not in _PNG):
		raise _Unreadable(f"predictor {predictor} with {bits} bits per component")
	width = colors * columns
	if predictor == _TIFF:
		out = bytearray(data)
		for row in range(0, len(out), width):
			for index in range(row + colors, min(row + width, len(out))):
				out[index] = (out[index] + out[index - colors]) % 256
		return bytes(out)
	return _png(data, width, colors)


def _png(data: bytes, width: int, step: int) -> bytes:
	out = bytearray()
	previous = bytearray(width)
	for start in range(0, len(data), width + 1):
		kind, row = data[start], bytearray(data[start + 1 : start + 1 + width].ljust(width, b"\0"))
		for index in range(width):
			left = row[index - step] if index >= step else 0
			above = previous[index]
			corner = previous[index - step] if index >= step else 0
			if kind == 1:
				row[index] = (row[index] + left) % 256
			elif kind == 2:
				row[index] = (row[index] + above) % 256
			elif kind == 3:
				row[index] = (row[index] + (left + above) // 2) % 256
			elif kind == 4:
				guess = left + above - corner
				nearest = min(
					(abs(guess - left), 0, left),
					(abs(guess - above), 1, above),
					(abs(guess - corner), 2, corner),
				)
				row[index] = (row[index] + nearest[2]) % 256
		out += row
		previous = row
	return _bounded(bytes(out))


def _content(specification: object) -> bytes:
	"""The bytes of an embedded file, decoded at most to MAX_BYTES; raises _TooLarge beyond, _Unreadable for a
	file that is no stream or uses a filter that cannot be decoded within the bound."""
	files = _resolved(specification.get("/EF")) if isinstance(specification, DictionaryObject) else None
	stream = _resolved(files.get("/F") or files.get("/UF")) if isinstance(files, DictionaryObject) else None
	if not isinstance(stream, StreamObject):
		raise _Unreadable("no embedded stream")
	params = _resolved(stream.get("/Params"))
	size = _resolved(params.get("/Size")) if isinstance(params, DictionaryObject) else None
	if isinstance(size, int) and size > MAX_BYTES:
		raise _TooLarge(f"declares {size} bytes")
	steps = _steps(stream)
	known = (*_FLATE, *_HEX, *_A85, _CRYPT)
	if any(name not in known for name, _parms in steps):
		if not isinstance(size, int) or size < 0:
			raise _Unreadable(f"filter {' '.join(name for name, _parms in steps)} without a declared size")
		try:
			return _bounded(stream.get_data())
		except LimitReachedError as error:
			raise _TooLarge(str(error)) from None
	# pypdf offers no public accessor for the encoded bytes of a stream; get_data() would decode them unbounded.
	data: bytes = stream._data
	for name, parms in steps:
		if name in _FLATE:
			data = _predicted(_inflated(data), parms)
		elif name in _HEX:
			data = _hex(data)
		elif name in _A85:
			data = _ascii85(data)
		elif parms is not None and str(parms.get("/Name", "/Identity")) != "/Identity":
			raise _Unreadable(f"crypt filter {parms.get('/Name')}")
	return _bounded(data)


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
	budget = MAX_BYTES
	for name, _rank_of_name, specification in embedded[:MAX_EMBEDDED]:
		try:
			data = _content(specification)
		except _TooLarge as error:
			refusals.append(Refusal(Reason.TOO_LARGE, f"{name}: {error}"))
			skipped.append(Skipped(name, Reason.TOO_LARGE, str(error)))
			continue
		except Exception as error:  # a damaged stream can fail with any error of the PDF library
			refusals.append(Refusal(Reason.UNREADABLE_PDF, f"{name}: {type(error).__name__}: {error}"[:200]))
			continue
		if len(data) > budget:
			break
		budget -= len(data)
		result = read_xml(data, Container.PDF, name)
		if isinstance(result, Refusal):
			refusals.append(Refusal(result.reason, f"{name}: {result.found}"))
		elif not any(finding.code in _WORTH_ANOTHER_FILE for finding in result.findings):
			return _skipped(result, skipped)
		elif kept is None:
			kept = _skipped(result, skipped)
	if kept is not None:
		return kept
	return refusals[0] if refusals else Refusal(Reason.TOO_LARGE, f"more than {MAX_BYTES} bytes of XML")
