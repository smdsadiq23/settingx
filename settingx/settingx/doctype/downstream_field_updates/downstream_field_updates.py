import frappe
from frappe.model.document import Document

class DownstreamFieldUpdates(Document):

    def autoname(self):
        """
        Naming format: DFU-{sanitized_document_type}
        Example: DFU-sales-order
        """
        if not self.document_type:
            frappe.throw("Document Type is required before saving")

        # Sanitize: lowercase + replace spaces/special chars with hyphens
        doctype_part = (
            self.document_type
            .strip()
            .lower()
            .replace(" ", "-")
            .replace("/", "-")
            .replace("\\", "-")
            .replace("_", "-")
        )

        self.name = f"DFU-{doctype_part}"