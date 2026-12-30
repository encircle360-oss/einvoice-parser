<div align="center">

# einvoice-parser

**Liest E-Rechnungen in exakte Daten: UN/CEFACT CII und UBL, als XML oder in eine PDF eingebettet, mit Befunden für ein unvollkommenes Dokument und einem festen Grund für alles, was es ablehnt.**

Bestandteil von [ERP-Germany](https://github.com/encircle360-oss/erp-germany), dem freien ERP für deutsche Unternehmen auf Basis von ERPNext.

[![Tests](https://github.com/encircle360-oss/einvoice-parser/actions/workflows/tests.yml/badge.svg)](https://github.com/encircle360-oss/einvoice-parser/actions/workflows/tests.yml)
[![Linters](https://github.com/encircle360-oss/einvoice-parser/actions/workflows/linters.yml/badge.svg)](https://github.com/encircle360-oss/einvoice-parser/actions/workflows/linters.yml)
[![Security](https://github.com/encircle360-oss/einvoice-parser/actions/workflows/security.yml/badge.svg)](https://github.com/encircle360-oss/einvoice-parser/actions/workflows/security.yml)
[![Letzter Commit](https://img.shields.io/github/last-commit/encircle360-oss/einvoice-parser?label=Letzter%20Commit)](https://github.com/encircle360-oss/einvoice-parser/commits/main)
[![Lizenz](https://img.shields.io/github/license/encircle360-oss/einvoice-parser?label=Lizenz)](LICENSE)
[![Python 3.14](https://img.shields.io/badge/Python-3.14-3776AB)](https://www.python.org/)
[![Matrix](https://img.shields.io/badge/Matrix-Chat%20beitreten-0dbd8b?logo=matrix&logoColor=white)](https://matrix.to/#/#oss:encircle360.com)

[Stand](#stand) · [Installation](#installation) · [Dokumentation](#dokumentation) · [Mitwirken](#mitwirken-und-community) · [English](README.md)

</div>

> **Stand: in Entwicklung, noch kein Release.** Die Schnittstelle und das Datenmodell können sich vor dem ersten Release noch ändern. [Mehr zum Stand](#stand)

## Was es macht

einvoice-parser ist eine schlichte Python-Bibliothek ohne Framework. Sie nimmt die Bytes einer Datei, eine E-Rechnung als XML oder eine PDF, die eine trägt, und antwortet entweder mit dem gelesenen Dokument oder mit einer Ablehnung und einem festen Grund. Sie wirft bei keiner Eingabe eine Ausnahme und greift weder auf das Netz noch auf das Dateisystem zu.

Sie ist der eine E-Rechnungsleser der Apps von ERP-Germany: Bankbote zeigt die Daten einer E-Rechnung neben einer Bankbuchung, und das Belegpaket von Automatisierungsbote vergleicht eine E-Rechnung mit einer Lesung des gedruckten Dokuments. Die Bibliothek ersetzt den Leser, den jede der beiden heute mitbringt.

Der Name der Bibliothek nennt mit Absicht keinen Standard: Jedes Format ist ein eigenes Modul, an einer Stelle registriert, sodass ein weiteres Format ein neues Modul ist und keine Änderung der anderen.

## Stand

In Entwicklung, noch ohne Release. Die Bibliothek liest UN/CEFACT CII und OASIS UBL, als XML oder in eine PDF eingebettet, über die Schnittstelle `read` mit ihren festen Gründen und Befunden, und nennt die Codes, die sie liest, in ihren Codelisten; ZUGFeRD 1.0 wird erkannt und mit Namen abgelehnt. Das Paket ist durch seine Tests zu 100 % der Zeilen und Zweige abgedeckt und mit ruff und mypy im strengen Modus geprüft.

## Voraussetzungen

- Python 3.14

## Installation

Es gibt noch kein Release. Bis es eines gibt, wird die Bibliothek aus dem Repository an einem Commit installiert, später an einem Tag:

```sh
pip install "einvoice-parser @ git+https://github.com/encircle360-oss/einvoice-parser@<commit>"
```

Jede Änderung des Pakets, die `main` erreicht, hebt seine Version (`0.1.0.devN`), sodass eine bestehende Installation mit demselben Befehl auf einen neueren Commit die neuere Version installiert. Eine Installation eines Commits von vor dieser Regel (Version `0.1.0.dev0`) wird mit `pip install --force-reinstall --no-deps "einvoice-parser @ git+https://github.com/encircle360-oss/einvoice-parser@<commit>"` ersetzt.

## Verwendung

```python
import einvoice_parser

result = einvoice_parser.read(content)  # die Bytes einer XML-Datei oder einer PDF
if isinstance(result, einvoice_parser.Refusal):
	print(result.reason, result.found)  # etwa "not_an_einvoice" und die gefundene Wurzel
elif result.findings:
	...  # ein strenger Nutzer hört hier auf, ein toleranter liest weiter
else:
	print(result.document.number, result.document.totals.gross)
```

Was `read` antwortet, jeder Grund und jeder Befund steht unter [Schnittstelle](docs/de/interface.md). Die feste Oberfläche der Bibliothek ist, was `einvoice_parser.__all__` nennt, dazu `einvoice_parser.formats` zum Registrieren eines Formats; Module, deren Namen mit einem Unterstrich beginnen, sind intern und können sich jederzeit ändern.

## Unterstützte Formate und Profile

| Format | Wurzel (Namensraum) | Dokumente | Stand |
|---|---|---|---|
| UN/CEFACT Cross Industry Invoice (CII), wie EN 16931, XRechnung, ZUGFeRD 2 und Factur-X sie nutzen | `CrossIndustryInvoice` (`urn:un:unece:uncefact:data:standard:CrossIndustryInvoice:100`) | Rechnung, Gutschrift und jeder andere Dokumentart-Code | gelesen |
| OASIS UBL 2.1, wie EN 16931, XRechnung und Peppol BIS Billing sie nutzen | `Invoice` (`urn:oasis:names:specification:ubl:schema:xsd:Invoice-2`), `CreditNote` (`urn:oasis:names:specification:ubl:schema:xsd:CreditNote-2`) | Rechnung und Gutschrift | gelesen |
| ZUGFeRD 1.0 | `CrossIndustryDocument` (`urn:ferd:CrossIndustryDocument:invoice:1p0`) | | erkannt, abgelehnt mit `unsupported_format` |

Jedes davon wird als XML-Datei oder in eine PDF eingebettet gelesen, unter den Namen der hybriden Formate (`factur-x.xml`, `zugferd-invoice.xml`, `xrechnung.xml`, `ubl-invoice.xml`) oder jedem anderen Namen auf `.xml`. Jedes Profil eines gelesenen Formats wird gleich gelesen; das Profil steht neben den Daten:

| Profil | Spezifikationskennung endet auf oder enthält | Hinweis |
|---|---|---|
| EN 16931 | `urn:cen.eu:en16931:2017` | |
| XRechnung | `xrechnung` | die Erweiterung von XRechnung als `xrechnung-extension` |
| Peppol BIS Billing 3.0 | `peppol.eu:2017:poacc:billing` | |
| BASIC, EXTENDED von ZUGFeRD 2 und Factur-X | `:basic`, `:extended` | |
| MINIMUM, BASIC WL von ZUGFeRD 2 und Factur-X | `:minimum`, `:basicwl` | gelesen, mit dem Befund `reduced_profile` |

## Zusammenspiel mit den Apps

Das Modell von `read` ist der Vertrag. Die Bibliothek kennt keine App: Jede App von ERP-Germany, die E-Rechnungen liest, formt das Modell in ihrem eigenen Code zu den Daten, die sie speichert. `einvoice_parser.codelists` nennt die Codes der Listen, die die Leser nutzen (Dokumentarten, Steuerkategorien, Zahlungsmittel, die Einheiten eines Stücks), im Englisch der Listen; die Wörter, die eine App zeigt, sind die der App.

## Was es bewusst nicht tut

- **Kein Schreiben.** Es liest E-Rechnungen; es erzeugt oder ändert keine.
- **Kein Prüfdienst.** Es prüft ein Dokument nicht gegen die Schemata oder die Schematron-Regeln eines Standards; es liest, was da ist, und meldet, was die Daten unvollständig macht.
- **Kein Netz und kein Dateisystem.** Es nimmt Bytes und gibt Daten zurück; es öffnet keine Datei, lädt kein Schema und löst keine Entität auf.

## Abhängigkeiten

- **pypdf**, die PDF-Bibliothek, die beide Leser, die es ersetzt, schon nutzen, um eine PDF zu öffnen und das XML zu finden, das sie trägt. Die eingebetteten Dateien dekodiert die Bibliothek selbst (Flate, RunLength, ASCIIHex, ASCII85, die Prädiktoren PNG und TIFF), mit einer Grenze für ihre Größe; von den Dekodierern von pypdf läuft nur der in Python geschriebene für LZW, und nur für eine Datei, die eine Größe innerhalb der Grenze erklärt. Kein Bilddekodierer läuft, sodass kein Programm gestartet und keine Datei geschrieben wird. Verlangt als `>=6.21.4,<8`, damit sie sich neben dem exakten Pin von Frappe 16 auflösen lässt.
- **cryptography**, mit der pypdf mit AES verschlüsselte PDFs entschlüsselt: eine PDF, die nur Drucken oder Kopieren einschränkt, ist verschlüsselt, oft mit AES, und hat ein leeres Benutzerpasswort, sodass ihre E-Rechnung lesbar ist. Ohne das Paket wird eine solche PDF als `unreadable_pdf` abgelehnt, und `found` nennt das Paket. Frappe installiert sie ohnehin.

Das XML liest expat aus der Standardbibliothek.

## Dokumentation

- [Schnittstelle](docs/de/interface.md)
- [Änderungen](CHANGELOG.de.md)
- [Haftungsausschluss](docs/haftungsausschluss.md)

## Mitwirken und Community

Issues und Pull Requests sind willkommen, siehe [CONTRIBUTING.md](CONTRIBUTING.md) und, für Coding-Agenten, [AGENTS.md](AGENTS.md). Sicherheitslücken bitte nicht als öffentliches Issue melden, sondern wie in [SECURITY.md](SECURITY.md) beschrieben.

Für Fragen und den Austausch mit Maintainern und Nutzern gibt es den Matrix-Raum [#oss:encircle360.com](https://matrix.to/#/#oss:encircle360.com).

Wer die Projekte einsetzt, steht bei ERP-Germany unter [Im Einsatz bei](https://github.com/encircle360-oss/erp-germany/blob/main/ADOPTERS.md).

## Support und professionelle Dienstleistungen

- **Issues:** [Fehler und Wünsche](https://github.com/encircle360-oss/einvoice-parser/issues)
- **Matrix:** [#oss:encircle360.com](https://matrix.to/#/#oss:encircle360.com)
- **Professioneller Support** für Einführung, Betrieb und Einbindung: **hello@encircle360.com**

## Haftungsausschluss

einvoice-parser wird ohne jede Gewährleistung und, soweit das Gesetz es erlaubt, ohne Haftung bereitgestellt (Abschnitte 15 und 16 der [Lizenz](LICENSE)). Es ist Software, keine Rechts- oder Steuerberatung. Wer die gelesenen Daten verwendet, bleibt für das verantwortlich, was er damit tut, für jede Buchung und jede Zahlung. Was das im Einzelnen heißt, steht im [Haftungsausschluss](docs/haftungsausschluss.md).

## Lizenz

einvoice-parser ist freie Software unter der [GNU Affero General Public License v3.0 oder später](LICENSE) (AGPL-3.0-or-later), von der encircle360 GmbH und allen Mitwirkenden.

Einführung, Betrieb und Unterstützung: [encircle360.com](https://encircle360.com/?ref=einvoice-parser)
