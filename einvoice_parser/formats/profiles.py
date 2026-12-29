"""The profiles a specification identifier names (CII GuidelineSpecifiedDocumentContextParameter, UBL
CustomizationID). Every profile is read the same; the profile only says what the document claims to be, and the
reduced profiles below EN 16931 are reported as a finding."""

EN16931 = "urn:cen.eu:en16931:2017"

MINIMUM = "minimum"
BASIC_WL = "basic-wl"
REDUCED = frozenset({MINIMUM, BASIC_WL})
"""The profiles of Factur-X and ZUGFeRD below EN 16931: they carry no lines and are no complete invoice."""

# The last part of an identifier of Factur-X or ZUGFeRD 2 names its profile, such as
# "urn:factur-x.eu:1p0:basicwl" or "urn:cen.eu:en16931:2017#conformant#urn:factur-x.eu:1p0:extended".
_SUFFIXES = {":minimum": MINIMUM, ":basicwl": BASIC_WL, ":basic": "basic", ":extended": "extended"}


def profile(specification: str) -> str:
	"""The profile a specification identifier names, "" for one the library does not know."""
	value = specification.strip().lower()
	if "xrechnung" in value:
		return "xrechnung-extension" if "extension" in value else "xrechnung"
	if "peppol.eu:2017:poacc:billing" in value:
		return "peppol-bis-billing-3"
	for suffix, name in _SUFFIXES.items():
		if value.endswith(suffix):
			return name
	return "en16931" if value == EN16931 else ""
