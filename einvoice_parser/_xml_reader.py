"""An XML document read by the format its root belongs to, with the findings every format shares."""

from einvoice_parser import _profiles, _xml
from einvoice_parser._tree import Findings, local
from einvoice_parser.formats import registered
from einvoice_parser.result import MAX_LINES, Container, FindingCode, Format, Reading, Reason, Refusal


def read_xml(content: bytes, container: Container = Container.XML, attachment: str = "") -> Reading | Refusal:
	"""The reading of an XML document, or why it is none."""
	try:
		root = _xml.parse(content)
	except _xml.Refused as refused:
		return Refusal(refused.reason, refused.found)
	module = registered(root.tag)
	if module is None:
		return Refusal(Reason.NOT_AN_EINVOICE, root.tag)
	if module.read is None:
		return Refusal(Reason.UNSUPPORTED_FORMAT, f"{module.label} ({root.tag})")
	findings = Findings()
	document, specification = module.read(root, findings)
	if len(document.lines) > MAX_LINES:
		findings.add(FindingCode.TOO_MANY_LINES, "lines", str(len(document.lines)))
	if not document.number and document.totals.gross is None:
		findings.add(FindingCode.INCOMPLETE, "number", "")
	profile = _profiles.profile(specification)
	if profile in _profiles.REDUCED:
		findings.add(FindingCode.REDUCED_PROFILE, "format.profile", specification)
	return Reading(
		document=document,
		format=Format(module.syntax, local(root), specification, profile),
		container=container,
		attachment=attachment,
		findings=tuple(findings.items),
	)
