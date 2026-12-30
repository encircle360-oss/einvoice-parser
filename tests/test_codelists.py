"""The code lists the readers use: codes and their English names, the direct debit means and the units of a
piece."""

from unittest import TestCase

from einvoice_parser import codelists
from einvoice_parser.model import Payment


class CodeListTest(TestCase):
	def test_the_names_of_the_codes(self) -> None:
		self.assertEqual(codelists.DOCUMENT_TYPES["380"], "Commercial invoice")
		self.assertEqual(codelists.DOCUMENT_TYPES["381"], "Credit note")
		self.assertEqual(codelists.VAT_CATEGORIES["AE"], "Vat Reverse Charge")
		self.assertEqual(codelists.PAYMENT_MEANS["58"], "SEPA credit transfer")
		self.assertEqual(codelists.UNITS["H87"], "piece")
		for names in (
			codelists.DOCUMENT_TYPES,
			codelists.VAT_CATEGORIES,
			codelists.PAYMENT_MEANS,
			codelists.UNITS,
		):
			for code, name in names.items():
				with self.subTest(code=code):
					self.assertEqual((code, name), (code.strip(), name.strip()))
					self.assertTrue(name)

	def test_the_invoice_and_credit_note_types_of_the_code_list_of_en_16931(self) -> None:
		for code, name in (
			("102", "Tax notification"),
			("218", "Final payment request based on completion of work"),
			("219", "Payment request for completed units"),
			("295", "Price variation invoice"),
			("331", "Commercial invoice which includes a packing list"),
			("382", "Commission note"),
			("388", "Tax invoice"),
			("420", "Optical Character Reading (OCR) payment credit note"),
			("458", "Reversal of credit"),
			("553", "Forwarder's invoice discrepancy report"),
			("817", "Claim notification"),
			("870", "Consular invoice"),
		):
			with self.subTest(code=code):
				self.assertEqual(codelists.DOCUMENT_TYPES[code], name)
		self.assertLessEqual({"420", "458"}, codelists.CREDIT_NOTES)

	def test_the_credit_notes_are_document_types(self) -> None:
		self.assertLessEqual(codelists.CREDIT_NOTES, set(codelists.DOCUMENT_TYPES))
		self.assertIn("381", codelists.CREDIT_NOTES)
		self.assertNotIn("380", codelists.CREDIT_NOTES)

	def test_the_direct_debit_means_are_means_of_the_list_and_those_of_the_model(self) -> None:
		self.assertEqual(codelists.DEBIT_MEANS, frozenset({"49", "59"}))
		self.assertNotIn("3", codelists.DEBIT_MEANS)
		self.assertLessEqual(codelists.DEBIT_MEANS, set(codelists.PAYMENT_MEANS))
		for code in codelists.DEBIT_MEANS:
			with self.subTest(code=code):
				self.assertIsNotNone(
					Payment(creditor_id="DE98ZZZ09999999999", means_codes=(code,)).direct_debit
				)

	def test_the_units_of_a_piece_are_one_group(self) -> None:
		for code in ("C62", "h87", " EA ", "NAR", "XPP"):
			with self.subTest(code=code):
				self.assertEqual(codelists.unit_group(code), "C62")
		self.assertEqual(codelists.unit_group("hur"), "HUR")
