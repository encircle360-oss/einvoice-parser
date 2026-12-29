"""The interface Bankbote's reconciliation module `einvoice` offers its callers, built on the library and its view
`document_data`, so that the tests Bankbote proves its reader with run against the library unchanged but for
their imports."""

from typing import NamedTuple

import einvoice_parser
from einvoice_parser import MAX_BYTES, MAX_EMBEDDED
from einvoice_parser.views import document_data
from einvoice_parser.views.document_data import (
	DOCTYPE,
	ENCRYPTED_PDF,
	INCOMPLETE,
	NO_EMBEDDED_XML,
	NOT_AN_EINVOICE,
	NOT_XML,
	TOO_LARGE,
	TOO_MANY_LINES,
	UNREADABLE_AMOUNT,
	UNREADABLE_PDF,
)


class Result(NamedTuple):
	data: dict[str, object] | None
	reason: str


def read(content: object) -> Result:
	return Result(*document_data(einvoice_parser.read(content)))


attached_names = einvoice_parser.attached_names

__all__ = [
	"DOCTYPE",
	"ENCRYPTED_PDF",
	"INCOMPLETE",
	"MAX_BYTES",
	"MAX_EMBEDDED",
	"NOT_AN_EINVOICE",
	"NOT_XML",
	"NO_EMBEDDED_XML",
	"TOO_LARGE",
	"TOO_MANY_LINES",
	"UNREADABLE_AMOUNT",
	"UNREADABLE_PDF",
	"Result",
	"attached_names",
	"read",
]
