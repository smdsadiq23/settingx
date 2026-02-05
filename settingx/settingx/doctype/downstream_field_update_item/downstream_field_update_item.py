# Copyright (c) 2026, CognitionX Logic India Private Limited and contributors
# For license information, please see license.txt


import frappe
from frappe.model.document import Document
from frappe.model.naming import make_autoname

class DownstreamFieldUpdateItem(Document):
    def autoname(self):
        if not self.name or self.name.startswith("New"):
            self.name = make_autoname("DFI-.######")
            self.rule_identifier = self.name
