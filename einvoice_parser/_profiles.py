"""The profiles a specification identifier names (CII GuidelineSpecifiedDocumentContextParameter, UBL
CustomizationID), by an exact table and two exact patterns. Every profile is read the same; the profile only says
what the document claims to be, and the reduced profiles below EN 16931 are reported as a finding."""

import re

from einvoice_parser.result import Profile

EN16931 = "urn:cen.eu:en16931:2017"

PROFILES: dict[str, Profile] = {
	EN16931: Profile.EN16931,
	# Factur-X 1.0, and the form an early version of it used for EN 16931.
	"urn:factur-x.eu:1p0:minimum": Profile.MINIMUM,
	"urn:factur-x.eu:1p0:basicwl": Profile.BASIC_WL,
	"urn:cen.eu:en16931:2017#compliant#urn:factur-x.eu:1p0:basic": Profile.BASIC,
	"urn:cen.eu:en16931:2017#conformant#urn:factur-x.eu:1p0:extended": Profile.EXTENDED,
	"urn:cen.eu:en16931:2017:compliant:factur-x.eu:1p0:en16931": Profile.EN16931,
	"urn:cen.eu:en16931:2017:compliant:factur-x.eu:1p0:basic": Profile.BASIC,
	# ZUGFeRD 2.0; its EN 16931 profile is the identifier of the standard itself.
	"urn:zugferd.de:2p0:minimum": Profile.MINIMUM,
	"urn:zugferd.de:2p0:basicwl": Profile.BASIC_WL,
	"urn:cen.eu:en16931:2017#compliant#urn:zugferd.de:2p0:basic": Profile.BASIC,
	"urn:cen.eu:en16931:2017#conformant#urn:zugferd.de:2p0:extended": Profile.EXTENDED,
	"urn:cen.eu:en16931:2017#compliant#urn:fdc:peppol.eu:2017:poacc:billing:3.0": Profile.PEPPOL_BIS_BILLING_3,
}
# XRechnung from 3.0 on (urn:xeinkauf.de), and its versions 1.2 to 2.3 (urn:xoev-de), with their extensions, as
# the schematrons of KoSIT name them.
_XRECHNUNG = re.compile(
	r"urn:cen\.eu:en16931:2017#compliant#urn:(?:xeinkauf\.de:kosit|xoev-de:kosit:standard):xrechnung_[0-9]+\.[0-9]+"
)
_XRECHNUNG_EXTENSION = re.compile(
	r"urn:cen\.eu:en16931:2017#compliant#urn:xeinkauf\.de:kosit:xrechnung_[0-9]+\.[0-9]+"
	r"#conformant#urn:xeinkauf\.de:kosit:extension:xrechnung_[0-9]+\.[0-9]+"
	r"|urn:cen\.eu:en16931:2017#compliant#urn:xoev-de:kosit:standard:xrechnung_[0-9]+\.[0-9]+"
	r"#conformant#urn:xoev-de:kosit:extension:xrechnung_[0-9]+\.[0-9]+"
)

REDUCED = frozenset({Profile.MINIMUM, Profile.BASIC_WL})
"""The profiles of Factur-X and ZUGFeRD below EN 16931: they carry no lines and are no complete invoice."""


def profile(specification: str) -> Profile:
	"""The profile a specification identifier names, `Profile.UNKNOWN` for one the library does not know."""
	value = specification.strip()
	if value in PROFILES:
		return PROFILES[value]
	if _XRECHNUNG.fullmatch(value):
		return Profile.XRECHNUNG
	if _XRECHNUNG_EXTENSION.fullmatch(value):
		return Profile.XRECHNUNG_EXTENSION
	return Profile.UNKNOWN
