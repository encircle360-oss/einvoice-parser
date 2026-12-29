"""An XML document read by the format its root belongs to, with the findings every format shares."""

from einvoice_parser import safe_xml
from einvoice_parser.formats import profiles, registered
from einvoice_parser.result import MAX_LINES, Container, FindingCode, Format, Reading, Reason, Refusal
from einvoice_parser.tree import Findings, local


def read_xml(content: bytes, container: Container = Container.XML, attachment: str = "") -> Reading | Refusal:
	"""The reading of an XML document, or why it is none."""
	try:
		root = safe_xml.parse(content)
	except safe_xml.Refused as refused:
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
	profile = profiles.profile(specification)
	if profile in profiles.REDUCED:
		findings.add(FindingCode.REDUCED_PROFILE, "format.profile", specification)
	return Reading(
		document=document,
		format=Format(module.syntax, local(root), specification, profile),
		container=container,
		attachment=attachment,
		findings=tuple(findings.items),
	)
