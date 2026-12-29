"""The profiles a specification identifier names."""

from unittest import TestCase

from einvoice_parser.formats.profiles import profile


class ProfileTest(TestCase):
	def test_the_identifiers_of_the_standard_and_its_profiles(self) -> None:
		for specification, expected in (
			("urn:cen.eu:en16931:2017", "en16931"),
			("urn:factur-x.eu:1p0:minimum", "minimum"),
			("urn:factur-x.eu:1p0:basicwl", "basic-wl"),
			("urn:cen.eu:en16931:2017#compliant#urn:factur-x.eu:1p0:basic", "basic"),
			("urn:cen.eu:en16931:2017#conformant#urn:factur-x.eu:1p0:extended", "extended"),
			("urn:cen.eu:en16931:2017#compliant#urn:xeinkauf.de:kosit:xrechnung_3.0", "xrechnung"),
			(
				"urn:cen.eu:en16931:2017#compliant#urn:xeinkauf.de:kosit:xrechnung_3.0#conformant#"
				"urn:xeinkauf.de:kosit:extension:xrechnung_3.0",
				"xrechnung-extension",
			),
			(
				"urn:cen.eu:en16931:2017#compliant#urn:fdc:peppol.eu:2017:poacc:billing:3.0",
				"peppol-bis-billing-3",
			),
			(" URN:CEN.EU:EN16931:2017 ", "en16931"),
			("urn:example:own", ""),
			("", ""),
		):
			with self.subTest(specification=specification):
				self.assertEqual(profile(specification), expected)
