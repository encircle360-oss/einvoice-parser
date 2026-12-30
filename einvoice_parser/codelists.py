"""The code lists the readers use, as far as they use them: codes with their English names from the lists, the
payment means that are a direct debit, and the units of UN/ECE Recommendation 20 that all name one piece. The
document keeps every code raw, also one that is not here; these tables only name what a code means."""

DOCUMENT_TYPES = {
	"71": "Request for payment",
	"80": "Debit note related to goods or services",
	"81": "Credit note related to goods or services",
	"82": "Metered services invoice",
	"83": "Credit note related to financial adjustments",
	"84": "Debit note related to financial adjustments",
	"102": "Tax notification",
	"218": "Final payment request based on completion of work",
	"219": "Payment request for completed units",
	"261": "Self billed credit note",
	"262": "Consolidated credit note - goods and services",
	"295": "Price variation invoice",
	"296": "Credit note for price variation",
	"308": "Delcredere credit note",
	"325": "Proforma invoice",
	"326": "Partial invoice",
	"331": "Commercial invoice which includes a packing list",
	"380": "Commercial invoice",
	"381": "Credit note",
	"382": "Commission note",
	"383": "Debit note",
	"384": "Corrected invoice",
	"386": "Prepayment invoice",
	"388": "Tax invoice",
	"389": "Self-billed invoice",
	"393": "Factored invoice",
	"395": "Consignment invoice",
	"396": "Factored credit note",
	"420": "Optical Character Reading (OCR) payment credit note",
	"458": "Reversal of credit",
	"532": "Forwarder's credit note",
	"553": "Forwarder's invoice discrepancy report",
	"575": "Insurer's invoice",
	"623": "Forwarder's invoice",
	"751": "Invoice information for accounting purposes",
	"780": "Freight invoice",
	"817": "Claim notification",
	"870": "Consular invoice",
	"875": "Partial construction invoice",
	"876": "Partial final construction invoice",
	"877": "Final construction invoice",
}
"""UNTDID 1001, document name code: the invoice and credit note types of the code list of EN 16931 (as Peppol
BIS Billing 3.0 publishes it), and the further types 261, 262, 296, 308, 325 and 751 of UNTDID 1001 that e-invoices
carry."""

CREDIT_NOTES = frozenset({"81", "83", "261", "262", "296", "308", "381", "396", "420", "458", "532"})
"""The document types of UNTDID 1001 that are credit notes."""

VAT_CATEGORIES = {
	"S": "Standard rate",
	"Z": "Zero rated goods",
	"E": "Exempt from Tax",
	"AE": "Vat Reverse Charge",
	"K": "VAT exempt for EEA intra-community supply of goods and services",
	"G": "Free export item, VAT not charged",
	"O": "Services outside scope of tax",
	"L": "Canary Islands general indirect tax",
	"M": "Tax for production, services and importation in Ceuta and Melilla",
	"B": "Transferred (VAT), In Italy",
}
"""UNTDID 5305, duty or tax or fee category code, as EN 16931 uses it for VAT."""

PAYMENT_MEANS = {
	"1": "Instrument not defined",
	"2": "Automated clearing house credit",
	"3": "Automated clearing house debit",
	"10": "In cash",
	"20": "Cheque",
	"30": "Credit transfer",
	"31": "Debit transfer",
	"42": "Payment to bank account",
	"48": "Bank card",
	"49": "Direct debit",
	"54": "Credit card",
	"55": "Debit card",
	"57": "Standing agreement",
	"58": "SEPA credit transfer",
	"59": "SEPA direct debit",
	"97": "Clearing between partners",
	"ZZZ": "Mutually defined",
}
"""UNTDID 4461, payment means code."""

DEBIT_MEANS = frozenset({"49", "59"})
"""The payment means of UNTDID 4461 that say the invoice is paid by direct debit, as EN 16931 ties the direct
debit (BG-19) to them; 3 (automated clearing house debit) is no SEPA direct debit and is not one of them."""

UNITS = {
	"C62": "one",
	"H87": "piece",
	"EA": "each",
	"NAR": "number of articles",
	"XPP": "piece",
}
"""The units of UN/ECE Recommendation 20 (and, prefixed with X, Recommendation 21) that all name one piece."""

UNIT_GROUPS = {"H87": "C62", "EA": "C62", "NAR": "C62", "XPP": "C62"}
"""The unit codes that name the same unit as another one, and that one."""


def unit_group(code: str) -> str:
	"""The code a unit code stands for, so that H87, EA, NAR and XPP compare equal to C62; any other code itself,
	in upper case."""
	code = code.strip().upper()
	return UNIT_GROUPS.get(code, code)
