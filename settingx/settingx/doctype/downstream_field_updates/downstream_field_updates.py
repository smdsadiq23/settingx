import frappe
from frappe.model.document import Document
from frappe.utils import cint

class DownstreamFieldUpdates(Document):

    def autoname(self):
        """
        Naming format:
        DFU-<Document Type>-0001
        """

        if not self.document_type:
            frappe.throw("Document Type is required before saving")

        # Clean doctype name (avoid slashes & weird chars)
        doctype_part = self.document_type.replace(" ", " ").strip()

        # Build naming series key
        series = f"DFU-{doctype_part}-"

        # Get next sequence number
        self.name = frappe.model.naming.make_autoname(series + ".####")
