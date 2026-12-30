# Interface

[Deutsch](../de/interface.md)

This page describes what a consumer of the library calls and what it gets back. Everything named here is exported by the package `einvoice_parser`.

## Reading

`read(content)` takes the bytes of a file, an XML document or a PDF with one embedded, and answers one of two things:

- a `Reading`: the `document` (a `Document`), its `format`, its `container` (`"xml"` or `"pdf"`), the name of the embedded `attachment` it was read from (`""` for an XML file), its `findings` and the embedded files `skipped` before it (for a PDF; each a `Skipped` with its name, reason and what was found, no finding, as it says nothing about the document read);
- a `Refusal`: a `reason` (a `Reason`) and what was `found` instead.

It never raises, whatever its input: what the library does not foresee is a refusal `internal_error` that names the error. It touches neither the network nor the file system. The stable surface is what `einvoice_parser.__all__` names and `einvoice_parser.formats`; modules whose names start with an underscore are internal.

```python
import einvoice_parser

result = einvoice_parser.read(content)
if isinstance(result, einvoice_parser.Refusal):
	print(result.reason, result.found)
elif result.findings:
	...  # a strict consumer stops here, a tolerant one reads on
else:
	print(result.document.number, result.document.totals.gross)
```

`attached_names(content)` answers the file names of the additional documents an XML e-invoice says it is sent with (BT-125). An empty tuple stands for an e-invoice that names none and also for whatever `read` refuses; whoever needs to tell them apart calls `read`, which gives the refusal and its reason. It never raises either.

## Refusals

A refusal means there is no document to read. The values of `Reason` are stable; a consumer may store and compare them.

| Reason | When | `found` |
|---|---|---|
| `not_bytes` | not `bytes` or `bytearray` | the type |
| `too_large` | more than `MAX_BYTES` (10 MiB), or XML with more than `MAX_ELEMENTS` (500,000) elements | the size, or the limit |
| `not_xml` | no well-formed XML, or XML in a declared encoding the parser cannot read (a multi-byte encoding such as Shift JIS, a codec that is no text encoding, an unknown name) | the error of the parser |
| `doctype` | an XML document with a DOCTYPE | the name the DOCTYPE declares |
| `too_deep` | elements nested deeper than `MAX_DEPTH` (256) | the limit |
| `not_an_einvoice` | well-formed XML whose root no registered format knows | the root as `{namespace}name` |
| `unsupported_format` | a format the library recognises but does not read | the format and its root |
| `unreadable_pdf` | a PDF that cannot be opened | the error of the PDF library |
| `encrypted_pdf` | a PDF that needs a password to be opened | |
| `no_embedded_xml` | a PDF that carries no embedded file ending in `.xml` | the names of the other embedded files |
| `internal_error` | the library failed in a way it does not foresee; please report it with an invented document | the error |

The root is recognised by its full namespace, not by its local name alone: `<Invoice xmlns="urn:example:other"/>` is no e-invoice.

## Findings

A reading may carry findings: what keeps its data from being complete. The data is there all the same; a value that could not be read is `None`. A strict consumer refuses a reading with findings, a tolerant consumer reads on. Each `Finding` has a `code` (a `FindingCode`), `where` it is in the data and the `value` the document gives there.

| Code | When |
|---|---|
| `incomplete` | the document has neither a number nor a gross amount |
| `unreadable_amount` | an amount, quantity or rate is no decimal as xs:decimal writes it (an optional sign, ASCII digits, an optional point with digits: no exponent, no decimal comma, no digit separator, no other digits), or has more than 40 digits before or after its point |
| `too_many_lines` | more than `MAX_LINES` (1,000) lines; all of them are read |
| `reduced_profile` | the document declares a profile below EN 16931 (MINIMUM or BASIC WL) |
| `unreadable_date` | a date is no valid date (such as `20270230`), or a CII date has a format other than 102 |
| `invalid_country` | a country is no code of two letters; `Address.country` is `""`, `Address.country_text` keeps what the document says |

## The data

`Document` is a tree of frozen dataclasses, the same for every format (`einvoice_parser/model.py`). Texts have their whitespace collapsed and are `""` when the document does not carry them; amounts, quantities and rates are exact `Decimal` values with the places the document gives; dates are `datetime.date`; a party the document does not name is `None`. Codes are kept raw: the document type code of UNTDID 1001, the VAT category of UNTDID 5305, the unit of UN/ECE Recommendation 20 and the payment means of UNTDID 4461, unknown codes included.

## Format and profile

`Reading.format` says what the document is: its `syntax` (`Syntax.CII`, `Syntax.UBL`), the local name of its `root`, the `specification` identifier it declares, as written, and the `profile` that identifier names (a `Profile`, values stable). The profile is looked up in an exact table, made from the specifications of Factur-X 1.0, ZUGFeRD 2.0, XRechnung (KoSIT, versions 1.2 to 3.0) and Peppol BIS Billing 3.0; every profile is read the same way.

| Profile | Specification identifier |
|---|---|
| `en16931` | `urn:cen.eu:en16931:2017`; the early Factur-X form `urn:cen.eu:en16931:2017:compliant:factur-x.eu:1p0:en16931` |
| `basic` | `urn:cen.eu:en16931:2017#compliant#urn:factur-x.eu:1p0:basic`, `urn:cen.eu:en16931:2017#compliant#urn:zugferd.de:2p0:basic`; the early Factur-X form `urn:cen.eu:en16931:2017:compliant:factur-x.eu:1p0:basic` |
| `extended` | `urn:cen.eu:en16931:2017#conformant#urn:factur-x.eu:1p0:extended`, `urn:cen.eu:en16931:2017#conformant#urn:zugferd.de:2p0:extended` |
| `basic-wl` | `urn:factur-x.eu:1p0:basicwl`, `urn:zugferd.de:2p0:basicwl` |
| `minimum` | `urn:factur-x.eu:1p0:minimum`, `urn:zugferd.de:2p0:minimum` |
| `xrechnung` | `urn:cen.eu:en16931:2017#compliant#urn:xeinkauf.de:kosit:xrechnung_<major>.<minor>` (from XRechnung 3.0 on), `urn:cen.eu:en16931:2017#compliant#urn:xoev-de:kosit:standard:xrechnung_<major>.<minor>` (XRechnung 1.2 to 2.3) |
| `xrechnung-extension` | the XRechnung identifier followed by `#conformant#urn:xeinkauf.de:kosit:extension:xrechnung_<major>.<minor>`, or for XRechnung 1.2 to 2.3 by `#conformant#urn:xoev-de:kosit:extension:xrechnung_<major>.<minor>` |
| `peppol-bis-billing-3` | `urn:cen.eu:en16931:2017#compliant#urn:fdc:peppol.eu:2017:poacc:billing:3.0` |
| `unknown` | any other identifier, which stays in `specification` as written |

## CII

`einvoice_parser/formats/cii.py` reads UN/CEFACT Cross Industry Invoice by the paths of the syntax binding of EN 16931. Beyond the business terms it keeps:

- every preceding invoice (BG-3), the sales order and the project reference;
- every party with its identifiers (ID and every GlobalID with its scheme), its legal registration with its scheme, VAT identifier and tax number (schemes VA and FC, in any case), the address lines apart, the country as written and as a validated code, and the contact with person and department; the party delivered to (ShipToTradeParty);
- the lines with the buyer's item identifier, the base quantity of the price, the note, the service period, the order line reference and every allowance and charge in detail;
- the allowances and charges of the document in detail, and the VAT breakdown with the exemption code. A row of `ApplicableTradeTax` whose `TypeCode` is neither empty nor `VAT` is no VAT row and is left out;
- every means code; every payee account a means lists, also one that names only a BIC (`Payment.accounts`), and those with an IBAN or another account number (`Payment.credit_transfers`); mandate, creditor identifier and debited account, and the direct debit they make (`Payment.direct_debit`);
- the early payment discounts: the structured terms (`ApplicableTradePaymentDiscountTerms`) or, without them, the lines `#SKONTO#TAGE=…#PROZENT=…#BASISBETRAG=…#` of the payment terms, with a decimal point or comma; `Payment.terms` is the payment terms without those lines, `Payment.terms_text` the payment terms as written.

A date is read when its format is 102 (YYYYMMDD) or when it has no format; a time or zone after the date is ignored, and a date in another format or that is no valid date is the finding `unreadable_date`. Of two `TaxTotalAmount` (an invoice whose VAT is also stated in the accounting currency), the one whose `currencyID` is the `InvoiceCurrencyCode` is the VAT total (BT-110), the other `Totals.vat_accounting` with its currency (BT-111, BT-6); the standard prescribes no order.

## UBL

`einvoice_parser/formats/ubl.py` reads OASIS UBL 2.1 Invoice and CreditNote by the paths of the syntax binding of EN 16931, into the same model and with the same detail as CII. What differs:

- the name of a party is its registration name, else its trade name; the trade name is kept apart when it differs;
- a PartyIdentification of the scheme `SEPA` (in any case) is no identifier of the party: the first one that is not empty, of the PayeeParty and then of the seller, is the creditor identifier of the payment (BT-90; Peppol BIS Billing 3.0 places it in either, see [PayeeParty](https://docs.peppol.eu/poacc/billing/3.0/syntax/ubl-invoice/cac-PayeeParty/cac-PartyIdentification/cbc-ID/) and [AccountingSupplierParty](https://docs.peppol.eu/poacc/billing/3.0/syntax/ubl-invoice/cac-AccountingSupplierParty/cac-Party/cac-PartyIdentification/cbc-ID/));
- the project reference (BT-11) is ProjectReference, and in a credit note, which has none, the AdditionalDocumentReference whose DocumentTypeCode is `50` ([Peppol BIS Billing 3.0, credit note](https://docs.peppol.eu/poacc/billing/3.0/syntax/ubl-creditnote/cac-AdditionalDocumentReference/cbc-DocumentTypeCode/));
- the VAT identifier is the first CompanyID of the tax scheme `VAT` that is not empty, the tax number the first of any other named scheme, so that an empty later entry cannot blank a value;
- the address lines are StreetName, AdditionalStreetName and AddressLine; the party delivered to is the name of the DeliveryParty with the address of the DeliveryLocation;
- an account is an IBAN when its number has the shape of one, else another account number; every PayeeFinancialAccount is listed, also one without a number, and the bank name is read;
- the payment reference, the mandate and the debited account are the first of all payment means that are given; the due date is DueDate, else the first PaymentDueDate of a means;
- of two TaxTotal (an invoice whose VAT is also stated in the accounting currency), the one whose TaxAmount is in the DocumentCurrencyCode, else the one with the subtotals, is the VAT total (BT-110); the other is `Totals.vat_accounting` with its currency (BT-111, BT-6). The standard prescribes no order.

## PDF

Bytes are a PDF when their first 1,024 bytes hold the mark `%PDF-`, unless they start as XML does (after an optional byte order mark and whitespace); every other input is parsed as XML. From a PDF (`einvoice_parser/_pdf.py`):

- the name tree of the embedded files is walked by hand: no node twice, at most 32 levels deep and 10,000 nodes, so that a tree that loops or nests without end is read as far as it goes;
- a file is named by its key in the name tree, its `/F` and its `/UF`; it is taken when one of them ends in `.xml`, in any case, and ranked by the best of them: first the names the hybrid formats use, in the order `factur-x.xml`, `zugferd-invoice.xml`, `xrechnung.xml`, `ubl-invoice.xml` (compared by the base name, so `dir/xrechnung.xml` counts), then any other; `Reading.attachment` is the name that matched. At most `MAX_EMBEDDED` (20) files in all are tried, also when many carry one name;
- they are decoded one at a time and never beyond `MAX_BYTES`: a file whose declared size (`/Params /Size`) is beyond it is refused without being decoded, and the size each step will produce is bounded before the step runs. `FlateDecode` (with the PNG predictors for 1, 2, 4, 8 or 16 bits per component and the TIFF predictor for 8; the TIFF predictor for other depths works on single components, not on bytes, and is `unreadable_pdf`), `RunLengthDecode`, `ASCIIHexDecode`, `ASCII85Decode` and an identity `Crypt` filter are decoded here, chained in any order; null or empty parameters and predictor 1 count as none. Predictor parameters, also those given as references to other objects, are checked against the data first: a row that does not fit the data, a PNG row type outside 0 to 4 or parameters that are no positive integers are `unreadable_pdf`; a short last row stays short. `LZWDecode` is left to the pure-Python decoder of the PDF library, and only when the file declares a size within the limit (without one it is `unreadable_pdf`); its result is checked as well. Every other filter, the image filters `DCTDecode`, `JPXDecode`, `CCITTFaxDecode` and `JBIG2Decode` among them, is `unreadable_pdf` with the filter named in `found`, so that no decoder runs that could start a program or write a file. A file beyond the limit is `too_large`;
- all decoding of one PDF, also of files that fail, is bounded by `MAX_DECODED_PER_PDF` (40 MiB), and the XML parsed of one PDF by `MAX_PARSED_PER_PDF` (20 MiB): room for a large file that is no e-invoice, or one whose data is missing, and an e-invoice after it. A file that no longer fits is listed in `Reading.skipped`, and later, smaller files are still tried;
- the first file that reads without findings is the answer, and so is the first whose findings concern details (`too_many_lines`, `reduced_profile`, `unreadable_date`, `invalid_country`). A reading whose data is missing (`incomplete`, `unreadable_amount`) is kept while later files are tried, and is the answer when none reads better;
- a too large file ranked before the one read is listed in `Reading.skipped`, with its reason; it is no finding;
- when none reads, the refusal of the first one is the answer, with its name in `found`: the first is the XML the hybrid format declares, and a DOCTYPE in it must not be hidden behind a harmless later file;
- a PDF that only restricts printing or copying has an empty user password and is opened with it; one encrypted with AES needs the package `cryptography` for that, and without it is `unreadable_pdf` with a `found` that names the package; one that needs a password is `encrypted_pdf`.

`attached_names` answers nothing for a PDF; it names the documents an XML e-invoice says it is sent with.

## Code lists

`einvoice_parser.codelists` holds the code lists the readers use, as far as they use them: `DOCUMENT_TYPES` (the invoice and credit note types of UNTDID 1001 in the code list of EN 16931, as Peppol BIS Billing 3.0 publishes it, and a few further types e-invoices carry; with `CREDIT_NOTES`), `VAT_CATEGORIES` (UNTDID 5305), `PAYMENT_MEANS` (UNTDID 4461, with `DEBIT_MEANS`, the means 49 and 59 to which EN 16931 ties the direct debit and which `Payment.direct_debit` uses), and `UNITS` and `unit_group` for the units of UN/ECE Recommendation 20 that all name one piece. Each code has the English name of its list. A document keeps every code raw, also one that is not in a table.

## A further format

Each format is a module of `einvoice_parser/formats/` with a `FormatModule` named `FORMAT`: its syntax, a label, the qualified roots it recognises and its `read` function, which gets the root element and a `Findings` and returns the `Document` and the specification identifier. A format module needs nothing but `einvoice_parser.formats` (`FormatModule`, `Reader`, `Findings`) and `einvoice_parser.model`, no internal module. It is registered in `einvoice_parser/formats/__init__.py` by adding it to `REGISTRY`; nothing else changes. A format without a `read` function is recognised and refused with `unsupported_format` and its label; ZUGFeRD 1.0 (namespace `urn:ferd:CrossIndustryDocument:invoice:1p0`) is registered this way.

## Safety

XML is parsed with expat from the standard library. A DOCTYPE is refused as soon as it starts, so no entity, internal or external, is ever declared, expanded or fetched; every encoding expat reads is parsed, so a DOCTYPE in UTF-16 is refused as well. Elements are looked up through an index of each element's children, built once, so that a document with very many children takes no longer than its size. The regular expressions of the library are anchored and have no nested repetition, and the payment terms are split by hand, so that no input makes them take more than linear time.
