# Änderungen

[English](CHANGELOG.md)

Alle nennenswerten Änderungen an einvoice-parser stehen in dieser Datei. Das Format folgt [Keep a Changelog](https://keepachangelog.com/de/1.1.0/), die Versionen folgen [Semantic Versioning](https://semver.org/lang/de/). Diese Datei ist der deutsche Spiegel von [CHANGELOG.md](CHANGELOG.md); eine Änderung wird im selben Pull Request in beide eingetragen.

## [Unreleased]

### Hinzugefügt

- UN/CEFACT Cross Industry Invoice wird gelesen ([Schnittstelle](docs/de/interface.md#cii)): jeder Geschäftsbegriff, den die beiden Leser lesen, die es ersetzt, mit rohen Codes, jede vorausgehende Rechnung, Parteien mit Kennungen, Schemata, Anschriftszeilen und Kontakt, die belieferte Partei, Positionen und Nachlässe im Einzelnen, die Aufschlüsselung der Umsatzsteuer ohne Zeilen einer anderen Steuer, jedes Empfängerkonto und jeder Code eines Zahlungsmittels, die Lastschrift und die Skonti der strukturierten Bedingungen oder der `#SKONTO#`-Zeilen.
- Die Schnittstelle `read(content)`, die mit einer `Reading` (das `Document`, sein Format und Profil, sein Container und seine Befunde) oder einer `Refusal` mit festem Grund und dem Gefundenen antwortet, keine Ausnahme wirft (was sie nicht vorhersieht, ist die Ablehnung `internal_error`) und weder auf das Netz noch auf das Dateisystem zugreift, und `attached_names(content)` ([Schnittstelle](docs/de/interface.md)). Eine Eingabe, die keine Bytes ist, wird als `not_bytes` abgelehnt. XML liest expat; eine DOCTYPE, eine erklärte Kodierung, die der Parser nicht liest, Verschachtelung tiefer als 256 Elemente, mehr als 500.000 Elemente und Eingaben über 10 MiB werden abgelehnt. Ein Dokument ohne Nummer und Bruttobetrag, ein Betrag, der kein xs:decimal ist, ein Datum, das kein Datum ist, ein Land, das kein Code ist, mehr als 1.000 Positionen und ein Profil unterhalb von EN 16931 sind Befunde neben den Daten. `Syntax` und `Profile` sind String-Enums mit festen Werten; das Profil wird in einer genauen Tabelle nachgeschlagen. Formate sind Module, die an einer Stelle registriert werden; ZUGFeRD 1.0 wird erkannt und mit Namen abgelehnt. Suchen und Zahlungsbedingungen brauchen bei jeder Eingabe lineare Zeit.
- Das Gerüst der Bibliothek: das Paket `einvoice_parser`, die Tests mit einer Schwelle von 100 % Zeilen- und Zweigabdeckung unter Python 3.14, die Prüfung mit ruff und mypy im strengen Modus und die Sicherheitsprüfungen der CI (Suche nach Geheimnissen, Prüfung der Workflows, Prüfung der Abhängigkeiten, CodeQL).
