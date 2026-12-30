"""The check that every change of the package that reaches main raises its version."""

import importlib.util
from pathlib import Path
from unittest import TestCase

import einvoice_parser

_SPEC = importlib.util.spec_from_file_location(
	"check_version", Path(__file__).resolve().parent.parent / "scripts" / "check_version.py"
)
assert _SPEC is not None and _SPEC.loader is not None
check_version = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(check_version)


class VersionCheckTest(TestCase):
	def test_a_version_is_read_from_the_package_source(self) -> None:
		source = (Path(einvoice_parser.__file__)).read_text()
		self.assertEqual(check_version.version_of(source), einvoice_parser.__version__)

	def test_the_order_of_versions(self) -> None:
		for older, newer in (
			("0.1.0.dev0", "0.1.0.dev1"),
			("0.1.0.dev9", "0.1.0.dev10"),
			("0.1.0.dev3", "0.1.0"),
			("0.1.0", "0.1.1.dev0"),
			("0.1.9", "0.2.0.dev0"),
		):
			with self.subTest(older=older, newer=newer):
				self.assertTrue(check_version.raised(older, newer))
				self.assertFalse(check_version.raised(newer, older))
		self.assertFalse(check_version.raised("0.1.0.dev1", "0.1.0.dev1"))

	def test_what_counts_as_a_change_of_the_package(self) -> None:
		self.assertTrue(check_version.changes_package(["einvoice_parser/_pdf.py", "README.md"]))
		self.assertTrue(check_version.changes_package(["pyproject.toml"]))
		self.assertFalse(
			check_version.changes_package(["README.md", "tests/test_pdf.py", "docs/en/interface.md"])
		)

	def test_the_verdict(self) -> None:
		self.assertIsNone(check_version.verdict(["tests/test_pdf.py"], "0.1.0.dev1", "0.1.0.dev1"))
		self.assertIsNone(check_version.verdict(["einvoice_parser/_pdf.py"], "0.1.0.dev1", "0.1.0.dev2"))
		message = check_version.verdict(["einvoice_parser/_pdf.py"], "0.1.0.dev1", "0.1.0.dev1")
		assert message is not None
		self.assertIn("0.1.0.dev1", message)

	def test_the_version_of_main_is_no_longer_the_first_one(self) -> None:
		self.assertTrue(check_version.raised("0.1.0.dev0", einvoice_parser.__version__))
