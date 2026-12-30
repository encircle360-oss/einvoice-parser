"""The profiles a specification identifier names, by an exact table."""

from unittest import TestCase

from einvoice_parser._profiles import profile
from einvoice_parser.result import Profile


class ProfileTest(TestCase):
	def test_the_identifiers_of_the_standard_and_its_profiles(self) -> None:
		for specification, expected in (
			("urn:cen.eu:en16931:2017", Profile.EN16931),
			("urn:factur-x.eu:1p0:minimum", Profile.MINIMUM),
			("urn:factur-x.eu:1p0:basicwl", Profile.BASIC_WL),
			("urn:cen.eu:en16931:2017#compliant#urn:factur-x.eu:1p0:basic", Profile.BASIC),
			("urn:cen.eu:en16931:2017#conformant#urn:factur-x.eu:1p0:extended", Profile.EXTENDED),
			("urn:cen.eu:en16931:2017:compliant:factur-x.eu:1p0:en16931", Profile.EN16931),
			("urn:cen.eu:en16931:2017:compliant:factur-x.eu:1p0:basic", Profile.BASIC),
			("urn:cen.eu:en16931:2017#compliant#urn:xoev-de:kosit:standard:xrechnung_1.2", Profile.XRECHNUNG),
			("urn:cen.eu:en16931:2017#compliant#urn:xoev-de:kosit:standard:xrechnung_2.0", Profile.XRECHNUNG),
			("urn:cen.eu:en16931:2017#compliant#urn:xoev-de:kosit:standard:xrechnung_2.2", Profile.XRECHNUNG),
			(
				"urn:cen.eu:en16931:2017#compliant#urn:xoev-de:kosit:standard:xrechnung_2.1#conformant#"
				"urn:xoev-de:kosit:extension:xrechnung_2.1",
				Profile.XRECHNUNG_EXTENSION,
			),
			("urn:zugferd.de:2p0:minimum", Profile.MINIMUM),
			("urn:zugferd.de:2p0:basicwl", Profile.BASIC_WL),
			("urn:cen.eu:en16931:2017#compliant#urn:zugferd.de:2p0:basic", Profile.BASIC),
			("urn:cen.eu:en16931:2017#conformant#urn:zugferd.de:2p0:extended", Profile.EXTENDED),
			("urn:cen.eu:en16931:2017#compliant#urn:xeinkauf.de:kosit:xrechnung_3.0", Profile.XRECHNUNG),
			("urn:cen.eu:en16931:2017#compliant#urn:xeinkauf.de:kosit:xrechnung_2.3", Profile.XRECHNUNG),
			(
				"urn:cen.eu:en16931:2017#compliant#urn:xeinkauf.de:kosit:xrechnung_3.0#conformant#"
				"urn:xeinkauf.de:kosit:extension:xrechnung_3.0",
				Profile.XRECHNUNG_EXTENSION,
			),
			(
				"urn:cen.eu:en16931:2017#compliant#urn:fdc:peppol.eu:2017:poacc:billing:3.0",
				Profile.PEPPOL_BIS_BILLING_3,
			),
			(" urn:cen.eu:en16931:2017 ", Profile.EN16931),
		):
			with self.subTest(specification=specification):
				self.assertEqual(profile(specification), expected)

	def test_an_identifier_the_table_does_not_name_is_unknown(self) -> None:
		for specification in (
			"urn:example:own",
			"",
			"URN:CEN.EU:EN16931:2017",
			"urn:example:basic",
			"urn:example:minimum",
			"urn:cen.eu:en16931:2017#compliant#urn:xeinkauf.de:kosit:xrechnung_3.0x",
			"urn:cen.eu:en16931:2017#compliant#urn:xoev-de:kosit:standard:xrechnung_2.1#conformant#"
			"urn:xeinkauf.de:kosit:extension:xrechnung_2.1",
		):
			with self.subTest(specification=specification):
				self.assertEqual(profile(specification), Profile.UNKNOWN)

	def test_the_profile_values_are_stable(self) -> None:
		self.assertEqual(
			[item.value for item in Profile],
			[
				"en16931",
				"basic",
				"extended",
				"basic-wl",
				"minimum",
				"xrechnung",
				"xrechnung-extension",
				"peppol-bis-billing-3",
				"unknown",
			],
		)
