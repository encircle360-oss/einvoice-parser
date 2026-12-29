# Views for the apps

[Deutsch](../de/views.md)

The full result of `read` serves any consumer. Two apps of ERP-Germany store e-invoice data in shapes of their own, and their code and stored data should not change when they switch to the library. For them the library has two views, pure functions of the result in `einvoice_parser.views`. Each answers a pair: the data and `""`, or `None` and a reason in the words of its consumer.

## document_data: Bankbote

`document_data(result)` gives the plain dict of Bankbote's `DocumentData` exactly as Bankbote's reconciliation module answered it: `source` `"e_invoice"`, `syntax` (`"cii"`, `"ubl"`), `container` (`"xml"`, `"pdf"`), the raw codes with the words Bankbote translates (`type`, `unit_word`, `vat_category_word`, `category_word`, `means`), amounts as texts with at least two places, quantities and rates with their places, ISO dates, parties with `identifiers` and `legal_id` as `"scheme: value"`, address lines and a validated country, IBANs in groups of four, the percentage of a line adjustment where it comes out exact, the sums of the line adjustments, `None` for a party the document does not name and for a payment without a direct debit.

```python
from typing import NamedTuple

import einvoice_parser
from einvoice_parser.views import document_data


class Result(NamedTuple):
	data: dict | None
	reason: str


def read(content: bytes) -> Result:
	return Result(*document_data(einvoice_parser.read(content)))
```

The view is strict, as Bankbote was. Its reasons are the ten of `REASONS`:

| The library answers | The view answers |
|---|---|
| a refusal `too_large`, `not_xml`, `doctype`, `not_an_einvoice`, `unreadable_pdf`, `encrypted_pdf`, `no_embedded_xml` | the same reason |
| a refusal `too_deep` | `not_xml` |
| a refusal `unsupported_format` | `not_an_einvoice` |
| a reading with the finding `unreadable_amount`, else `too_many_lines`, else `incomplete` | that reason, no data |
| a reading with no finding or only `reduced_profile` | the data |

## structure: the documents pack of Automatisierungsbote

`structure(result)` gives the full structure of the pack's `schema.SPEC` (every section, list and field; `addressee`, `documents`, `uncertain`, `status_text` and `role` empty, as only a reading of the printed document fills them) and `_meta` with `syntax` (`"CII"`, `"UBL"`), `type_code`, `means_codes`, `means_undefined` and, for an XML embedded in a PDF, `attachment`. Every value is a string; amounts are plain decimals with their sign and places, the codes are mapped to the words of `DOCUMENT_TYPES`, `VAT_CATEGORIES` and `PAYMENT_MEANS`, `payment.status` is `paid` or `debit_announced` as the pack derived it. `unit_group(code)` is the pack's grouping of the unit codes of a piece.

The view is tolerant, as the pack was: findings do not refuse, and a value that could not be read is `""`. Its reasons are the seven of `REASONS`: `too_deep` becomes `not_xml`, `unsupported_format` becomes `not_an_einvoice`, every other refusal keeps its reason.

## What changes against the readers they replace

These follow from the decisions taken for the one reader; everything else is unchanged.

For both views:

- A PDF that only restricts printing or copying is read (Bankbote refused every encrypted PDF).
- When a PDF holds several XML files and none reads, the reason of the first one is the answer (Bankbote answered the last); the first 20 XML files are looked at after ranking, so many other attachments do not hide the XML.
- Bytes are a PDF when the mark `%PDF-` is in their first 1,024 bytes and they do not start as XML.
- Nesting deeper than 256 elements is refused (`not_xml`).
- `#SKONTO#` lines read with a decimal comma and in small letters; a time after a date is accepted; a CII tax scheme is matched in any case; a UBL tax number is the first non-empty CompanyID of a named scheme other than VAT, the VAT identifier the first non-empty one; the UBL creditor identifier is the first SEPA identifier in any case; the UBL due date falls back to the PaymentDueDate of any payment means; the UBL payment reference, mandate and debited account are the first given across all means.

For `document_data`:

- The VAT breakdown leaves out a CII row whose `TypeCode` is neither empty nor `VAT`.
- In a PDF, the first embedded XML that is an e-invoice is read even when it has a refusing finding; the view then refuses it, where Bankbote went on to the next embedded file.

For `structure`:

- Texts have their whitespace collapsed to single spaces, and the payment terms keep their lines without empty ones; the pack compares values without regard to whitespace.
- The root is recognised by its full namespace: an `Invoice` in another namespace is `not_an_einvoice`.
- Every input that is no PDF is parsed as XML: bytes that are neither are `not_xml` (the pack said `not_an_einvoice`), XML in UTF-16 is read and a DOCTYPE in it refused; a value that is not bytes is `too_large` instead of an exception.
- The discount fields come from the first discount term, which in CII may be a structured term, and `discount_amount` and `discount_date` are filled.
- `customer_number` and the payee's `identifier` are the first identifier of the party without a SEPA creditor identifier; the UBL `bank_name` is read; the address line 2 of a UBL delivery address includes its AddressLine.

## How the views are proven

The test files of both readers run against the views with only their imports changed (`tests/test_view_document_data.py`, `tests/test_view_structure.py`, through the app-shaped modules in `tests/apps/`), apart from the cases the decisions above change, which are adapted and say so. Bankbote's tests of its derived values (the percentage of a line adjustment, the line sums) are in `tests/test_view_derived.py`.
