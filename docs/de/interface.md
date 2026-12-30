# Schnittstelle

[English](../en/interface.md)

Diese Seite beschreibt, was ein Nutzer der Bibliothek aufruft und was er zurückbekommt. Alles, was hier genannt ist, exportiert das Paket `einvoice_parser`.

## Lesen

`read(content)` nimmt die Bytes einer Datei, eines XML-Dokuments oder einer PDF mit einem eingebetteten, und antwortet mit einem von zwei Dingen:

- einer `Reading` (Lesung): das `document` (ein `Document`), sein `format`, sein `container` (`"xml"` oder `"pdf"`), der Name der eingebetteten Datei, aus der es gelesen wurde (`attachment`, `""` bei einer XML-Datei), seine `findings` (Befunde) und die eingebetteten Dateien, die vor ihm übergangen wurden (`skipped`, bei einer PDF; jede ein `Skipped` mit Name, Grund und Gefundenem, kein Befund, da sie nichts über das gelesene Dokument sagt);
- einer `Refusal` (Ablehnung): ein `reason` (ein `Reason`) und was stattdessen gefunden wurde (`found`).

Es wirft keine Ausnahme, was immer die Eingabe ist: was die Bibliothek nicht vorhersieht, ist eine Ablehnung `internal_error`, die den Fehler nennt. Es greift weder auf das Netz noch auf das Dateisystem zu. Die feste Oberfläche ist, was `einvoice_parser.__all__` nennt, und `einvoice_parser.formats`; Module, deren Namen mit einem Unterstrich beginnen, sind intern.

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

`attached_names(content)` antwortet mit den Dateinamen der zusätzlichen Dokumente, mit denen eine XML-E-Rechnung nach eigener Angabe verschickt wird (BT-125). Ein leeres Tupel steht für eine E-Rechnung, die keine nennt, und auch für alles, was `read` ablehnt; wer beides unterscheiden muss, ruft `read`, das die Ablehnung und ihren Grund gibt. Auch sie wirft nie.

## Ablehnungen

Eine Ablehnung heißt, dass es kein Dokument zu lesen gibt. Die Werte von `Reason` sind fest; ein Nutzer darf sie speichern und vergleichen.

| Grund | Wann | `found` |
|---|---|---|
| `not_bytes` | nicht `bytes` oder `bytearray` | der Typ |
| `too_large` | mehr als `MAX_BYTES` (10 MiB), oder XML mit mehr als `MAX_ELEMENTS` (500.000) Elementen | die Größe oder die Grenze |
| `not_xml` | kein wohlgeformtes XML, oder XML in einer erklärten Kodierung, die der Parser nicht liest (eine Mehrbyte-Kodierung wie Shift JIS, ein Codec, der keine Textkodierung ist, ein unbekannter Name) | der Fehler des Parsers |
| `doctype` | ein XML-Dokument mit DOCTYPE | der Name, den die DOCTYPE erklärt |
| `too_deep` | Elemente tiefer verschachtelt als `MAX_DEPTH` (256) | die Grenze |
| `not_an_einvoice` | wohlgeformtes XML, dessen Wurzel kein registriertes Format kennt | die Wurzel als `{Namensraum}Name` |
| `unsupported_format` | ein Format, das die Bibliothek erkennt, aber nicht liest | das Format und seine Wurzel |
| `unreadable_pdf` | eine PDF, die sich nicht öffnen lässt | der Fehler der PDF-Bibliothek |
| `encrypted_pdf` | eine PDF, die zum Öffnen ein Passwort braucht | |
| `no_embedded_xml` | eine PDF ohne eingebettete Datei auf `.xml` | die Namen der anderen eingebetteten Dateien |
| `internal_error` | die Bibliothek ist auf eine Weise gescheitert, die sie nicht vorhersieht; bitte mit einem erfundenen Dokument melden | der Fehler |

Die Wurzel wird an ihrem vollen Namensraum erkannt, nicht allein an ihrem lokalen Namen: `<Invoice xmlns="urn:example:other"/>` ist keine E-Rechnung.

## Befunde

Eine Lesung kann Befunde tragen: was ihre Daten unvollständig macht. Die Daten sind trotzdem da; ein Wert, der nicht gelesen werden konnte, ist `None`. Ein strenger Nutzer lehnt eine Lesung mit Befunden ab, ein toleranter liest weiter. Jeder `Finding` hat einen `code` (ein `FindingCode`), die Stelle in den Daten (`where`) und den Wert, den das Dokument dort angibt (`value`).

| Code | Wann |
|---|---|
| `incomplete` | das Dokument hat weder eine Nummer noch einen Bruttobetrag |
| `unreadable_amount` | ein Betrag, eine Menge oder ein Satz ist keine Dezimalzahl, wie xs:decimal sie schreibt (ein mögliches Vorzeichen, ASCII-Ziffern, ein möglicher Punkt mit Ziffern: kein Exponent, kein Dezimalkomma, kein Zifferntrenner, keine anderen Ziffern), oder hat mehr als 40 Ziffern vor oder nach dem Punkt |
| `too_many_lines` | mehr als `MAX_LINES` (1.000) Positionen; alle werden gelesen |
| `reduced_profile` | das Dokument erklärt ein Profil unterhalb von EN 16931 (MINIMUM oder BASIC WL) |
| `unreadable_date` | ein Datum ist kein gültiges Datum (etwa `20270230`), oder ein CII-Datum hat ein anderes Format als 102 |
| `invalid_country` | ein Land ist kein Code aus zwei Buchstaben; `Address.country` ist `""`, `Address.country_text` behält, was das Dokument sagt |

## Die Daten

`Document` ist ein Baum unveränderlicher Dataclasses, für jedes Format derselbe (`einvoice_parser/model.py`). Texte haben zusammengefassten Leerraum und sind `""`, wenn das Dokument sie nicht trägt; Beträge, Mengen und Sätze sind exakte `Decimal`-Werte mit den Stellen, die das Dokument angibt; Daten sind `datetime.date`; eine Partei, die das Dokument nicht nennt, ist `None`. Codes bleiben roh: der Dokumentart-Code nach UNTDID 1001, die Steuerkategorie nach UNTDID 5305, die Einheit nach UN/ECE Recommendation 20 und das Zahlungsmittel nach UNTDID 4461, unbekannte Codes eingeschlossen.

## Format und Profil

`Reading.format` sagt, was das Dokument ist: seine Syntax (`syntax`: `Syntax.CII`, `Syntax.UBL`), der lokale Name seiner Wurzel (`root`), die Spezifikationskennung, die es erklärt, wie geschrieben (`specification`), und das Profil, das diese Kennung nennt (`profile`, ein `Profile`, Werte fest). Das Profil wird in einer genauen Tabelle nachgeschlagen, die aus den Spezifikationen von Factur-X 1.0, ZUGFeRD 2.0, XRechnung (KoSIT, Versionen 1.2 bis 3.0) und Peppol BIS Billing 3.0 stammt; jedes Profil wird gleich gelesen.

| Profil | Spezifikationskennung |
|---|---|
| `en16931` | `urn:cen.eu:en16931:2017`; die frühe Form von Factur-X `urn:cen.eu:en16931:2017:compliant:factur-x.eu:1p0:en16931` |
| `basic` | `urn:cen.eu:en16931:2017#compliant#urn:factur-x.eu:1p0:basic`, `urn:cen.eu:en16931:2017#compliant#urn:zugferd.de:2p0:basic`; die frühe Form von Factur-X `urn:cen.eu:en16931:2017:compliant:factur-x.eu:1p0:basic` |
| `extended` | `urn:cen.eu:en16931:2017#conformant#urn:factur-x.eu:1p0:extended`, `urn:cen.eu:en16931:2017#conformant#urn:zugferd.de:2p0:extended` |
| `basic-wl` | `urn:factur-x.eu:1p0:basicwl`, `urn:zugferd.de:2p0:basicwl` |
| `minimum` | `urn:factur-x.eu:1p0:minimum`, `urn:zugferd.de:2p0:minimum` |
| `xrechnung` | `urn:cen.eu:en16931:2017#compliant#urn:xeinkauf.de:kosit:xrechnung_<Haupt>.<Neben>` (ab XRechnung 3.0), `urn:cen.eu:en16931:2017#compliant#urn:xoev-de:kosit:standard:xrechnung_<Haupt>.<Neben>` (XRechnung 1.2 bis 2.3) |
| `xrechnung-extension` | die Kennung von XRechnung, gefolgt von `#conformant#urn:xeinkauf.de:kosit:extension:xrechnung_<Haupt>.<Neben>`, oder für XRechnung 1.2 bis 2.3 von `#conformant#urn:xoev-de:kosit:extension:xrechnung_<Haupt>.<Neben>` |
| `peppol-bis-billing-3` | `urn:cen.eu:en16931:2017#compliant#urn:fdc:peppol.eu:2017:poacc:billing:3.0` |
| `unknown` | jede andere Kennung, die wie geschrieben in `specification` bleibt |

## CII

`einvoice_parser/formats/cii.py` liest UN/CEFACT Cross Industry Invoice nach den Pfaden der Syntaxbindung von EN 16931. Über die Geschäftsbegriffe hinaus behält es:

- jede vorausgehende Rechnung (BG-3), den Auftrag des Verkäufers und die Projektreferenz;
- jede Partei mit ihren Kennungen (ID und jede GlobalID mit ihrem Schema), ihrer Registrierung mit Schema, USt-IdNr. und Steuernummer (Schemata VA und FC, in jeder Schreibung), den Anschriftszeilen getrennt, dem Land wie geschrieben und als geprüftem Code und dem Kontakt mit Person und Abteilung; die belieferte Partei (ShipToTradeParty);
- die Positionen mit der Artikelnummer des Käufers, der Basismenge des Preises, der Notiz, dem Leistungszeitraum, der Bestellpositionsreferenz und jedem Nachlass und Zuschlag im Einzelnen;
- die Nachlässe und Zuschläge des Dokuments im Einzelnen und die Aufschlüsselung der Umsatzsteuer mit dem Befreiungscode. Eine Zeile von `ApplicableTradeTax`, deren `TypeCode` weder leer noch `VAT` ist, ist keine Umsatzsteuerzeile und wird ausgelassen;
- jeden Code eines Zahlungsmittels; jedes Empfängerkonto, das ein Zahlungsmittel nennt, auch eines nur mit BIC (`Payment.accounts`), und die mit IBAN oder anderer Kontonummer (`Payment.credit_transfers`); Mandat, Gläubiger-Identifikationsnummer und belastetes Konto und die Lastschrift, die sie ergeben (`Payment.direct_debit`);
- die Skonti: die strukturierten Bedingungen (`ApplicableTradePaymentDiscountTerms`) oder, ohne sie, die Zeilen `#SKONTO#TAGE=…#PROZENT=…#BASISBETRAG=…#` der Zahlungsbedingungen, mit Dezimalpunkt oder -komma; `Payment.terms` sind die Zahlungsbedingungen ohne diese Zeilen, `Payment.terms_text` die Zahlungsbedingungen wie geschrieben.

Ein Datum wird gelesen, wenn sein Format 102 (JJJJMMTT) ist oder es keines hat; eine Uhrzeit oder Zone hinter dem Datum wird übergangen, und ein Datum in einem anderen Format oder eines, das kein gültiges Datum ist, ist der Befund `unreadable_date`. Von zwei `TaxTotalAmount` (eine Rechnung, deren Umsatzsteuer auch in der Buchungswährung angegeben ist) ist das, dessen `currencyID` der `InvoiceCurrencyCode` ist, die Umsatzsteuer gesamt (BT-110), das andere `Totals.vat_accounting` mit seiner Währung (BT-111, BT-6); der Standard schreibt keine Reihenfolge vor.

## UBL

`einvoice_parser/formats/ubl.py` liest OASIS UBL 2.1 Invoice und CreditNote nach den Pfaden der Syntaxbindung von EN 16931, in dasselbe Modell und mit derselben Tiefe wie CII. Was sich unterscheidet:

- der Name einer Partei ist ihr eingetragener Name, sonst ihr Handelsname; der Handelsname bleibt getrennt, wenn er abweicht;
- eine PartyIdentification des Schemas `SEPA` (in jeder Schreibung) ist keine Kennung der Partei: die erste, die nicht leer ist, der PayeeParty und dann des Verkäufers, ist die Gläubiger-Identifikationsnummer der Zahlung (BT-90; Peppol BIS Billing 3.0 setzt sie in eine von beiden, siehe [PayeeParty](https://docs.peppol.eu/poacc/billing/3.0/syntax/ubl-invoice/cac-PayeeParty/cac-PartyIdentification/cbc-ID/) und [AccountingSupplierParty](https://docs.peppol.eu/poacc/billing/3.0/syntax/ubl-invoice/cac-AccountingSupplierParty/cac-Party/cac-PartyIdentification/cbc-ID/));
- die Projektreferenz (BT-11) ist ProjectReference und in einer Gutschrift, die keine hat, die AdditionalDocumentReference mit dem DocumentTypeCode `50` ([Peppol BIS Billing 3.0, Gutschrift](https://docs.peppol.eu/poacc/billing/3.0/syntax/ubl-creditnote/cac-AdditionalDocumentReference/cbc-DocumentTypeCode/));
- die USt-IdNr. ist die erste CompanyID des Steuerschemas `VAT`, die nicht leer ist, die Steuernummer die erste eines anderen benannten Schemas, sodass ein leerer späterer Eintrag keinen Wert löscht;
- die Anschriftszeilen sind StreetName, AdditionalStreetName und AddressLine; die belieferte Partei ist der Name der DeliveryParty mit der Anschrift der DeliveryLocation;
- ein Konto ist eine IBAN, wenn seine Nummer die Form einer hat, sonst eine andere Kontonummer; jedes PayeeFinancialAccount wird aufgeführt, auch eines ohne Nummer, und der Name der Bank wird gelesen;
- Zahlungsreferenz, Mandat und belastetes Konto sind die ersten, die ein Zahlungsmittel angibt; das Fälligkeitsdatum ist DueDate, sonst das erste PaymentDueDate eines Zahlungsmittels;
- von zwei TaxTotal (eine Rechnung, deren Umsatzsteuer auch in der Buchungswährung angegeben ist) ist das, dessen TaxAmount in der DocumentCurrencyCode steht, sonst das mit den Teilsummen, die Umsatzsteuer gesamt (BT-110); das andere ist `Totals.vat_accounting` mit seiner Währung (BT-111, BT-6). Der Standard schreibt keine Reihenfolge vor.

## PDF

Bytes sind eine PDF, wenn ihre ersten 1.024 Bytes die Marke `%PDF-` enthalten, es sei denn, sie beginnen wie XML (nach einer möglichen Byte-Order-Mark und Leerraum); jede andere Eingabe wird als XML gelesen. Aus einer PDF (`einvoice_parser/_pdf.py`):

- der Namensbaum der eingebetteten Dateien wird von Hand durchlaufen: kein Knoten zweimal, höchstens 32 Ebenen tief und 10.000 Knoten, sodass ein Baum, der sich im Kreis dreht oder ohne Ende verschachtelt ist, so weit gelesen wird, wie er reicht;
- eine Datei wird nach ihrem Schlüssel im Namensbaum, ihrem `/F` und ihrem `/UF` benannt; sie wird genommen, wenn einer davon auf `.xml` endet, in jeder Schreibung, und nach dem besten davon gereiht: zuerst die Namen der hybriden Formate in der Reihenfolge `factur-x.xml`, `zugferd-invoice.xml`, `xrechnung.xml`, `ubl-invoice.xml` (verglichen am Dateinamen ohne Pfad, sodass `dir/xrechnung.xml` zählt), dann jeder andere; `Reading.attachment` ist der Name, der passte. Höchstens `MAX_EMBEDDED` (20) Dateien insgesamt werden versucht, auch wenn viele denselben Namen tragen;
- sie werden einzeln und nie über `MAX_BYTES` hinaus dekodiert: eine Datei, deren erklärte Größe (`/Params /Size`) darüber liegt, wird abgelehnt, ohne dekodiert zu werden, und die Größe, die jeder Schritt erzeugt, wird begrenzt, bevor er läuft. `FlateDecode` (mit den PNG-Prädiktoren für 1, 2, 4, 8 oder 16 Bit je Komponente und dem TIFF-Prädiktor für 8; der TIFF-Prädiktor für andere Tiefen arbeitet auf einzelnen Komponenten, nicht auf Bytes, und ist `unreadable_pdf`), `RunLengthDecode`, `ASCIIHexDecode`, `ASCII85Decode` und ein `Crypt`-Filter der Identität werden hier dekodiert, in jeder Reihenfolge verkettet; leere oder fehlende Parameter und Prädiktor 1 zählen als keine. Die Parameter eines Prädiktors, auch solche, die als Verweis auf ein anderes Objekt angegeben sind, werden zuerst gegen die Daten geprüft: eine Zeile, die nicht in die Daten passt, ein PNG-Zeilentyp außerhalb von 0 bis 4 oder Parameter, die keine positiven ganzen Zahlen sind, sind `unreadable_pdf`; eine kurze letzte Zeile bleibt kurz. `LZWDecode` dekodiert der reine Python-Dekodierer der PDF-Bibliothek, und nur, wenn die Datei eine Größe innerhalb der Grenze erklärt (ohne sie ist sie `unreadable_pdf`); auch sein Ergebnis wird geprüft. Jeder andere Filter, darunter die Bildfilter `DCTDecode`, `JPXDecode`, `CCITTFaxDecode` und `JBIG2Decode`, ist `unreadable_pdf` mit dem Filter in `found`, sodass kein Dekodierer läuft, der ein Programm starten oder eine Datei schreiben könnte. Eine Datei über der Grenze ist `too_large`;
- alles Dekodieren einer PDF, auch von Dateien, die scheitern, ist durch `MAX_DECODED_PER_PDF` (40 MiB) begrenzt, und das gelesene XML einer PDF durch `MAX_PARSED_PER_PDF` (20 MiB): Platz für eine große Datei, die keine E-Rechnung ist, oder eine, der Daten fehlen, und eine E-Rechnung danach. Eine Datei, die nicht mehr hineinpasst, steht in `Reading.skipped`, und spätere, kleinere Dateien werden noch versucht;
- die erste Datei, die sich ohne Befund liest, ist die Antwort, ebenso die erste, deren Befunde Einzelheiten betreffen (`too_many_lines`, `reduced_profile`, `unreadable_date`, `invalid_country`). Eine Lesung, der Daten fehlen (`incomplete`, `unreadable_amount`), wird behalten, während spätere Dateien versucht werden, und ist die Antwort, wenn keine sich besser liest;
- eine zu große Datei, die vor der gelesenen kam, steht mit ihrem Grund in `Reading.skipped`; sie ist kein Befund;
- liest sich keine, ist die Ablehnung der ersten die Antwort, mit ihrem Namen in `found`: die erste ist das XML, das das hybride Format erklärt, und eine DOCTYPE darin darf nicht hinter einer harmlosen späteren Datei verschwinden;
- eine PDF, die nur Drucken oder Kopieren einschränkt, hat ein leeres Benutzerpasswort und wird damit geöffnet; eine mit AES verschlüsselte braucht dafür das Paket `cryptography` und ist ohne es `unreadable_pdf` mit einem `found`, das das Paket nennt; eine, die ein Passwort braucht, ist `encrypted_pdf`.

`attached_names` antwortet bei einer PDF mit nichts; es nennt die Dokumente, mit denen eine XML-E-Rechnung nach eigener Angabe verschickt wird.

## Codelisten

`einvoice_parser.codelists` enthält die Codelisten, die die Leser nutzen, so weit sie sie nutzen: `DOCUMENT_TYPES` (die Rechnungs- und Gutschriftsarten von UNTDID 1001 in der Codeliste von EN 16931, wie Peppol BIS Billing 3.0 sie veröffentlicht, und einige weitere Arten, die E-Rechnungen tragen; mit `CREDIT_NOTES`), `VAT_CATEGORIES` (UNTDID 5305), `PAYMENT_MEANS` (UNTDID 4461, mit `DEBIT_MEANS`, den Zahlungsmitteln 49 und 59, an die EN 16931 die Lastschrift bindet und die `Payment.direct_debit` nutzt) und `UNITS` und `unit_group` für die Einheiten nach UN/ECE Recommendation 20, die alle ein Stück bezeichnen. Jeder Code hat den englischen Namen seiner Liste. Ein Dokument behält jeden Code roh, auch einen, der in keiner Tabelle steht.

## Ein weiteres Format

Jedes Format ist ein Modul in `einvoice_parser/formats/` mit einem `FormatModule` namens `FORMAT`: seine Syntax, eine Bezeichnung, die qualifizierten Wurzeln, die es erkennt, und seine Funktion `read`, die das Wurzelelement und ein `Findings` bekommt und das `Document` und die Spezifikationskennung zurückgibt. Ein Formatmodul braucht nichts als `einvoice_parser.formats` (`FormatModule`, `Reader`, `Findings`) und `einvoice_parser.model`, kein internes Modul. Registriert wird es in `einvoice_parser/formats/__init__.py`, indem es in `REGISTRY` aufgenommen wird; sonst ändert sich nichts. Ein Format ohne Funktion `read` wird erkannt und mit `unsupported_format` und seiner Bezeichnung abgelehnt; ZUGFeRD 1.0 (Namensraum `urn:ferd:CrossIndustryDocument:invoice:1p0`) ist so registriert.

## Sicherheit

XML liest expat aus der Standardbibliothek. Eine DOCTYPE wird abgelehnt, sobald sie beginnt, sodass keine Entität, weder interne noch externe, je erklärt, aufgelöst oder geladen wird; jede Kodierung, die expat liest, wird gelesen, sodass auch eine DOCTYPE in UTF-16 abgelehnt wird. Elemente werden über ein Verzeichnis der Kinder jedes Elements gesucht, das einmal gebaut wird, sodass ein Dokument mit sehr vielen Kindern nicht länger dauert als seine Größe. Die regulären Ausdrücke der Bibliothek sind verankert und ohne geschachtelte Wiederholung, und die Zahlungsbedingungen werden von Hand zerlegt, sodass keine Eingabe sie mehr als lineare Zeit kosten lässt.
