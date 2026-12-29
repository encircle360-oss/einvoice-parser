# Sichten für die Apps

[English](../en/views.md)

Das volle Ergebnis von `read` dient jedem Nutzer. Zwei Apps von ERP-Germany speichern die Daten einer E-Rechnung in eigenen Formen, und ihr Code und ihre gespeicherten Daten sollen sich beim Umstieg auf die Bibliothek nicht ändern. Für sie hat die Bibliothek zwei Sichten, reine Funktionen des Ergebnisses in `einvoice_parser.views`. Jede antwortet mit einem Paar: den Daten und `""`, oder `None` und einem Grund in den Worten ihres Nutzers.

## document_data: Bankbote

`document_data(result)` gibt das schlichte Dict von Bankbotes `DocumentData` genau so, wie das Abgleichmodul von Bankbote es lieferte: `source` `"e_invoice"`, `syntax` (`"cii"`, `"ubl"`), `container` (`"xml"`, `"pdf"`), die rohen Codes mit den Wörtern, die Bankbote übersetzt (`type`, `unit_word`, `vat_category_word`, `category_word`, `means`), Beträge als Texte mit mindestens zwei Nachkommastellen, Mengen und Sätze mit ihren Stellen, ISO-Daten, Parteien mit `identifiers` und `legal_id` als `"Schema: Wert"`, Anschriftszeilen und ein geprüftes Land, IBANs in Vierergruppen, den Prozentsatz eines Positionsnachlasses, wo er genau aufgeht, die Summen der Positionsnachlässe und -zuschläge, `None` für eine Partei, die das Dokument nicht nennt, und für eine Zahlung ohne Lastschrift.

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

Die Sicht ist streng, wie Bankbote es war. Ihre Gründe sind die zehn von `REASONS`:

| Die Bibliothek antwortet | Die Sicht antwortet |
|---|---|
| eine Ablehnung `too_large`, `not_xml`, `doctype`, `not_an_einvoice`, `unreadable_pdf`, `encrypted_pdf`, `no_embedded_xml` | denselben Grund |
| eine Ablehnung `too_deep` | `not_xml` |
| eine Ablehnung `unsupported_format` | `not_an_einvoice` |
| eine Lesung mit dem Befund `unreadable_amount`, sonst `too_many_lines`, sonst `incomplete` | diesen Grund, keine Daten |
| eine Lesung ohne Befund oder nur mit `reduced_profile` | die Daten |

## structure: das Belegpaket von Automatisierungsbote

`structure(result)` gibt die volle Struktur von `schema.SPEC` des Pakets (jeden Abschnitt, jede Liste und jedes Feld; `addressee`, `documents`, `uncertain`, `status_text` und `role` leer, da nur eine Lesung des gedruckten Dokuments sie füllt) und `_meta` mit `syntax` (`"CII"`, `"UBL"`), `type_code`, `means_codes`, `means_undefined` und, bei einem in eine PDF eingebetteten XML, `attachment`. Jeder Wert ist ein String; Beträge sind schlichte Dezimalzahlen mit Vorzeichen und Stellen, die Codes sind auf die Wörter von `DOCUMENT_TYPES`, `VAT_CATEGORIES` und `PAYMENT_MEANS` abgebildet, `payment.status` ist `paid` oder `debit_announced`, wie das Paket es ableitete. `unit_group(code)` ist die Gruppierung der Einheitencodes eines Stücks durch das Paket.

Die Sicht ist tolerant, wie das Paket es war: Befunde lehnen nicht ab, und ein Wert, der nicht gelesen werden konnte, ist `""`. Ihre Gründe sind die sieben von `REASONS`: `too_deep` wird `not_xml`, `unsupported_format` wird `not_an_einvoice`, jede andere Ablehnung behält ihren Grund.

## Was sich gegenüber den ersetzten Lesern ändert

Das folgt aus den Entscheidungen für den einen Leser; alles andere bleibt, wie es war.

Für beide Sichten:

- Eine PDF, die nur Drucken oder Kopieren einschränkt, wird gelesen (Bankbote lehnte jede verschlüsselte PDF ab).
- Enthält eine PDF mehrere XML-Dateien und liest sich keine, ist der Grund der ersten die Antwort (Bankbote nannte den der letzten); angesehen werden die ersten 20 XML-Dateien nach der Rangfolge, sodass viele andere Anhänge das XML nicht verdecken.
- Bytes sind eine PDF, wenn die Marke `%PDF-` in ihren ersten 1.024 Bytes steht und sie nicht wie XML beginnen.
- Verschachtelung tiefer als 256 Elemente wird abgelehnt (`not_xml`).
- `#SKONTO#`-Zeilen lesen sich mit Dezimalkomma und in Kleinbuchstaben; eine Uhrzeit hinter einem Datum wird angenommen; ein Steuerschema in CII wird in jeder Schreibung erkannt; die Steuernummer in UBL ist die erste nicht leere CompanyID eines benannten Schemas außer VAT, die USt-IdNr. die erste nicht leere; die Gläubiger-Identifikationsnummer in UBL ist die erste SEPA-Kennung in jeder Schreibung; das Fälligkeitsdatum in UBL fällt auf das PaymentDueDate jedes Zahlungsmittels zurück; Zahlungsreferenz, Mandat und belastetes Konto in UBL sind die ersten, die ein Zahlungsmittel angibt.

Für `document_data`:

- Die Aufschlüsselung der Umsatzsteuer lässt eine CII-Zeile aus, deren `TypeCode` weder leer noch `VAT` ist.
- In einer PDF wird das erste eingebettete XML gelesen, das eine E-Rechnung ist, auch wenn es einen ablehnenden Befund hat; die Sicht lehnt es dann ab, wo Bankbote zur nächsten eingebetteten Datei weiterging.

Für `structure`:

- Texte haben zusammengefassten Leerraum, und die Zahlungsbedingungen behalten ihre Zeilen ohne leere; das Paket vergleicht Werte ohne Rücksicht auf Leerraum.
- Die Wurzel wird an ihrem vollen Namensraum erkannt: ein `Invoice` in einem anderen Namensraum ist `not_an_einvoice`.
- Jede Eingabe, die keine PDF ist, wird als XML gelesen: Bytes, die keines von beiden sind, sind `not_xml` (das Paket sagte `not_an_einvoice`), XML in UTF-16 wird gelesen und eine DOCTYPE darin abgelehnt; ein Wert, der keine Bytes sind, ist `too_large` statt einer Ausnahme.
- Die Skontofelder kommen aus der ersten Skontobedingung, die in CII eine strukturierte sein kann, und `discount_amount` und `discount_date` werden gefüllt.
- `customer_number` und die `identifier` des Zahlungsempfängers sind die erste Kennung der Partei ohne SEPA-Gläubiger-Identifikationsnummer; der `bank_name` in UBL wird gelesen; die Anschriftszeile 2 einer Lieferanschrift in UBL schließt ihre AddressLine ein.

## Wie die Sichten belegt sind

Die Testdateien beider Leser laufen gegen die Sichten, nur mit geänderten Importen (`tests/test_view_document_data.py`, `tests/test_view_structure.py`, über die Module in der Form der Apps in `tests/apps/`), außer den Fällen, die die Entscheidungen oben ändern; diese sind angepasst und sagen es. Bankbotes Tests seiner abgeleiteten Werte (der Prozentsatz eines Positionsnachlasses, die Summen der Positionen) stehen in `tests/test_view_derived.py`.
