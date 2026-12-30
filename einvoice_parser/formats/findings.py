"""The findings collector a format module reads its values through; part of the stable surface of
`einvoice_parser.formats`."""

import datetime
import xml.etree.ElementTree as ET
from decimal import Decimal

from einvoice_parser._tree import attribute, collapse, find, iso_date, number
from einvoice_parser.model import Address
from einvoice_parser.result import Finding, FindingCode


class Findings:
	"""The findings of one reading, which a format module collects while it reads its values: an amount, date or
	country that is not one is left out of the data and recorded here, so that nothing is dropped silently. A format
	module gets one from the library and may also `add` findings of its own."""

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
