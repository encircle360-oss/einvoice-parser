"""The data of an e-invoice, the same for every format.

The tree carries everything a format gives that one of the consumers needs: the business terms of EN 16931 with
their raw codes, and a few things beside them (every means code, the payee accounts as the document lists them,
the payment terms as written). Texts have their whitespace collapsed to single spaces and are "" when the document
does not carry them; a text of several lines keeps its lines. Amounts, quantities and rates are exact `Decimal`
values with the places the document gives, None when the document does not carry them or carries something that is
no number (the reading then has a finding). Dates are `datetime.date`, None when absent or no valid date. A party
the document does not name is None."""

import datetime
import re
from dataclasses import dataclass
from decimal import Decimal

DEBIT_MEANS = ("49", "59")
"""The means codes of UNTDID 4461 that say the invoice is paid by direct debit."""

_COUNTRY = re.compile(r"[A-Za-z]{2}")
_IBAN = re.compile(r"[A-Z]{2}\d{2}[A-Z0-9]{11,30}")


def normalised_iban(text: str) -> str:
	"""An account number without whitespace and in upper case, as an IBAN is compared."""
	return "".join(text.split()).upper()


def is_iban(text: str) -> bool:
	"""Whether a text has the shape of an IBAN: country, check digits and 11 to 30 letters or digits."""
	return bool(_IBAN.fullmatch(normalised_iban(text)))


@dataclass(frozen=True, slots=True)
class Identifier:
	"""An identifier with the scheme the document names for it (ISO 6523 ICD, a VAT scheme …), "" for none."""

	value: str
	scheme: str = ""


@dataclass(frozen=True, slots=True)
class Address:
	"""A postal address: its lines apart (CII LineOne to LineThree; UBL StreetName, AdditionalStreetName,
	AddressLine), postcode, city and the country as the document writes it."""

	line_one: str = ""
	line_two: str = ""
	line_three: str = ""
	postcode: str = ""
	city: str = ""
	country_text: str = ""

	@property
	def country(self) -> str:
		"""The country as an ISO 3166-1 alpha-2 code in upper case, "" when the document gives none or no code."""
		text = self.country_text.strip()
		return text.upper() if _COUNTRY.fullmatch(text) else ""


@dataclass(frozen=True, slots=True)
class Contact:
	person: str = ""
	department: str = ""
	phone: str = ""
	email: str = ""


@dataclass(frozen=True, slots=True)
class Party:
	"""A party: the seller, the buyer, the payee or the party delivered to. ``identifiers`` are those of the party
	itself (CII ID and GlobalID, UBL PartyIdentification without the SEPA creditor identifier),
	``legal_registration`` the identifier of its legal registration (BT-30, BT-47, BT-61)."""

	name: str = ""
	trade_name: str = ""
	identifiers: tuple[Identifier, ...] = ()
	legal_registration: Identifier | None = None
	vat_id: str = ""
	tax_number: str = ""
	address: Address = Address()
	contact: Contact = Contact()


@dataclass(frozen=True, slots=True)
class Adjustment:
	"""An allowance or, with ``charge``, a charge of the document (BG-20, BG-21) or of a line (BG-27, BG-28)."""

	charge: bool = False
	amount: Decimal | None = None
	base_amount: Decimal | None = None
	percent: Decimal | None = None
	reason: str = ""
	reason_code: str = ""
	vat_category: str = ""
	vat_rate: Decimal | None = None


@dataclass(frozen=True, slots=True)
class Line:
	"""A line (BG-25): ``unit`` is the code of UN/ECE Recommendation 20 the document gives,
	``price_base_quantity`` the quantity ``unit_price`` is for, and ``vat_category`` the code of UNTDID 5305."""

	position: str = ""
	item: str = ""
	description: str = ""
	seller_item_id: str = ""
	buyer_item_id: str = ""
	quantity: Decimal | None = None
	unit: str = ""
	unit_price: Decimal | None = None
	price_base_quantity: Decimal | None = None
	net: Decimal | None = None
	vat_category: str = ""
	vat_rate: Decimal | None = None
	note: str = ""
	adjustments: tuple[Adjustment, ...] = ()
	period_start: datetime.date | None = None
	period_end: datetime.date | None = None
	order_line_reference: str = ""


@dataclass(frozen=True, slots=True)
class VatRow:
	"""A row of the VAT breakdown (BG-23)."""

	category: str = ""
	rate: Decimal | None = None
	taxable_amount: Decimal | None = None
	tax_amount: Decimal | None = None
	exemption_reason: str = ""
	exemption_code: str = ""


@dataclass(frozen=True, slots=True)
class Totals:
	"""The document totals (BG-22). ``vat`` is the VAT total in the currency of the document (BT-110);
	``vat_accounting`` the VAT total in the accounting currency (BT-111), when the document gives one, with
	``vat_accounting_currency`` (BT-6)."""

	lines_net: Decimal | None = None
	allowances: Decimal | None = None
	charges: Decimal | None = None
	net: Decimal | None = None
	vat: Decimal | None = None
	gross: Decimal | None = None
	prepaid: Decimal | None = None
	rounding: Decimal | None = None
	due: Decimal | None = None
	vat_accounting: Decimal | None = None
	vat_accounting_currency: str = ""


@dataclass(frozen=True, slots=True)
class Account:
	"""An account to pay to (BG-17) as a payment means names it: an ``iban`` or another ``account`` number, the
	``bic``, the ``holder`` and the ``bank``. An entry may carry no number at all (only a BIC, or an empty UBL
	PayeeFinancialAccount); `Payment.credit_transfers` leaves those out."""

	iban: str = ""
	account: str = ""
	bic: str = ""
	holder: str = ""
	bank: str = ""


@dataclass(frozen=True, slots=True)
class DirectDebit:
	"""A direct debit (BG-19): the mandate, the creditor identifier and the account that is debited."""

	mandate: str = ""
	creditor_id: str = ""
	debited_account: str = ""


@dataclass(frozen=True, slots=True)
class DiscountTerm:
	"""An early payment discount: ``percent`` or ``amount`` off ``base_amount`` when paid within ``days`` or until
	``until``; from the structured terms of CII or from a line ``#SKONTO#TAGE=14#PROZENT=2.00#`` of the payment
	terms, as the German CIUS writes it."""

	days: Decimal | None = None
	percent: Decimal | None = None
	base_amount: Decimal | None = None
	amount: Decimal | None = None
	until: datetime.date | None = None


@dataclass(frozen=True, slots=True)
class Payment:
	"""The payment instructions (BG-16) and terms. ``means_codes`` are the codes of every payment means in order,
	"" for a means without one; ``terms_text`` are the payment terms as written, ``terms`` the same without the
	lines that `discounts` were read from. ``mandate``, ``creditor_id`` and ``debited_account`` are what the
	document says, whatever the means; `direct_debit` says whether that is a direct debit."""

	means_codes: tuple[str, ...] = ()
	means_text: str = ""
	reference: str = ""
	terms: str = ""
	terms_text: str = ""
	due_date: datetime.date | None = None
	accounts: tuple[Account, ...] = ()
	mandate: str = ""
	creditor_id: str = ""
	debited_account: str = ""
	discounts: tuple[DiscountTerm, ...] = ()

	@property
	def means_code(self) -> str:
		"""The code of the first payment means, "" when there is none."""
		return self.means_codes[0] if self.means_codes else ""

	@property
	def credit_transfers(self) -> tuple[Account, ...]:
		"""The accounts that carry a number: an IBAN or another account number."""
		return tuple(account for account in self.accounts if account.iban or account.account)

	@property
	def direct_debit(self) -> DirectDebit | None:
		"""The direct debit, when the document names a mandate or a debited account, or a creditor identifier and
		its first means is a direct debit. The seller carries its creditor identifier in every invoice, so that
		alone says nothing."""
		if not (
			self.mandate or self.debited_account or (self.creditor_id and self.means_code in DEBIT_MEANS)
		):
			return None
		return DirectDebit(self.mandate, self.creditor_id, self.debited_account)


@dataclass(frozen=True, slots=True)
class Preceding:
	"""A preceding invoice (BG-3)."""

	number: str = ""
	date: datetime.date | None = None


@dataclass(frozen=True, slots=True)
class Document:
	"""The data of one e-invoice. ``type_code`` is the code of UNTDID 1001 as the document gives it, unknown codes
	included; ``attached_names`` are the file names of the additional documents it is sent with (BT-125)."""

	type_code: str = ""
	number: str = ""
	issue_date: datetime.date | None = None
	currency: str = ""
	buyer_reference: str = ""
	order_reference: str = ""
	sales_order_reference: str = ""
	contract_reference: str = ""
	project_reference: str = ""
	preceding: tuple[Preceding, ...] = ()
	delivery_date: datetime.date | None = None
	period_start: datetime.date | None = None
	period_end: datetime.date | None = None
	seller: Party | None = None
	buyer: Party | None = None
	payee: Party | None = None
	delivery: Party | None = None
	lines: tuple[Line, ...] = ()
	adjustments: tuple[Adjustment, ...] = ()
	vat: tuple[VatRow, ...] = ()
	totals: Totals = Totals()
	payment: Payment = Payment()
	notes: tuple[str, ...] = ()
	attached_names: tuple[str, ...] = ()
