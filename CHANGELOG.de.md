# Änderungen

[English](CHANGELOG.md)

Alle nennenswerten Änderungen an einvoice-parser stehen in dieser Datei. Das Format folgt [Keep a Changelog](https://keepachangelog.com/de/1.1.0/), die Versionen folgen [Semantic Versioning](https://semver.org/lang/de/). Diese Datei ist der deutsche Spiegel von [CHANGELOG.md](CHANGELOG.md); eine Änderung wird im selben Pull Request in beide eingetragen.

## [Unreleased]

### Hinzugefügt

- OASIS UBL 2.1 Invoice und CreditNote werden in dasselbe Modell und mit derselben Tiefe wie CII gelesen ([Schnittstelle](docs/de/interface.md#ubl)): die Gläubiger-Identifikationsnummer getrennt von den Kennungen der Partei, die erste nicht leere USt-IdNr. und Steuernummer, die belieferte Partei, jedes Empfängerkonto mit dem Namen der Bank und die erste angegebene Zahlungsreferenz, das erste Mandat und das erste belastete Konto.
- UN/CEFACT Cross Industry Invoice wird gelesen ([Schnittstelle](docs/de/interface.md#cii)): jeder Geschäftsbegriff, den die beiden Leser lesen, die es ersetzt, mit rohen Codes, jede vorausgehende Rechnung, Parteien mit Kennungen, Schemata, Anschriftszeilen und Kontakt, die belieferte Partei, Positionen und Nachlässe im Einzelnen, die Aufschlüsselung der Umsatzsteuer ohne Zeilen einer anderen Steuer, jedes Empfängerkonto und jeder Code eines Zahlungsmittels, die Lastschrift und die Skonti der strukturierten Bedingungen oder der `#SKONTO#`-Zeilen.
- Die Schnittstelle `read(content)`, die mit einer `Reading` (das `Document`, sein Format und Profil, sein Container und seine Befunde) oder einer `Refusal` mit festem Grund und dem Gefundenen antwortet, bei keiner Eingabe eine Ausnahme wirft und weder auf das Netz noch auf das Dateisystem zugreift, und `attached_names(content)` ([Schnittstelle](docs/de/interface.md)). XML liest expat; eine DOCTYPE, Verschachtelung tiefer als 256 Elemente und Eingaben über 10 MiB werden abgelehnt. Ein Dokument ohne Nummer und Bruttobetrag, ein Betrag, der keine Zahl ist, mehr als 1.000 Positionen und ein Profil unterhalb von EN 16931 sind Befunde neben den Daten. Formate sind Module, die an einer Stelle registriert werden; ZUGFeRD 1.0 wird erkannt und mit Namen abgelehnt.
- Das Gerüst der Bibliothek: das Paket `einvoice_parser`, die Tests mit einer Schwelle von 100 % Zeilen- und Zweigabdeckung unter Python 3.14, die Prüfung mit ruff und mypy im strengen Modus und die Sicherheitsprüfungen der CI (Suche nach Geheimnissen, Prüfung der Workflows, Prüfung der Abhängigkeiten, CodeQL).
