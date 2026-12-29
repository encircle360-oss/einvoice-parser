"""The formats the library knows, registered in one place.

A further format is a module of its own in this package with a `FormatModule` named ``FORMAT``, added to
`REGISTRY`; nothing else changes. A format that is recognised but not read declares no ``read`` function, and a
document of it is refused with a reason that names it."""

from einvoice_parser.formats import cii, ubl, zugferd1
from einvoice_parser.formats.base import FormatModule, Reader

REGISTRY: tuple[FormatModule, ...] = (cii.FORMAT, ubl.FORMAT, zugferd1.FORMAT)


def registered(root: str) -> FormatModule | None:
	"""The format whose roots include the qualified name of a root element, None for any other root."""
	return next((module for module in REGISTRY if root in module.roots), None)


__all__ = ["REGISTRY", "FormatModule", "Reader", "registered"]
