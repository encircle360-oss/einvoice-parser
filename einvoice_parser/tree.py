"""Reading a parsed document, shared by the formats: elements by their local names, so that a prefix other than
the usual one reads the same; texts, numbers and dates as the model holds them; the findings of a reading; and the
payment terms of the German CIUS."""

import datetime
import re
import xml.etree.ElementTree as ET
from decimal import Decimal, InvalidOperation

from einvoice_parser.model import DiscountTerm
from einvoice_parser.result import Finding, FindingCode

EMPTY = ET.Element("none")
"""What a path that finds nothing gives: an element without children, text or attributes."""

MAX_PLACES = 40
"""The most places a number may have before or after its decimal point; more is no amount of an invoice, and
writing it out could take as long as the reader allows."""

_DATE = re.compile(r"(\d{4})-?(\d{2})-?(\d{2})(?:T.*|Z|[+-]\d{2}:\d{2})?")
_SKONTO = re.compile(r"#SKONTO#(?P<terms>[^\n]*?)#(?:\s|$)", re.IGNORECASE)


def local(node: ET.Element) -> str:
	return node.tag.rsplit("}", 1)[-1]


def all_of(node: ET.Element, *path: str) -> list[ET.Element]:
	found = [node]
	for name in path:
		found = [child for item in found for child in item if local(child) == name]
	return found


def find(node: ET.Element, *path: str) -> ET.Element:
	found = all_of(node, *path)
	return found[0] if found else EMPTY


def collapse(text: str | None) -> str:
	return " ".join((text or "").split())


def text(node: ET.Element, *path: str) -> str:
	"""The text of the first element of the path, its whitespace collapsed."""
	return collapse(find(node, *path).text)


def block(node: ET.Element, *path: str) -> str:
	"""A text of several lines: the words of each line kept apart by one space, the lines by a line break, empty
	lines left out."""
	lines = [collapse(line) for line in (find(node, *path).text or "").splitlines()]
	return "\n".join(line for line in lines if line)


def attribute(node: ET.Element, name: str) -> str:
	return (node.get(name) or "").strip()


def first(values: list[str]) -> str:
	"""The first value that is not empty."""
	return next((value for value in values if value), "")


def number(value: str) -> Decimal | None:
	"""A decimal number of the document, exact; None for what is none, NaN, an infinity, or a number with more
	than MAX_PLACES places."""
	try:
		found = Decimal(value.strip())
	except InvalidOperation:
		return None
	if not found.is_finite():
		return None
	after_point = len(found.as_tuple().digits) - 1 - found.adjusted()
	if max(found.adjusted() + 1, after_point) > MAX_PLACES:
		return None
	return found


def iso_date(value: str) -> datetime.date | None:
	"""A date written YYYY-MM-DD or YYYYMMDD, with a time or a zone after it or not; None for anything else."""
	found = _DATE.fullmatch(value.strip())
	if not found:
		return None
	try:
		return datetime.date(*(int(part) for part in found.groups()))
	except ValueError:
		return None


def cii_date(node: ET.Element, *path: str) -> datetime.date | None:
	"""A CII date (udt:DateTimeString) of format 102 (YYYYMMDD) or, without a format, a plain date."""
	holder = find(find(node, *path), "DateTimeString")
	if holder is EMPTY or attribute(holder, "format") not in ("", "102"):
		return None
	return iso_date(holder.text or "")


class Findings:
	"""The findings of one reading, collected while the format reads its numbers."""

	def __init__(self) -> None:
		self.items: list[Finding] = []

	def add(self, code: FindingCode, where: str = "", value: str = "") -> None:
		self.items.append(Finding(code, where, value))

	def number(self, value: str, where: str) -> Decimal | None:
		"""An amount, quantity or rate; one that is no number is None and a finding."""
		if not value.strip():
			return None
		found = number(value)
		if found is None:
			self.add(FindingCode.UNREADABLE_AMOUNT, where, value.strip())
		return found


def _term(line: str) -> DiscountTerm | None:
	"""The early payment discount of a line like ``#SKONTO#TAGE=14#PROZENT=2.00#BASISBETRAG=100.00#``, with a
	decimal point or comma; None for any other line and for one whose values are no numbers."""
	match = _SKONTO.search(line + " ")
	if not match:
		return None
	values = {
		key.strip().upper(): value.strip().replace(",", ".")
		for key, value in (part.split("=", 1) for part in match["terms"].split("#") if "=" in part)
	}
	read = {
		key: number(values[key]) if values.get(key) else None for key in ("TAGE", "PROZENT", "BASISBETRAG")
	}
	if any(values.get(key) and read[key] is None for key in read):
		return None
	return DiscountTerm(days=read["TAGE"], percent=read["PROZENT"], base_amount=read["BASISBETRAG"])


def payment_terms(terms: str) -> tuple[str, tuple[DiscountTerm, ...]]:
	"""The payment terms without their lines of early payment discount, and the discounts those lines give. A line
	that does not read stays in the terms."""
	kept: list[str] = []
	found: list[DiscountTerm] = []
	for line in terms.splitlines():
		term = _term(line)
		if term is None:
			kept.append(line)
		else:
			found.append(term)
	return "\n".join(kept), tuple(found)
