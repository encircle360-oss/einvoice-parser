# Changelog

[Deutsch](CHANGELOG.de.md)

All notable changes to einvoice-parser are recorded in this file. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the versions follow [Semantic Versioning](https://semver.org/spec/v2.0.0.html). The German mirror is [CHANGELOG.de.md](CHANGELOG.de.md); a change is entered in both in the same pull request.

## [Unreleased]

### Added

- UN/CEFACT Cross Industry Invoice is read ([Interface](docs/en/interface.md#cii)): every business term the two readers it replaces read, with raw codes, every preceding invoice, parties with identifiers, schemes, address lines and contact, the party delivered to, lines and adjustments in detail, the VAT breakdown without rows of another tax, the VAT total in the currency of the document apart from the one in the accounting currency, every payee account and means code, the direct debit, and the early payment discounts of the structured terms or of the `#SKONTO#` lines.
- The interface `read(content)`, which answers a `Reading` (the `Document`, its format and profile, its container and its findings) or a `Refusal` with a stable reason code and what was found, never raises (what it does not foresee is the refusal `internal_error`) and touches neither the network nor the file system, and `attached_names(content)` ([Interface](docs/en/interface.md)). Input that is not bytes is refused as `not_bytes`. XML is parsed with expat; a DOCTYPE, a declared encoding the parser cannot read, nesting deeper than 256 elements, more than 500,000 elements and input above 10 MiB are refused. A document without a number or a gross amount, an amount that is no xs:decimal, a date that is no date, a country that is no code, more than 1,000 lines and a profile below EN 16931 are findings beside the data. `Syntax` and `Profile` are string enums with stable values; the profile is looked up in an exact table. Formats are modules registered in one place; ZUGFeRD 1.0 is recognised and refused by name. Lookups and the payment terms take linear time on any input.
- The scaffold of the library: the package `einvoice_parser`, the tests with a gate of 100 % line and branch coverage on Python 3.14, linting with ruff and mypy in strict mode, and the security checks of the CI (secret scan, workflow audit, dependency audit, CodeQL).
