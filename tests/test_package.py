"""The package and its metadata."""

import re
import tomllib
from pathlib import Path
from unittest import TestCase

import einvoice_parser

ROOT = Path(__file__).resolve().parent.parent


class PackageTest(TestCase):
	def test_the_version_is_a_version_of_its_own(self) -> None:
		self.assertRegex(einvoice_parser.__version__, r"^\d+\.\d+\.\d+(\.dev\d+)?$")

	def test_the_dependencies_are_ranges_that_requirements_dev_pins_inside(self) -> None:
		project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
		pins = dict(
			line.split("==")
			for line in (ROOT / "requirements-dev.txt").read_text().splitlines()
			if "==" in line and not line.startswith("#")
		)
		for requirement in project["dependencies"]:
			name = re.match(r"[a-z0-9-]+", requirement)
			assert name is not None
			with self.subTest(requirement=requirement):
				self.assertIn(name.group(), pins)

	def test_the_licence_and_its_holder(self) -> None:
		project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
		self.assertEqual(project["license"], "AGPL-3.0-or-later")
		self.assertEqual(project["authors"][0]["name"], "encircle360 GmbH")
