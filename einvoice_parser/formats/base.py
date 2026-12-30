"""What a format module declares: the roots it recognises and how it reads them."""

import xml.etree.ElementTree as ET
from collections.abc import Callable
from dataclasses import dataclass

from einvoice_parser.formats.findings import Findings
from einvoice_parser.model import Document
from einvoice_parser.result import Syntax

type Reader = Callable[[ET.Element, Findings], tuple[Document, str]]
"""Reads the root of a document into its data and the specification identifier it declares."""


@dataclass(frozen=True, slots=True)
class FormatModule:
	"""A format: its ``syntax`` name, a ``label`` that names it to a person, the qualified ``roots`` (``{uri}local``)
	it recognises and its ``read`` function. A format without one is recognised and refused with
	`Reason.UNSUPPORTED_FORMAT`."""

	syntax: Syntax | str
	label: str
	roots: frozenset[str]
	read: Reader | None = None
