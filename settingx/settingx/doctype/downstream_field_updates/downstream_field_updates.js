// Copyright (c) 2026, CognitionX Logic India Private Limited and contributors
// For license information, please see license.txt



frappe.ui.form.on("Downstream Field Updates", {
	refresh(frm) {
		toggle_match_table(frm);
	},
	after_save(frm) {
		toggle_match_table(frm);
	},
});

function toggle_match_table(frm) {
	const grid = frm.get_field("downstream_field_update_match").grid;

	if (frm.is_new()) {
		grid.cannot_add_rows = true;
		grid.only_sortable = true;

		frm.set_df_property(
			"downstream_field_update_match",
			"description",
			"💡 Save this document before adding match conditions",
		);
	} else {
		grid.cannot_add_rows = false;
		grid.only_sortable = false;

		frm.set_df_property("downstream_field_update_match", "description", "");
	}

	grid.refresh();
}

frappe.ui.form.on("Downstream Field Updates", {
	setup(frm) {
		frm.set_query(
			"downstream_item",
			"downstream_field_update_match",
			function (doc, cdt, cdn) {
				return {
					filters: {
						parent: doc.name,
						parenttype: "Downstream Field Updates",
					},
				};
			},
		);
	},
});
