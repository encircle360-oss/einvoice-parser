"""The interface the documents pack of Automatisierungsbote has from its module `einvoice`, built on the library
and its view `structure`, so that the tests the pack proves its reader with run against the library unchanged but
for their imports."""

from typing import NamedTuple

import einvoice_parser
from einvoice_parser import MAX_BYTES, MAX_EMBEDDED
from einvoice_parser.views import structure
from einvoice_parser.views.structure import (
	DOCTYPE,
	ENCRYPTED_PDF,
	NO_EMBEDDED_XML,
	NOT_AN_EINVOICE,
	NOT_XML,
	TOO_LARGE,
	UNREADABLE_PDF,
	unit_group,
)


class Result(NamedTuple):
	data: dict[str, object] | None
	reason: str


def read(content: object) -> Result:
	return Result(*structure(einvoice_parser.read(content)))


__all__ = [
	"DOCTYPE",
	"ENCRYPTED_PDF",
	"MAX_BYTES",
	"MAX_EMBEDDED",
	"NOT_AN_EINVOICE",
	"NOT_XML",
	"NO_EMBEDDED_XML",
	"TOO_LARGE",
	"UNREADABLE_PDF",
	"Result",
	"read",
	"unit_group",
]
