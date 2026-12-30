"""ZUGFeRD 1.0: the Cross Industry Document of UN/CEFACT that the first version of ZUGFeRD used before EN 16931.
It is recognised by its namespace and refused with a reason that names it; it is not read."""

from einvoice_parser.formats.base import FormatModule

NAMESPACE = "urn:ferd:CrossIndustryDocument:invoice:1p0"
ROOT = "{" + NAMESPACE + "}CrossIndustryDocument"

FORMAT = FormatModule(syntax="zugferd1", label="ZUGFeRD 1.0", roots=frozenset({ROOT}))
