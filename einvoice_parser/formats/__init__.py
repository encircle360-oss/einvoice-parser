"""The formats the library knows, registered in one place.

A further format is a module of its own in this package with a `FormatModule` named ``FORMAT``, added to
`REGISTRY`; nothing else changes. A format that is recognised but not read declares no ``read`` function, and a
document of it is refused with a reason that names it. A format module needs nothing but the names this package
exports and `einvoice_parser.model`: its ``read`` gets the root element of the document and a `Findings`."""

from einvoice_parser.formats import cii, ubl, zugferd1
from einvoice_parser.formats.base import FormatModule, Reader
from einvoice_parser.formats.findings import Findings

REGISTRY: tuple[FormatModule, ...] = (cii.FORMAT, ubl.FORMAT, zugferd1.FORMAT)


def registered(root: str) -> FormatModule | None:
	"""The format whose roots include the qualified name of a root element, None for any other root."""
	return next((module for module in REGISTRY if root in module.roots), None)


__all__ = ["REGISTRY", "Findings", "FormatModule", "Reader", "registered"]
