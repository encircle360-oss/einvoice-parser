# Changelog

[Deutsch](CHANGELOG.de.md)

All notable changes to einvoice-parser are recorded in this file. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the versions follow [Semantic Versioning](https://semver.org/spec/v2.0.0.html). The German mirror is [CHANGELOG.de.md](CHANGELOG.de.md); a change is entered in both in the same pull request.

## [Unreleased]

### Added

- An e-invoice embedded in a PDF is read ([Interface](docs/en/interface.md#pdf)): the embedded XML files with the names of the hybrid formats first, at most 20, the first that is an e-invoice wins and, when none is, the refusal of the first; each embedded file is limited to 10 MiB on its own; a PDF that only restricts printing or copying is opened with its empty user password, one that needs a password is refused. Bytes are a PDF when their first 1,024 bytes hold the mark of one and they do not start as XML.
- OASIS UBL 2.1 Invoice and CreditNote are read into the same model with the same detail as CII ([Interface](docs/en/interface.md#ubl)): the SEPA creditor identifier apart from the identifiers of the party, the first non-empty VAT identifier and tax number, the party delivered to, every payee account with its bank name, and the first payment reference, mandate and debited account that are given.
- UN/CEFACT Cross Industry Invoice is read ([Interface](docs/en/interface.md#cii)): every business term the two readers it replaces read, with raw codes, every preceding invoice, parties with identifiers, schemes, address lines and contact, the party delivered to, lines and adjustments in detail, the VAT breakdown without rows of another tax, every payee account and means code, the direct debit, and the early payment discounts of the structured terms or of the `#SKONTO#` lines.
- The interface `read(content)`, which answers a `Reading` (the `Document`, its format and profile, its container and its findings) or a `Refusal` with a stable reason code and what was found, never raises on its input and touches neither the network nor the file system, and `attached_names(content)` ([Interface](docs/en/interface.md)). XML is parsed with expat; a DOCTYPE, nesting deeper than 256 elements and input above 10 MiB are refused. A document without a number or a gross amount, an amount that is no number, more than 1,000 lines and a profile below EN 16931 are findings beside the data. Formats are modules registered in one place; ZUGFeRD 1.0 is recognised and refused by name.
- The scaffold of the library: the package `einvoice_parser`, the tests with a gate of 100 % line and branch coverage on Python 3.14, linting with ruff and mypy in strict mode, and the security checks of the CI (secret scan, workflow audit, dependency audit, CodeQL).
