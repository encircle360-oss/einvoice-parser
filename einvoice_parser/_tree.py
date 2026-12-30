"""Reading a parsed document, shared by the formats: elements by their local names, so that a prefix other than
the usual one reads the same; texts, numbers and dates as the model holds them; the findings of a reading; and the
payment terms of the German CIUS.

Every regular expression here is anchored and has no nested or overlapping repetition, so it runs in linear time
on any input; the payment terms are split by hand."""

import datetime
import re
import weakref
import xml.etree.ElementTree as ET
from decimal import Decimal

from einvoice_parser.model import Address, DiscountTerm
from einvoice_parser.result import Finding, FindingCode

EMPTY = ET.Element("none")
"""What a path that finds nothing gives: an element without children, text or attributes."""

MAX_PLACES = 40
"""The most digits a number may have before or after its decimal point; more is no amount of an invoice."""

_NUMBER = re.compile(r"[+-]?([0-9]*)(?:\.([0-9]*))?")
_DATE = re.compile(r"([0-9]{4})-?([0-9]{2})-?([0-9]{2})(?:T.*|Z|[+-][0-9]{2}:[0-9]{2})?", re.DOTALL)
_SKONTO = "#SKONTO#"
_SKONTO_KEYS = ("TAGE", "PROZENT", "BASISBETRAG")

# The children of an element by their local name, built once per element, so that a document with very many
# children is not scanned again for every name looked up.
_CHILDREN: weakref.WeakKeyDictionary[ET.Element, dict[str, list[ET.Element]]] = weakref.WeakKeyDictionary()


def local(node: ET.Element) -> str:
	return node.tag.rsplit("}", 1)[-1]


def _children(node: ET.Element, name: str) -> list[ET.Element]:
	index = _CHILDREN.get(node)
	if index is None:
		index = {}
		for child in node:
			index.setdefault(local(child), []).append(child)
		_CHILDREN[node] = index
	return index.get(name, [])


def all_of(node: ET.Element, *path: str) -> list[ET.Element]:
	found = [node]
	for name in path:
		found = [child for item in found for child in _children(item, name)]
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
	"""A decimal number as xs:decimal writes it: an optional sign, ASCII digits and an optional decimal point with
	digits; None for anything else (an exponent, a decimal comma, a digit separator, other digits) and for a number
	with more than MAX_PLACES digits before or after its point."""
	found = _NUMBER.fullmatch(value.strip())
	if not found or not (found[1] or found[2]):
		return None
	if len(found[1]) > MAX_PLACES or len(found[2] or "") > MAX_PLACES:
		return None
	return Decimal(found[0])


def iso_date(value: str) -> datetime.date | None:
	"""A date written YYYY-MM-DD or YYYYMMDD, with a time or a zone after it or not; None for anything else."""
	found = _DATE.fullmatch(value.strip())
	if not found:
		return None
	try:
		return datetime.date(*(int(part) for part in found.groups()))
	except ValueError:
		return None


class Findings:
	"""The findings of one reading, collected while the format reads its values."""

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

	def date(self, value: str, where: str) -> datetime.date | None:
		"""A date; one that is no valid date is None and a finding."""
		if not value.strip():
			return None
		found = iso_date(value)
		if found is None:
			self.add(FindingCode.UNREADABLE_DATE, where, value.strip())
		return found

	def cii_date(self, node: ET.Element, *path: str, where: str) -> datetime.date | None:
		"""A CII date (udt:DateTimeString) of format 102 (YYYYMMDD) or, without a format, a plain date; one in
		another format is None and a finding."""
		holder = find(find(node, *path), "DateTimeString")
		form = attribute(holder, "format")
		if form not in ("", "102") and collapse(holder.text):
			self.add(FindingCode.UNREADABLE_DATE, where, f"{collapse(holder.text)} (format {form})")
			return None
		return self.date(holder.text or "", where) if form in ("", "102") else None

	def address(self, address: Address, where: str) -> Address:
		"""The address; a country that is no code is a finding."""
		if address.country_text and not address.country:
			self.add(FindingCode.INVALID_COUNTRY, f"{where}.country", address.country_text)
		return address


def _skonto_terms(line: str) -> str | None:
	"""The text between ``#SKONTO#`` and the ``#`` that closes it (one followed by whitespace or the end of the
	line); without such a ``#``, the text up to the first whitespace when it names a key of a discount. None for a
	line without the mark."""
	start = line.find("#")
	while start >= 0 and line[start : start + len(_SKONTO)].upper() != _SKONTO:
		start = line.find("#", start + 1)
	if start < 0:
		return None
	rest = line[start + len(_SKONTO) :]
	position = rest.find("#")
	while position >= 0:
		if position + 1 == len(rest) or rest[position + 1].isspace():
			return rest[:position]
		position = rest.find("#", position + 1)
	end = next((index for index, character in enumerate(rest) if character.isspace()), len(rest))
	terms = rest[:end]
	keys = {part.split("=", 1)[0].strip().upper() for part in terms.split("#") if "=" in part}
	return terms if keys & set(_SKONTO_KEYS) else None


def _term(line: str) -> DiscountTerm | None:
	"""The early payment discount of a line like ``#SKONTO#TAGE=14#PROZENT=2.00#BASISBETRAG=100.00#``, with a
	decimal point or comma, the closing ``#`` optional at the end; None for any other line and for one whose values
	are no numbers."""
	terms = _skonto_terms(line)
	if terms is None:
		return None
	values = {
		key.strip().upper(): value.strip().replace(",", ".")
		for key, value in (part.split("=", 1) for part in terms.split("#") if "=" in part)
	}
	read = {key: number(values[key]) if values.get(key) else None for key in _SKONTO_KEYS}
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
