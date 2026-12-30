<div align="center">

# einvoice-parser

**Reads e-invoices into exact data: UN/CEFACT CII and UBL, as XML or embedded in a PDF, with findings for an imperfect document and a stable reason for everything it refuses.**

Part of [ERP-Germany](https://github.com/encircle360-oss/erp-germany), the free ERP for German companies, built on ERPNext.

[![Tests](https://github.com/encircle360-oss/einvoice-parser/actions/workflows/tests.yml/badge.svg)](https://github.com/encircle360-oss/einvoice-parser/actions/workflows/tests.yml)
[![Linters](https://github.com/encircle360-oss/einvoice-parser/actions/workflows/linters.yml/badge.svg)](https://github.com/encircle360-oss/einvoice-parser/actions/workflows/linters.yml)
[![Security](https://github.com/encircle360-oss/einvoice-parser/actions/workflows/security.yml/badge.svg)](https://github.com/encircle360-oss/einvoice-parser/actions/workflows/security.yml)
[![Last commit](https://img.shields.io/github/last-commit/encircle360-oss/einvoice-parser?label=Last%20commit)](https://github.com/encircle360-oss/einvoice-parser/commits/main)
[![License](https://img.shields.io/github/license/encircle360-oss/einvoice-parser?label=License)](LICENSE)
[![Python 3.14](https://img.shields.io/badge/Python-3.14-3776AB)](https://www.python.org/)
[![Matrix](https://img.shields.io/badge/Matrix-Join%20Chat-0dbd8b?logo=matrix&logoColor=white)](https://matrix.to/#/#oss:encircle360.com)

[Status](#status) · [Installation](#installation) · [Documentation](#documentation) · [Contributing](#contributing-and-community) · [Deutsch](README.de.md)

</div>

> **Status: in development, no release yet.** The interface and the data model may still change before the first release. [More on the status](#status)

## What it does

einvoice-parser is a plain Python library without a framework. It takes the bytes of a file, an e-invoice as XML or a PDF that carries one, and answers either the read document or a refusal with a stable reason code. It never raises on its input and never touches the network or the file system.

It is the one e-invoice reader of the apps of ERP-Germany: Bankbote shows the data of an e-invoice beside a bank booking, and the documents pack of Automatisierungsbote compares an e-invoice with a reading of the printed document. The library replaces the reader each of them carries today.

The name of the library names no standard on purpose: each format is a module of its own, registered in one place, so that a further format is a new module and not a change of the others.

## Status

In development, with no release yet. The library reads UN/CEFACT CII and OASIS UBL, as XML or embedded in a PDF, through the interface `read` with its stable reason codes and findings, and names the codes it reads in its code lists; ZUGFeRD 1.0 is recognised and refused by name. The package is covered by its tests to 100 % of lines and branches and checked with ruff and mypy in strict mode.

## Requirements

- Python 3.14

## Installation

There is no release yet. Until there is one, the library is installed from the repository at a commit, later at a tag:

```sh
pip install "einvoice-parser @ git+https://github.com/encircle360-oss/einvoice-parser@<commit>"
```

Every change of the package that reaches `main` raises its version (`0.1.0.devN`), so pointing an existing installation at a newer commit with the same command installs the newer version. An installation of a commit from before that rule (version `0.1.0.dev0`) is replaced with `pip install --force-reinstall --no-deps "einvoice-parser @ git+https://github.com/encircle360-oss/einvoice-parser@<commit>"`.

## Usage

```python
import einvoice_parser

result = einvoice_parser.read(content)  # the bytes of an XML file or of a PDF
if isinstance(result, einvoice_parser.Refusal):
	print(result.reason, result.found)  # such as "not_an_einvoice" and the root that was found
elif result.findings:
	...  # a strict consumer stops here, a tolerant one reads on
else:
	print(result.document.number, result.document.totals.gross)
```

What `read` answers, every reason code and every finding are described under [Interface](docs/en/interface.md). The stable surface of the library is what `einvoice_parser.__all__` names, together with `einvoice_parser.formats` for registering a format; modules whose names start with an underscore are internal and may change at any time.

## Supported formats and profiles

| Format | Root (namespace) | Documents | State |
|---|---|---|---|
| UN/CEFACT Cross Industry Invoice (CII), as EN 16931, XRechnung, ZUGFeRD 2 and Factur-X use it | `CrossIndustryInvoice` (`urn:un:unece:uncefact:data:standard:CrossIndustryInvoice:100`) | invoice, credit note and every other document type code | read |
| OASIS UBL 2.1, as EN 16931, XRechnung and Peppol BIS Billing use it | `Invoice` (`urn:oasis:names:specification:ubl:schema:xsd:Invoice-2`), `CreditNote` (`urn:oasis:names:specification:ubl:schema:xsd:CreditNote-2`) | invoice and credit note | read |
| ZUGFeRD 1.0 | `CrossIndustryDocument` (`urn:ferd:CrossIndustryDocument:invoice:1p0`) | | recognised, refused with `unsupported_format` |

Each of them is read as an XML file or embedded in a PDF, under the names the hybrid formats use (`factur-x.xml`, `zugferd-invoice.xml`, `xrechnung.xml`, `ubl-invoice.xml`) or any other name ending in `.xml`. Every profile of a format that is read is read the same way; the profile is reported beside the data:

| Profile | Specification identifier ends in or contains | Note |
|---|---|---|
| EN 16931 | `urn:cen.eu:en16931:2017` | |
| XRechnung | `xrechnung` | the extension of XRechnung as `xrechnung-extension` |
| Peppol BIS Billing 3.0 | `peppol.eu:2017:poacc:billing` | |
| BASIC, EXTENDED of ZUGFeRD 2 and Factur-X | `:basic`, `:extended` | |
| MINIMUM, BASIC WL of ZUGFeRD 2 and Factur-X | `:minimum`, `:basicwl` | read, with the finding `reduced_profile` |

## Interplay with the apps

The model of `read` is the contract. The library knows no app: each app of ERP-Germany that reads e-invoices shapes the model into the data it stores, in its own code. `einvoice_parser.codelists` names the codes of the lists the readers use (document types, VAT categories, payment means, the units of a piece) in the English of the lists; the words an app shows are the app's.

## What it deliberately does not do

- **No writing.** It reads e-invoices; it does not create or change them.
- **No validation service.** It does not check a document against the schemas or the Schematron rules of a standard; it reads what is there and reports what keeps the data from being complete.
- **No network and no file system.** It takes bytes and returns data; it opens no file, fetches no schema and resolves no entity.

## Dependencies

- **pypdf**, the PDF library both readers it replaces already use, to open a PDF and find the XML it carries. The library decodes the embedded files itself (Flate, RunLength, ASCIIHex, ASCII85, the PNG and TIFF predictors) with a bound on their size; of pypdf's decoders only its LZW decoder, written in Python, runs, and only for a file that declares a size within the limit. No image decoder runs, so no program is started and no file is written. Asked for as `>=6.21.4,<8`, so that it resolves beside the exact pin of Frappe 16.
- **cryptography**, with which pypdf decrypts AES-encrypted PDFs: a PDF that only restricts printing or copying is encrypted, often with AES, and has an empty user password, so its e-invoice is readable. Without the package such a PDF is refused as `unreadable_pdf`, and `found` names the package. Frappe installs it anyway.

The XML is parsed with expat from the standard library.

## Documentation

- [Interface](docs/en/interface.md)
- [Changelog](CHANGELOG.md)
- [Disclaimer](docs/disclaimer.md)

## Contributing and community

Issues and pull requests are welcome; see [CONTRIBUTING.md](CONTRIBUTING.md) and, for coding agents, [AGENTS.md](AGENTS.md). Security issues go through [SECURITY.md](SECURITY.md), not a public issue.

For questions and exchange with maintainers and users there is the Matrix room [#oss:encircle360.com](https://matrix.to/#/#oss:encircle360.com).

Who uses the projects is listed at ERP-Germany under [Used by](https://github.com/encircle360-oss/erp-germany/blob/main/ADOPTERS.md).

## Support and professional services

- **Issues:** [problems and wishes](https://github.com/encircle360-oss/einvoice-parser/issues)
- **Matrix:** [#oss:encircle360.com](https://matrix.to/#/#oss:encircle360.com)
- **Professional support** for introduction, operation and integration: **hello@encircle360.com**

## Disclaimer

einvoice-parser comes without any warranty and, as far as the law allows, without liability (sections 15 and 16 of the [licence](LICENSE)). It is software, not legal or tax advice. Whoever uses the data it reads remains responsible for what they do with it, for every booking and every payment. What that means in detail is in the [disclaimer](docs/disclaimer.md).

## Licence

einvoice-parser is free software under the [GNU Affero General Public License v3.0 or later](LICENSE) (AGPL-3.0-or-later), by encircle360 GmbH and all contributors.

Introduction, operation and support: [encircle360.com](https://encircle360.com/?ref=einvoice-parser)
