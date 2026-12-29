"""The documentation is English with a German mirror: every English page has its German page with the same
headings at the same levels, and both link each other."""

import re
from pathlib import Path
from unittest import TestCase

ROOT = Path(__file__).resolve().parent.parent
PAIRS = [
	(ROOT / "README.md", ROOT / "README.de.md"),
	(ROOT / "CHANGELOG.md", ROOT / "CHANGELOG.de.md"),
	(ROOT / "docs" / "disclaimer.md", ROOT / "docs" / "haftungsausschluss.md"),
	*((page, ROOT / "docs" / "de" / page.name) for page in sorted((ROOT / "docs" / "en").glob("*.md"))),
]
_FENCE = re.compile(r"^```.*?^```", re.MULTILINE | re.DOTALL)


def levels(page: Path) -> list[int]:
	text = _FENCE.sub("", page.read_text())
	return [len(found) for found in re.findall(r"^(#+) ", text, re.MULTILINE)]


class MirrorTest(TestCase):
	def test_every_page_has_its_mirror_with_the_same_headings(self) -> None:
		for english, german in PAIRS:
			with self.subTest(page=english.name):
				self.assertTrue(german.exists(), german)
				self.assertEqual(levels(english), levels(german))

	def test_each_page_links_its_mirror(self) -> None:
		for english, german in PAIRS:
			with self.subTest(page=english.name):
				self.assertIn(german.name, english.read_text())
				self.assertIn(english.name, german.read_text())

	def test_nothing_names_a_tool_that_wrote_it(self) -> None:
		pages = [page for pair in PAIRS for page in pair]
		pages += [ROOT / name for name in ("AGENTS.md", "CONTRIBUTING.md", "SECURITY.md")]
		for page in pages:
			with self.subTest(page=page.name):
				self.assertNotRegex(page.read_text(), r"(?i)co-authored-by|generated with")
