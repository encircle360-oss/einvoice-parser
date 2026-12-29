"""The one place XML is parsed: with expat from the standard library into an ElementTree.

A document with a DOCTYPE is refused as soon as the declaration starts. Entities, internal and external, can only
be declared in a DOCTYPE, so none is ever expanded or fetched, and expat itself opens no file and no connection.
Every encoding expat knows is read (UTF-8 with or without a byte order mark, UTF-16, ISO-8859-1, US-ASCII), so a
DOCTYPE in another encoding is refused as well. Nesting deeper than MAX_DEPTH is refused while parsing."""

import xml.etree.ElementTree as ET
from xml.parsers import expat

from einvoice_parser.result import MAX_DEPTH, Reason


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
	"""The root of an XML document; raises Refused with NOT_XML, DOCTYPE or TOO_DEEP."""
	builder = ET.TreeBuilder()
	parser = expat.ParserCreate(None, "}")
	parser.buffer_text = True
	depth = 0

	def start(name: str, attributes: dict[str, str]) -> None:
		nonlocal depth
		depth += 1
		if depth > MAX_DEPTH:
			raise Refused(Reason.TOO_DEEP, f"deeper than {MAX_DEPTH} elements")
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
	except expat.ExpatError as error:
		raise Refused(Reason.NOT_XML, str(error)) from None
	return builder.close()
