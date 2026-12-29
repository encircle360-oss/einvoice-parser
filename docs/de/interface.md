# Schnittstelle

[English](../en/interface.md)

Diese Seite beschreibt, was ein Nutzer der Bibliothek aufruft und was er zurückbekommt. Alles, was hier genannt ist, exportiert das Paket `einvoice_parser`.

## Lesen

`read(content)` nimmt die Bytes einer Datei, eines XML-Dokuments oder einer PDF mit einem eingebetteten, und antwortet mit einem von zwei Dingen:

- einer `Reading` (Lesung): das `document` (ein `Document`), sein `format`, sein `container` (`"xml"` oder `"pdf"`), der Name der eingebetteten Datei, aus der es gelesen wurde (`attachment`, `""` bei einer XML-Datei), und seine `findings` (Befunde);
- einer `Refusal` (Ablehnung): ein `reason` (ein `Reason`) und was stattdessen gefunden wurde (`found`).

Es wirft bei keiner Eingabe eine Ausnahme, was immer sie ist, und greift weder auf das Netz noch auf das Dateisystem zu.

```python
import einvoice_parser

result = einvoice_parser.read(content)
if isinstance(result, einvoice_parser.Refusal):
	print(result.reason, result.found)
elif result.findings:
	...  # ein strenger Nutzer hört hier auf, ein toleranter liest weiter
else:
	print(result.document.number, result.document.totals.gross)
```

`attached_names(content)` antwortet mit den Dateinamen der zusätzlichen Dokumente, mit denen eine XML-E-Rechnung nach eigener Angabe verschickt wird (BT-125), und mit einem leeren Tupel für alles, was keine E-Rechnung ist. Auch sie wirft nie.

## Ablehnungen

Eine Ablehnung heißt, dass es kein Dokument zu lesen gibt. Die Werte von `Reason` sind fest; ein Nutzer darf sie speichern und vergleichen.

| Grund | Wann | `found` |
|---|---|---|
| `too_large` | mehr als `MAX_BYTES` (10 MiB), oder gar nicht `bytes` oder `bytearray` | die Größe oder der Typ |
| `not_xml` | kein wohlgeformtes XML | der Fehler des Parsers |
| `doctype` | ein XML-Dokument mit DOCTYPE | der Name, den die DOCTYPE erklärt |
| `too_deep` | Elemente tiefer verschachtelt als `MAX_DEPTH` (256) | die Grenze |
| `not_an_einvoice` | wohlgeformtes XML, dessen Wurzel kein registriertes Format kennt | die Wurzel als `{Namensraum}Name` |
| `unsupported_format` | ein Format, das die Bibliothek erkennt, aber nicht liest | das Format und seine Wurzel |
| `unreadable_pdf` | eine PDF, die sich nicht öffnen lässt | der Fehler der PDF-Bibliothek |
| `encrypted_pdf` | eine PDF, die zum Öffnen ein Passwort braucht | |
| `no_embedded_xml` | eine PDF ohne eingebettete Datei auf `.xml` | die Namen der anderen eingebetteten Dateien |

Die Wurzel wird an ihrem vollen Namensraum erkannt, nicht allein an ihrem lokalen Namen: `<Invoice xmlns="urn:example:other"/>` ist keine E-Rechnung.

## Befunde

Eine Lesung kann Befunde tragen: was ihre Daten unvollständig macht. Die Daten sind trotzdem da; ein Wert, der nicht gelesen werden konnte, ist `None`. Ein strenger Nutzer lehnt eine Lesung mit Befunden ab, ein toleranter liest weiter. Jeder `Finding` hat einen `code` (ein `FindingCode`), die Stelle in den Daten (`where`) und den Wert, den das Dokument dort angibt (`value`).

| Code | Wann |
|---|---|
| `incomplete` | das Dokument hat weder eine Nummer noch einen Bruttobetrag |
| `unreadable_amount` | ein Betrag, eine Menge oder ein Satz ist keine endliche Dezimalzahl oder hat mehr als 40 Stellen vor oder nach dem Komma |
| `too_many_lines` | mehr als `MAX_LINES` (1.000) Positionen; alle werden gelesen |
| `reduced_profile` | das Dokument erklärt ein Profil unterhalb von EN 16931 (MINIMUM oder BASIC WL) |

## Die Daten

`Document` ist ein Baum unveränderlicher Dataclasses, für jedes Format derselbe (`einvoice_parser/model.py`). Texte haben zusammengefassten Leerraum und sind `""`, wenn das Dokument sie nicht trägt; Beträge, Mengen und Sätze sind exakte `Decimal`-Werte mit den Stellen, die das Dokument angibt; Daten sind `datetime.date`; eine Partei, die das Dokument nicht nennt, ist `None`. Codes bleiben roh: der Dokumentart-Code nach UNTDID 1001, die Steuerkategorie nach UNTDID 5305, die Einheit nach UN/ECE Recommendation 20 und das Zahlungsmittel nach UNTDID 4461, unbekannte Codes eingeschlossen.

## Format und Profil

`Reading.format` sagt, was das Dokument ist: seine Syntax (`syntax`), der lokale Name seiner Wurzel (`root`), die Spezifikationskennung, die es erklärt (`specification`), und das Profil, das die Bibliothek darin erkennt (`profile`: `en16931`, `xrechnung`, `xrechnung-extension`, `peppol-bis-billing-3`, `basic`, `extended`, `basic-wl`, `minimum` oder `""` für ein unbekanntes). Jedes Profil wird gleich gelesen.

## CII

`einvoice_parser/formats/cii.py` liest UN/CEFACT Cross Industry Invoice nach den Pfaden der Syntaxbindung von EN 16931. Über die Geschäftsbegriffe hinaus behält es:

- jede vorausgehende Rechnung (BG-3), den Auftrag des Verkäufers und die Projektreferenz;
- jede Partei mit ihren Kennungen (ID und jede GlobalID mit ihrem Schema), ihrer Registrierung mit Schema, USt-IdNr. und Steuernummer (Schemata VA und FC, in jeder Schreibung), den Anschriftszeilen getrennt, dem Land wie geschrieben und als geprüftem Code und dem Kontakt mit Person und Abteilung; die belieferte Partei (ShipToTradeParty);
- die Positionen mit der Artikelnummer des Käufers, der Basismenge des Preises, der Notiz, dem Leistungszeitraum, der Bestellpositionsreferenz und jedem Nachlass und Zuschlag im Einzelnen;
- die Nachlässe und Zuschläge des Dokuments im Einzelnen und die Aufschlüsselung der Umsatzsteuer mit dem Befreiungscode. Eine Zeile von `ApplicableTradeTax`, deren `TypeCode` weder leer noch `VAT` ist, ist keine Umsatzsteuerzeile und wird ausgelassen;
- jeden Code eines Zahlungsmittels; jedes Empfängerkonto, das ein Zahlungsmittel nennt, auch eines nur mit BIC (`Payment.accounts`), und die mit IBAN oder anderer Kontonummer (`Payment.credit_transfers`); Mandat, Gläubiger-Identifikationsnummer und belastetes Konto und die Lastschrift, die sie ergeben (`Payment.direct_debit`);
- die Skonti: die strukturierten Bedingungen (`ApplicableTradePaymentDiscountTerms`) oder, ohne sie, die Zeilen `#SKONTO#TAGE=…#PROZENT=…#BASISBETRAG=…#` der Zahlungsbedingungen, mit Dezimalpunkt oder -komma; `Payment.terms` sind die Zahlungsbedingungen ohne diese Zeilen, `Payment.terms_text` die Zahlungsbedingungen wie geschrieben.

Ein Datum wird gelesen, wenn sein Format 102 (JJJJMMTT) ist oder es keines hat; eine Uhrzeit oder Zone hinter dem Datum wird übergangen.

## UBL

`einvoice_parser/formats/ubl.py` liest OASIS UBL 2.1 Invoice und CreditNote nach den Pfaden der Syntaxbindung von EN 16931, in dasselbe Modell und mit derselben Tiefe wie CII. Was sich unterscheidet:

- der Name einer Partei ist ihr eingetragener Name, sonst ihr Handelsname; der Handelsname bleibt getrennt, wenn er abweicht;
- eine PartyIdentification des Schemas `SEPA` (in jeder Schreibung) ist keine Kennung der Partei: die erste, die nicht leer ist, ist die Gläubiger-Identifikationsnummer der Zahlung;
- die USt-IdNr. ist die erste CompanyID des Steuerschemas `VAT`, die nicht leer ist, die Steuernummer die erste eines anderen benannten Schemas, sodass ein leerer späterer Eintrag keinen Wert löscht;
- die Anschriftszeilen sind StreetName, AdditionalStreetName und AddressLine; die belieferte Partei ist der Name der DeliveryParty mit der Anschrift der DeliveryLocation;
- ein Konto ist eine IBAN, wenn seine Nummer die Form einer hat, sonst eine andere Kontonummer; jedes PayeeFinancialAccount wird aufgeführt, auch eines ohne Nummer, und der Name der Bank wird gelesen;
- Zahlungsreferenz, Mandat und belastetes Konto sind die ersten, die ein Zahlungsmittel angibt; das Fälligkeitsdatum ist DueDate, sonst das erste PaymentDueDate eines Zahlungsmittels;
- die Umsatzsteuer gesamt ist die des ersten TaxTotal; ein zweites TaxTotal in der Buchungswährung ist nicht die Umsatzsteuer.

## PDF

Bytes sind eine PDF, wenn ihre ersten 1.024 Bytes die Marke `%PDF-` enthalten, es sei denn, sie beginnen wie XML (nach einer möglichen Byte-Order-Mark und Leerraum); jede andere Eingabe wird als XML gelesen. Aus einer PDF (`einvoice_parser/pdf.py`):

- angesehen werden die eingebetteten Dateien, deren Namen auf `.xml` enden, in jeder Schreibung: zuerst die Namen der hybriden Formate in der Reihenfolge `factur-x.xml`, `zugferd-invoice.xml`, `xrechnung.xml`, `ubl-invoice.xml` (verglichen am Dateinamen ohne Pfad, sodass `dir/xrechnung.xml` zählt), dann jede andere; höchstens `MAX_EMBEDDED` (20) davon, und jede Datei unter einem wiederholten Namen;
- die erste, die eine E-Rechnung ist, wird gelesen, mit ihren Befunden; ihr Name ist `Reading.attachment`;
- ist keine eine, ist die Ablehnung der ersten die Antwort, mit ihrem Namen in `found`: die erste ist das XML, das das hybride Format erklärt, und eine DOCTYPE darin darf nicht hinter einer harmlosen späteren Datei verschwinden;
- jede eingebettete Datei wird für sich gegen `MAX_BYTES` geprüft, da zählt, worauf eine PDF sich entpackt; eine darüber wird als `too_large` abgelehnt, und die nächste wird versucht;
- eine PDF, die nur Drucken oder Kopieren einschränkt, hat ein leeres Benutzerpasswort und wird damit geöffnet, auch mit AES; eine, die ein Passwort braucht, ist `encrypted_pdf`.

`attached_names` antwortet bei einer PDF mit nichts; es nennt die Dokumente, mit denen eine XML-E-Rechnung nach eigener Angabe verschickt wird.

## Ein weiteres Format

Jedes Format ist ein Modul in `einvoice_parser/formats/` mit einem `FormatModule` namens `FORMAT`: seine Syntax, eine Bezeichnung, die qualifizierten Wurzeln, die es erkennt, und seine Funktion `read`. Registriert wird es in `einvoice_parser/formats/__init__.py`, indem es in `REGISTRY` aufgenommen wird; sonst ändert sich nichts. Ein Format ohne Funktion `read` wird erkannt und mit `unsupported_format` und seiner Bezeichnung abgelehnt; ZUGFeRD 1.0 (Namensraum `urn:ferd:CrossIndustryDocument:invoice:1p0`) ist so registriert.

## Sicherheit

XML liest expat aus der Standardbibliothek. Eine DOCTYPE wird abgelehnt, sobald sie beginnt, sodass keine Entität, weder interne noch externe, je erklärt, aufgelöst oder geladen wird; jede Kodierung, die expat kennt, wird gelesen, sodass auch eine DOCTYPE in UTF-16 abgelehnt wird.
