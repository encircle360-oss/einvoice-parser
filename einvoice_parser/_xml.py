"""The one place XML is parsed: with expat from the standard library into an ElementTree.

A document with a DOCTYPE is refused as soon as the declaration starts. Entities, internal and external, can only
be declared in a DOCTYPE, so none is ever expanded or fetched, and expat itself opens no file and no connection.
Every encoding expat reads is read (UTF-8 with or without a byte order mark, UTF-16, ISO-8859-1, US-ASCII and the
single-byte encodings Python knows), so a DOCTYPE in another encoding is refused as well; a declared encoding it
cannot read (a multi-byte one, a codec that is no text encoding, an unknown name) is no XML. Nesting deeper than
MAX_DEPTH and more than MAX_ELEMENTS elements are refused while parsing."""

import xml.etree.ElementTree as ET
from xml.parsers import expat

from einvoice_parser.result import MAX_DEPTH, MAX_ELEMENTS, Reason

# What expat and the codec machinery raise for a declared encoding the parser cannot read: ValueError for a
# multi-byte encoding, LookupError for an unknown name or a codec that is no text encoding, UnicodeError (a
# ValueError) for a codec that fails on the bytes.
_UNREADABLE = (expat.ExpatError, ValueError, LookupError)


class Node(ET.Element):
	"""An element of a parsed document, which keeps the index of its children by local name once it is built."""

	__slots__ = ("children",)
	children: dict[str, list[ET.Element]]


class Refused(Exception):
	"""Raised inside the library with the reason a document is refused and what was found."""

	def __init__(self, reason: Reason, found: str = ""):
		super().__init__(reason)
		self.reason = reason
		self.found = found


def _qualified(name: str) -> str:
	"""expat gives a namespaced name as "uri}local"; the tree of ElementTree spells it "{uri}local"."""
	return "{" + name if "}" in name else name


def parse(content: bytes) -> ET.Element:
	"""The root of an XML document; raises Refused with NOT_XML, DOCTYPE, TOO_DEEP or TOO_LARGE."""
	builder = ET.TreeBuilder(element_factory=Node)
	parser = expat.ParserCreate(None, "}")
	parser.buffer_text = True
	depth = elements = 0

	def start(name: str, attributes: dict[str, str]) -> None:
		nonlocal depth, elements
		depth += 1
		elements += 1
		if depth > MAX_DEPTH:
			raise Refused(Reason.TOO_DEEP, f"deeper than {MAX_DEPTH} elements")
		if elements > MAX_ELEMENTS:
			raise Refused(Reason.TOO_LARGE, f"more than {MAX_ELEMENTS} elements")
		builder.start(_qualified(name), {_qualified(key): value for key, value in attributes.items()})

	def end(name: str) -> None:
		nonlocal depth
		depth -= 1
		builder.end(_qualified(name))

	def doctype(name: str, *_rest: object) -> None:
		raise Refused(Reason.DOCTYPE, name)

	parser.StartElementHandler = start
	parser.EndElementHandler = end
	parser.CharacterDataHandler = builder.data
	parser.StartDoctypeDeclHandler = doctype
	try:
		parser.Parse(content, True)
	except _UNREADABLE as error:
		raise Refused(Reason.NOT_XML, f"{type(error).__name__}: {error}") from None
	return builder.close()
