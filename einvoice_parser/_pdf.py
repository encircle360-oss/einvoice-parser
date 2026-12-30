"""The XML a PDF carries, as the hybrid formats (ZUGFeRD 2, Factur-X, XRechnung in a PDF) embed it.

The name tree of the embedded files is walked by hand, with a bound on its depth and size and without visiting a
node twice. The files whose names end in ``.xml`` are taken in rank order, the names the hybrid formats use first,
at most MAX_EMBEDDED files in all, also under one repeated name, and inflated one at a time: a file whose declared
size is beyond MAX_BYTES is refused without being inflated, and inflating stops at MAX_BYTES. The first file that
reads without findings is the answer; when none does, the first that reads at all; when none reads, the refusal of
the first one, since the first is the one the hybrid format declares.

A PDF that only restricts printing or copying has an empty user password and is opened with it; one that needs a
password is refused."""

import dataclasses
import io
import zlib
from collections.abc import Iterator

from pypdf import PasswordType, PdfReader
from pypdf.generic import ArrayObject, DictionaryObject, PdfObject, StreamObject

from einvoice_parser._xml_reader import read_xml
from einvoice_parser.result import (
	MAX_BYTES,
	MAX_EMBEDDED,
	Container,
	Finding,
	FindingCode,
	Reading,
	Reason,
	Refusal,
)

KNOWN_NAMES = ("factur-x.xml", "zugferd-invoice.xml", "xrechnung.xml", "ubl-invoice.xml")
"""The names the hybrid formats give the XML they embed, in the order they are tried; any other XML file after
them."""
MAX_TREE_DEPTH = 32
MAX_TREE_NODES = 10_000
"""How deep and how large the name tree of the embedded files may be before the rest of it is left unread."""
_FLATE = ("/FlateDecode", "/Fl")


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


def _files(reader: PdfReader) -> list[tuple[str, object]]:
	"""The embedded files of a PDF as (name, file specification), in the order of its name tree."""
	root = _resolved(reader.trailer.get("/Root"))
	names = _resolved(root.get("/Names")) if isinstance(root, DictionaryObject) else None
	tree = names.get("/EmbeddedFiles") if isinstance(names, DictionaryObject) else None
	found: list[tuple[str, object]] = []
	for key, value in _entries(tree):
		specification = _resolved(value)
		if isinstance(specification, DictionaryObject):
			name = specification.get("/UF") or specification.get("/F") or key
			found.append((str(_resolved(name)), specification))
	return found


def _filters(stream: StreamObject) -> list[str]:
	value = _resolved(stream.get("/Filter"))
	if value is None:
		return []
	items = value if isinstance(value, ArrayObject) else [value]
	return [str(_resolved(item)) for item in items]


def _content(specification: object) -> bytes:
	"""The bytes of an embedded file, inflated at most to MAX_BYTES; raises _TooLarge beyond, _Unreadable for a
	file that is no stream or uses a filter the reader does not inflate."""
	files = _resolved(specification.get("/EF")) if isinstance(specification, DictionaryObject) else None
	stream = _resolved(files.get("/F") or files.get("/UF")) if isinstance(files, DictionaryObject) else None
	if not isinstance(stream, StreamObject):
		raise _Unreadable("no embedded stream")
	params = _resolved(stream.get("/Params"))
	size = _resolved(params.get("/Size")) if isinstance(params, DictionaryObject) else None
	if isinstance(size, int) and size > MAX_BYTES:
		raise _TooLarge(f"declares {size} bytes")
	filters = _filters(stream)
	if any(name not in _FLATE for name in filters) or stream.get("/DecodeParms") is not None:
		raise _Unreadable(f"filter {' '.join(filters)}")
	# pypdf offers no public accessor for the encoded bytes of a stream; get_data() would inflate them unbounded.
	data: bytes = stream._data
	for _ in filters:
		inflater = zlib.decompressobj()
		try:
			data = inflater.decompress(data, MAX_BYTES + 1)
		except zlib.error as error:
			raise _Unreadable(str(error)) from None
		if len(data) > MAX_BYTES:
			raise _TooLarge(f"inflates beyond {MAX_BYTES} bytes")
	if len(data) > MAX_BYTES:
		raise _TooLarge(f"{len(data)} bytes")
	return data


def _skipped(reading: Reading, names: list[str]) -> Reading:
	findings = tuple(Finding(FindingCode.SKIPPED_EMBEDDED_FILE, "attachment", name) for name in names)
	return dataclasses.replace(reading, findings=findings + reading.findings) if findings else reading


def read_pdf(content: bytes) -> Reading | Refusal:
	"""The e-invoice embedded in a PDF, or why there is none."""
	try:
		reader = PdfReader(io.BytesIO(content))
		if reader.is_encrypted and reader.decrypt("") == PasswordType.NOT_DECRYPTED:
			return Refusal(Reason.ENCRYPTED_PDF)
		files = _files(reader)
	except Exception as error:  # a damaged file can fail with any error of the PDF library
		return Refusal(Reason.UNREADABLE_PDF, f"{type(error).__name__}: {error}"[:200])
	embedded = sorted(
		(item for item in files if item[0].lower().endswith(".xml")), key=lambda item: _rank(item[0])
	)
	if not embedded:
		return Refusal(Reason.NO_EMBEDDED_XML, ", ".join(sorted(name for name, _ in files)))
	refusals: list[Refusal] = []
	skipped: list[str] = []
	with_findings: Reading | None = None
	for name, specification in embedded[:MAX_EMBEDDED]:
		try:
			data = _content(specification)
		except _TooLarge as error:
			refusals.append(Refusal(Reason.TOO_LARGE, f"{name}: {error}"))
			skipped.append(name)
			continue
		except Exception as error:  # a damaged stream can fail with any error of the PDF library
			refusals.append(Refusal(Reason.UNREADABLE_PDF, f"{name}: {type(error).__name__}: {error}"[:200]))
			continue
		result = read_xml(data, Container.PDF, name)
		if isinstance(result, Refusal):
			refusals.append(Refusal(result.reason, f"{name}: {result.found}"))
		elif not result.findings:
			return _skipped(result, skipped)
		elif with_findings is None:
			with_findings = _skipped(result, skipped)
	return with_findings if with_findings is not None else refusals[0]
