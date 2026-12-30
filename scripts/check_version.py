"""Fails when the package changed against a base revision but its version did not rise.

The library is installed by commit until it has releases, and pip keeps an installed copy whose version equals
the one asked for. So every change of the package that reaches main raises ``__version__``: the development
counter ``0.1.0.devN`` by one, or a release version the maintainers choose.

    python scripts/check_version.py origin/main
"""

import re
import subprocess
import sys
from pathlib import Path

PACKAGE = ("einvoice_parser/", "pyproject.toml")
_VERSION = re.compile(r'^__version__ = "([^"]+)"$', re.MULTILINE)
_PARTS = re.compile(r"(\d+)\.(\d+)\.(\d+)(?:\.dev(\d+))?")


def version_of(source: str) -> str:
	found = _VERSION.search(source)
	return found[1] if found else ""


def _key(version: str) -> tuple[int, int, int, int, int]:
	found = _PARTS.fullmatch(version)
	if not found:
		return (-1, -1, -1, -1, -1)
	major, minor, patch, dev = found.groups()
	return (int(major), int(minor), int(patch), 0 if dev is not None else 1, int(dev or 0))


def raised(older: str, newer: str) -> bool:
	"""Whether ``newer`` comes after ``older``; a development version comes before its release."""
	return _key(newer) > _key(older)


def changes_package(paths: list[str]) -> bool:
	return any(path.startswith(PACKAGE) for path in paths)


def verdict(paths: list[str], older: str, newer: str) -> str | None:
	"""None when all is well, else what is wrong."""
	if changes_package(paths) and not raised(older, newer):
		return f"the package changed, but its version {newer} does not rise above {older}: raise __version__"
	return None


def _git(*arguments: str) -> str:
	return subprocess.run(["git", *arguments], capture_output=True, text=True, check=True).stdout  # noqa: S603, S607


def main(base: str) -> int:  # pragma: no cover - runs in the CI against the base branch
	paths = _git("diff", "--name-only", f"{base}...HEAD").split()
	older = version_of(_git("show", f"{base}:einvoice_parser/__init__.py"))
	newer = version_of(Path("einvoice_parser/__init__.py").read_text())
	message = verdict(paths, older, newer)
	print(message or f"version {newer}, above {older} or no change of the package")  # noqa: T201
	return 1 if message else 0


if __name__ == "__main__":  # pragma: no cover
	sys.exit(main(sys.argv[1]))
