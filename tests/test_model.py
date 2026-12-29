"""What the model derives from what the document says."""

from unittest import TestCase

from einvoice_parser.model import Account, Address, DirectDebit, Payment, is_iban, normalised_iban


class ModelTest(TestCase):
	def test_a_country_is_a_code_of_two_letters_or_none(self) -> None:
		for text, code in (("DE", "DE"), (" at ", "AT"), ("Germany", ""), ("D", ""), ("1A", ""), ("", "")):
			with self.subTest(text=text):
				self.assertEqual(Address(country_text=text).country, code)

	def test_an_iban_is_recognised_by_its_shape(self) -> None:
		self.assertTrue(is_iban("de33 1234 5678 0000 0000 04"))
		self.assertFalse(is_iban("12345-67"))
		self.assertEqual(normalised_iban(" de33 1234\t5678 "), "DE3312345678")

	def test_the_credit_transfers_are_the_accounts_with_a_number(self) -> None:
		payment = Payment(
			accounts=(
				Account(iban="DE33123456780000000004"),
				Account(bic="EXAMPLEXXX"),
				Account(account="12345-67"),
			)
		)
		self.assertEqual([account.bic for account in payment.credit_transfers], ["", ""])
		self.assertEqual(len(payment.credit_transfers), 2)

	def test_the_first_means_code(self) -> None:
		self.assertEqual(Payment().means_code, "")
		self.assertEqual(Payment(means_codes=("", "58")).means_code, "")
		self.assertEqual(Payment(means_codes=("59", "58")).means_code, "59")

	def test_a_direct_debit_needs_a_mandate_a_debited_account_or_a_debit_means(self) -> None:
		self.assertIsNone(Payment(creditor_id="DE98ZZZ09999999999", means_codes=("58",)).direct_debit)
		self.assertEqual(
			Payment(creditor_id="DE98ZZZ09999999999", means_codes=("59",)).direct_debit,
			DirectDebit(creditor_id="DE98ZZZ09999999999"),
		)
		self.assertEqual(Payment(mandate="M-1").direct_debit, DirectDebit(mandate="M-1"))
		self.assertEqual(Payment(debited_account="X").direct_debit, DirectDebit(debited_account="X"))
