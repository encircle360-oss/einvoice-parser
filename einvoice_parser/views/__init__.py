"""Views of a reading in the data shapes its consumers already store, derived as pure functions from the full
result: `document_data` for the reconciliation workbench of Bankbote, `structure` for the documents pack of
Automatisierungsbote. Each answers the data or None and the reason in the words of its consumer."""

from einvoice_parser.views.document_data import document_data
from einvoice_parser.views.structure import structure

__all__ = ["document_data", "structure"]
