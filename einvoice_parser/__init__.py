"""Reads e-invoices into exact data, without a framework, without the network and without the file system.

`read` takes the bytes of a file and answers a `Reading` with the `Document`, its `Format` and its findings, or a
`Refusal` with a stable `Reason`; it never raises on its input."""

from einvoice_parser.model import (
	Account,
	Address,
	Adjustment,
	Contact,
	DirectDebit,
	DiscountTerm,
	Document,
	Identifier,
	Line,
	Party,
	Payment,
	Preceding,
	Totals,
	VatRow,
)
from einvoice_parser.reader import attached_names, read
from einvoice_parser.result import (
	MAX_BYTES,
	MAX_DEPTH,
	MAX_EMBEDDED,
	MAX_LINES,
	Container,
	Finding,
	FindingCode,
	Format,
	Reading,
	Reason,
	Refusal,
)

__version__ = "0.1.0.dev0"

__all__ = [
	"MAX_BYTES",
	"MAX_DEPTH",
	"MAX_EMBEDDED",
	"MAX_LINES",
	"Account",
	"Address",
	"Adjustment",
	"Contact",
	"Container",
	"DirectDebit",
	"DiscountTerm",
	"Document",
	"Finding",
	"FindingCode",
	"Format",
	"Identifier",
	"Line",
	"Party",
	"Payment",
	"Preceding",
	"Reading",
	"Reason",
	"Refusal",
	"Totals",
	"VatRow",
	"attached_names",
	"read",
]
