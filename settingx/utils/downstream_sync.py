import frappe
from frappe.utils import cstr, now, get_datetime
import json
import sys
import traceback
from frappe.model.naming import make_autoname

# ---------------------------------------------------------
# CHILD TABLE ROW NAMING SERIES - FINAL CORRECTED VERSION
# ---------------------------------------------------------



def set_downstream_match_name_on_insert(doc, method=None):
    """
    Set human-readable name for Downstream Field Update Match child rows
    ONLY PLACE WHERE MAT NAMES ARE GENERATED
    RUNS ON before_insert ONLY (exactly once per new record)
    """
    try:
        if doc.doctype == "Downstream Field Update Match":
            # Always set name for new records
            doc.name = make_autoname("MAT-.#####")
            SafeLogger.log(f"Generated MAT name on INSERT: {doc.name}")
    
    except Exception as e:
        SafeLogger.log_exception(f"Error setting match name on insert", e)


def assign_child_names_on_insert(doc, method=None):
    """
    Validates and syncs identifiers for child rows when parent is first saved
    DOES NOT GENERATE NAMES - only validates/syncs
    """
    try:
        if doc.doctype == "Downstream Field Updates" and doc.is_new():
            SafeLogger.log(f"Validating child identifiers for NEW parent: {doc.name}")
            
            # Sync rule_identifier with name for DFI items
            if hasattr(doc, 'downstream_document_update_items'):
                for item in doc.downstream_document_update_items:
                    if item.name and item.name.startswith("DFI-"):
                        # Ensure rule_identifier matches the name
                        if not item.rule_identifier:
                            item.rule_identifier = item.name
                            SafeLogger.log(f"Set rule_identifier to match name: {item.rule_identifier}")
                        elif item.rule_identifier != item.name:
                            item.rule_identifier = item.name
                            SafeLogger.log(f"Synchronized rule identifier: {item.rule_identifier}")
            
            # No name generation for matches - handled by their own before_insert hook
    
    except Exception as e:
        SafeLogger.log_exception(f"Error validating child identifiers on insert", e)


def fix_missing_child_names():
    """
    MANUAL ADMIN FUNCTION ONLY - DO NOT USE IN HOOKS
    Fix naming series for existing child records with hash names
    Run this once during migration or maintenance
    """
    if not frappe.conf.developer_mode:
        frappe.throw("This operation is only allowed in developer mode for maintenance")
    
    try:
        SafeLogger.log("Starting manual fix of existing child names...")
        
        # Fix Downstream Field Update Items
        items = frappe.get_all(
            "Downstream Field Update Item",
            filters={"name": ["not like", "DFI-%"]},
            fields=["name", "parent"]
        )
        
        for item in items:
            try:
                # Generate a new atomic name
                new_name = make_autoname("DFI-.#####")
                
                # Update in database - also update rule_identifier
                frappe.db.sql("""
                    UPDATE `tabDownstream Field Update Item`
                    SET name = %s, rule_identifier = %s
                    WHERE name = %s
                """, (new_name, new_name, item.name))
                
                SafeLogger.log(f"Renamed {item.name} to {new_name}")
                        
            except Exception as e:
                SafeLogger.log_exception(f"Error fixing item {item.name}", e)
        
        # Fix Downstream Field Update Matches
        matches = frappe.get_all(
            "Downstream Field Update Match",
            filters={"name": ["not like", "MAT-%"]},
            fields=["name", "parent"]
        )
        
        for match in matches:
            try:
                # Generate a new atomic name
                new_name = make_autoname("MAT-.#####")
                
                # Update in database
                frappe.db.sql("""
                    UPDATE `tabDownstream Field Update Match`
                    SET name = %s
                    WHERE name = %s
                """, (new_name, match.name))
                
                SafeLogger.log(f"Renamed {match.name} to {new_name}")
                        
            except Exception as e:
                SafeLogger.log_exception(f"Error fixing match {match.name}", e)
        
        frappe.db.commit()
        
        return {
            "success": True,
            "message": f"Fixed {len(items)} items and {len(matches)} matches"
        }
        
    except Exception as e:
        SafeLogger.log_exception("Error in manual fix of existing child names", e)
        return {"success": False, "error": str(e)}


# ---------------------------------------------------------
# IDENTIFIER AUTO-GENERATION - FIXED VERSION
# ---------------------------------------------------------

def generate_rule_identifier(item):
    # NEVER generate names here
    if item.name:
        return item.name
    return item.rule_identifier


def generate_match_identifier(match):
    """Generate human-readable identifier for a match rule"""
    # First check if we have a nice name (MAT-001)
    if hasattr(match, 'name') and match.name and match.name.startswith("MAT-"):
        try:
            num_part = match.name.split("-")[1]
            if num_part.isdigit():
                return f"Match-{int(num_part):05d}"  # 5 digits for consistency
        except:
            pass
    
    # Fallback to field-based identifier
    parts = []
    
    if match.get("from_doctype") and match.get("from_field"):
        parts.append(f"{match.from_doctype}.{match.from_field}")
    
    if match.get("from_field") and match.get("to_field"):
        parts.append("=")
    
    if match.get("to_doctype") and match.get("to_field"):
        parts.append(f"{match.to_doctype}.{match.to_field}")
    
    identifier = " ".join(parts)
    
    if not identifier:
        # Use the MAT name if available
        if hasattr(match, 'name') and match.name:
            identifier = f"Match {match.name}"
        else:
            identifier = "Match"
    
    return identifier.strip()


def update_identifiers_on_save(doc, method=None):
    """
    Hook to auto-generate identifiers when Downstream Field Updates is saved
    SAFE: Only updates identifiers, never touches names
    """
    try:
        SafeLogger.log(f"Updating identifiers for {doc.doctype} {doc.name}")

        # ---- RULE IDENTIFIERS (GENERATE ONCE) ----
        if hasattr(doc, "downstream_document_update_items"):
            for item in doc.downstream_document_update_items:
                if not item.rule_identifier:
                    # Generate rule identifier
                    item.rule_identifier = generate_rule_identifier(item)
                    SafeLogger.log(
                        f"Generated rule identifier: {item.rule_identifier} for item {item.name}"
                    )
                elif not item.rule_identifier.startswith("DFI-"):
                    # Fix existing identifiers that aren't in DFI format
                    if item.name and item.name.startswith("DFI-"):
                        item.rule_identifier = item.name
                        SafeLogger.log(
                            f"Fixed rule identifier: {item.rule_identifier}"
                        )

        # ---- MATCH IDENTIFIERS (CAN BE REGENERATED) ----
        if hasattr(doc, "downstream_field_update_match"):
            for match in doc.downstream_field_update_match:
                new_identifier = generate_match_identifier(match)

                if match.match_identifier != new_identifier:
                    match.match_identifier = new_identifier
                    SafeLogger.log(
                        f"Updated match identifier: {match.match_identifier}"
                    )

    except Exception as e:
        SafeLogger.log_exception(
            f"Error updating identifiers for {doc.doctype} {doc.name}", e
        )


def validate_downstream_item(doc, method=None):
    """
    Hook for Downstream Field Update Item validate
    Ensures data integrity before saving
    """
    try:
        if doc.doctype == "Downstream Field Update Item":
            # Make sure rule_identifier is in DFI format if we have a DFI name
            if doc.rule_identifier and not doc.rule_identifier.startswith("DFI-"):
                if doc.name and doc.name.startswith("DFI-"):
                    doc.rule_identifier = doc.name
                    SafeLogger.log(f"Corrected rule_identifier during validate: {doc.rule_identifier}")
            
            # Ensure rule_identifier exists if we have a name
            if doc.name and doc.name.startswith("DFI-") and not doc.rule_identifier:
                doc.rule_identifier = doc.name
                SafeLogger.log(f"Added missing rule_identifier during validate: {doc.rule_identifier}")
    
    except Exception as e:
        SafeLogger.log_exception(f"Error in validate_downstream_item", e)


def validate_downstream_match(doc, method=None):
    """
    Hook for Downstream Field Update Match validate
    """
    try:
        if doc.doctype == "Downstream Field Update Match":
            # Ensure match_identifier is set
            if not doc.match_identifier:
                doc.match_identifier = generate_match_identifier(doc)
    
    except Exception as e:
        SafeLogger.log_exception(f"Error in validate_downstream_match", e)


# ---------------------------------------------------------
# SAFE LOGGING UTILITY WITH DETAILED UPDATE LOGS
# ---------------------------------------------------------

class SafeLogger:
    """Safe logging utility that avoids recursion"""
    
    @staticmethod
    def log(message, data=None, level="info"):
        """
        Safe logging without triggering document hooks
        """
        timestamp = now()
        
        # Build log message
        log_message = f"[DOWNSTREAM {timestamp}] {message}"
        
        if data:
            # Safely serialize data
            try:
                if isinstance(data, dict):
                    serialized_data = json.dumps(data, indent=2, default=str)
                    log_message += f"\nData: {serialized_data}"
                else:
                    log_message += f"\nData: {str(data)}"
            except:
                log_message += f"\nData: <unserializable>"
        
        # # 1. Print to console (ALWAYS SAFE)
        # print(log_message)
        
        # 2. Write to file (for persistent logging)
        try:
            SafeLogger.write_to_file(log_message)
        except:
            pass  # Don't fail if file writing fails
        
        # 3. Use frappe.logger (no document creation)
        try:
            if level == "error":
                frappe.logger("downstream_sync").error(log_message)
            elif level == "warning":
                frappe.logger("downstream_sync").warning(log_message)
            else:
                frappe.logger("downstream_sync").info(log_message)
        except:
            pass  # Don't fail if logger fails
    
    @staticmethod
    def write_to_file(message):
        """Write log to a file"""
        try:
            import os
            from frappe.utils import get_site_path
            
            log_file = os.path.join(get_site_path(), "downstream_sync.log")
            
            with open(log_file, "a") as f:
                f.write(message + "\n" + "-" * 80 + "\n")
        except:
            pass
    
    @staticmethod
    def log_exception(message, exc):
        """Log exceptions safely"""
        timestamp = now()
        exc_info = traceback.format_exc()
        
        log_message = f"[DOWNSTREAM ERROR {timestamp}] {message}\n"
        log_message += f"Exception: {str(exc)}\n"
        log_message += f"Traceback:\n{exc_info}"
        
        # # Console
        # print(log_message)
        
        # File
        SafeLogger.write_to_file(log_message)
        
        # Frappe logger
        try:
            frappe.logger("downstream_sync").error(log_message)
        except:
            pass
    
    @staticmethod
    def log_update_summary(source_doctype, source_name, source_field, old_value, new_value,
                            target_doctype, target_name, target_field, rule_identifier=None):
        """Log a detailed update summary in a human-readable format"""
        timestamp = now()
        
        # Build the summary message
        summary = f"Downstream Sync: Updated {target_field} in {target_doctype} {target_name}"
        
        # Add details
        details = f"""
        Source: {source_doctype} {source_name}
        Field Changed: {source_field} ({old_value} → {new_value})
        Target: {target_doctype} {target_name}
        Field Updated: {target_field}
        Rule: {rule_identifier or 'N/A'}
        Time: {timestamp}
        """
        
        # Create final log message
        log_message = f"[DOWNSTREAM SYNC] {summary}{details}"
        
        # # Print to console
        # print(log_message)
        
        # Write to file
        SafeLogger.write_to_file(log_message)
        
        # Also log to frappe logger
        try:
            frappe.logger("downstream_sync").info(f"{summary} | Source: {source_doctype}.{source_field} | Target: {target_doctype}.{target_field}")
        except:
            pass

def log_debug(message, data=None):
    """Wrapper for backward compatibility"""
    SafeLogger.log(message, data, "info")

# ---------------------------------------------------------
# Guards & Utilities
# ---------------------------------------------------------

def should_skip(doc):
    """Skip sync for imports, migrations, or new docs"""
    skip = False
    skip_reason = ""
    
    if frappe.flags.in_import:
        skip = True
        skip_reason = "in_import"
    elif frappe.flags.in_migrate:
        skip = True
        skip_reason = "in_migrate"
    elif getattr(frappe.flags, "in_downstream_sync", False):
        skip = True
        skip_reason = "in_downstream_sync"
    elif doc.is_new():
        skip = True
        skip_reason = "is_new"
    
    if skip:
        # Only log during development for debugging
        if frappe.conf.developer_mode:
            SafeLogger.log(f"Skipping sync for {doc.doctype} {doc.name}: {skip_reason}")
        return skip
    
    return skip

def is_child_doctype(doctype):
    try:
        meta = frappe.get_meta(doctype)
        return bool(meta.istable)
    except:
        return False

# ---------------------------------------------------------
# Universal Hooks - GENERIC VERSION
# ---------------------------------------------------------

def universal_on_update(doc, method=None):
    """
    Universal on_update hook for any doctype
    """
    try:
        # Skip if we're already in a sync or should skip
        if getattr(frappe.flags, "in_downstream_sync", False) or should_skip(doc):
            return
        
        # Set flag to prevent recursion
        frappe.flags.in_downstream_sync = True
        
        SafeLogger.log(f"universal_on_update START for {doc.doctype} {doc.name}", {
            "method": method,
            "docstatus": doc.docstatus,
            "is_child": is_child_doctype(doc.doctype)
        })
        
        # Process based on doctype type
        if is_child_doctype(doc.doctype):
            process_child(doc)
        else:
            process_parent(doc)
            
        SafeLogger.log(f"universal_on_update END for {doc.doctype} {doc.name}")
        
    except Exception as e:
        SafeLogger.log_exception(f"Error in universal_on_update for {doc.doctype} {doc.name}", e)
    finally:
        # Always clear the flag
        frappe.flags.in_downstream_sync = False

def universal_on_update_after_submit(doc, method=None):
    """
    Universal on_update_after_submit hook for submitted docs
    """
    try:
        # Skip if we're already in a sync or should skip
        if getattr(frappe.flags, "in_downstream_sync", False) or should_skip(doc):
            return
        
        # Set flag to prevent recursion
        frappe.flags.in_downstream_sync = True
        
        SafeLogger.log(f"universal_on_update_after_submit START for {doc.doctype} {doc.name}", {
            "method": method,
            "docstatus": doc.docstatus
        })
        
        # Process based on doctype type
        if is_child_doctype(doc.doctype):
            process_child(doc)
        else:
            process_parent(doc)
            
        SafeLogger.log(f"universal_on_update_after_submit END for {doc.doctype} {doc.name}")
        
    except Exception as e:
        SafeLogger.log_exception(f"Error in universal_on_update_after_submit for {doc.doctype} {doc.name}", e)
    finally:
        # Always clear the flag
        frappe.flags.in_downstream_sync = False

# ---------------------------------------------------------
# Core Engine - GENERIC
# ---------------------------------------------------------

def process_parent(doc):
    """
    Handles parent doctype updates and its child tables
    """
    try:
        SafeLogger.log(f"process_parent START for {doc.doctype} {doc.name}", {
            "docstatus": doc.docstatus,
            "has_items": len(doc.items) if hasattr(doc, 'items') else 0
        })
        
        is_submitted = doc.docstatus == 1
        old_doc = doc.get_doc_before_save() if not is_submitted else None
        
        # Get rules for this doctype
        rules = get_rules_for_doctype(doc.doctype)
        SafeLogger.log(f"Found {len(rules)} rules for {doc.doctype}")
        
        if not rules:
            return
        
        # Process parent field updates
        for rule in rules:
            if rule["is_child_to_child"]:
                continue  # Skip child-to-child rules in parent processing
                
            field = rule["from_field"]
            if not hasattr(doc, field):
                SafeLogger.log(f"Field {field} not found in {doc.doctype}")
                continue
            
            current_value = doc.get(field)
            old_value = old_doc.get(field) if old_doc else None
            
            if is_submitted or (old_doc and current_value != old_value):
                SafeLogger.log(f"Parent field changed: {field} = {old_value} -> {current_value}")
                execute_rule(rule, doc, new_value=current_value, old_value=old_value, parent_doc=doc)
        
        # Process child tables (only for submitted docs or when child changes)
        if is_submitted or old_doc:
            for table_field in doc.meta.get_table_fields():
                process_child_table(doc, table_field.fieldname, table_field.options, old_doc)
                
    except Exception as e:
        SafeLogger.log_exception(f"Error in process_parent for {doc.doctype} {doc.name}", e)

def process_child_table(parent_doc, fieldname, child_doctype, old_parent_doc):
    """
    Process changes in a child table
    """
    try:
        SafeLogger.log(f"Processing child table: {child_doctype} in {parent_doc.doctype}")
        
        # Get rules for child doctype
        child_rules = get_rules_for_doctype(child_doctype)
        if not child_rules:
            return
        
        # Get current and old child rows
        current_rows = {row.name: row for row in parent_doc.get(fieldname) or []}
        old_rows = {}
        
        if old_parent_doc:
            old_rows = {row.name: row for row in old_parent_doc.get(fieldname) or []}
        
        # Process each child row
        for row_name, current_row in current_rows.items():
            old_row = old_rows.get(row_name)
            
            for rule in child_rules:
                if not rule["is_child_to_child"]:
                    continue  # Only process child-to-child rules
                    
                field = rule["from_field"]
                if not hasattr(current_row, field):
                    continue
                
                current_value = current_row.get(field)
                old_value = old_row.get(field) if old_row else None
                
                if current_value != old_value:
                    SafeLogger.log(f"Child field changed: {current_row.doctype}.{field} = {old_value} -> {current_value}")
                    execute_rule(rule, current_row, new_value=current_value, old_value=old_value, parent_doc=parent_doc)
                    
    except Exception as e:
        SafeLogger.log_exception(f"Error processing child table {child_doctype}", e)

def process_child(doc):
    """
    Direct processing for child doctype updates
    """
    try:
        SafeLogger.log(f"process_child START for {doc.doctype} {doc.name}", {
            "parent": doc.parent if hasattr(doc, 'parent') else None,
            "parenttype": doc.parenttype if hasattr(doc, 'parenttype') else None
        })
        
        # Get rules for this child doctype
        rules = get_rules_for_doctype(doc.doctype)
        SafeLogger.log(f"Found {len(rules)} rules for {doc.doctype}")
        
        if not rules:
            return
        
        old_doc = doc.get_doc_before_save()
        
        # Get parent doc
        parent_doc = None
        if hasattr(doc, 'parent') and hasattr(doc, 'parenttype'):
            try:
                parent_doc = frappe.get_doc(doc.parenttype, doc.parent)
            except:
                pass
        
        # Process each rule
        for rule in rules:
            field = rule["from_field"]
            if not hasattr(doc, field):
                continue
            
            current_value = doc.get(field)
            old_value = old_doc.get(field) if old_doc else None
            
            if current_value != old_value:
                SafeLogger.log(f"Child field changed: {doc.doctype}.{field} = {old_value} -> {current_value}")
                execute_rule(rule, doc, new_value=current_value, old_value=old_value, parent_doc=parent_doc)
                
    except Exception as e:
        SafeLogger.log_exception(f"Error in process_child for {doc.doctype} {doc.name}", e)

# ---------------------------------------------------------
# Rule Execution - GENERIC WITH DETAILED LOGGING
# ---------------------------------------------------------

def execute_rule(rule, source_row, new_value, old_value=None, parent_doc=None):
    """
    Applies rule to target doctype with detailed logging
    """
    try:
        SafeLogger.log(f"Executing rule: {rule['source_doctype']}.{rule['from_field']} -> {rule['to_doctype']}.{rule['update_field']}", {
            "rule_name": rule["rule_name"],
            "rule_identifier": rule.get("rule_identifier", "No Identifier"),
            "new_value": new_value,
            "old_value": old_value,
            "source_row": source_row.name
        })
        
        if not rule["enabled"]:
            SafeLogger.log(f"Rule {rule.get('rule_identifier', rule['rule_name'])} is disabled")
            return
        
        # Check if this is a child-to-child rule
        source_is_child = is_child_doctype(rule["source_doctype"])
        target_is_child = is_child_doctype(rule["to_doctype"])
        
        # Also check if there are match rules configured
        match_rules = get_match_rules(rule["rule_name"])
        
        is_child_to_child = (source_is_child and target_is_child) or (len(match_rules) > 0)
        
        SafeLogger.log(f"Rule type detection:", {
            "source_is_child": source_is_child,
            "target_is_child": target_is_child,
            "match_rules_count": len(match_rules),
            "is_child_to_child": is_child_to_child
        })
        
        # CHILD-TO-CHILD RULE (with matching)
        if is_child_to_child:
            updated_targets = execute_child_to_child_rule(rule, source_row, new_value, old_value, parent_doc)
            # Log summary for each updated target
            for target_info in updated_targets:
                SafeLogger.log_update_summary(
                    source_doctype=rule["source_doctype"],
                    source_name=getattr(source_row, 'name', 'Unknown'),
                    source_field=rule["from_field"],
                    old_value=old_value,
                    new_value=new_value,
                    target_doctype=rule["to_doctype"],
                    target_name=target_info.get("name", "Unknown"),
                    target_field=rule["update_field"],
                    rule_identifier=rule.get("rule_identifier")
                )
        
        # SIMPLE RULE (parent-to-parent or child-to-parent)
        else:
            updated_count = execute_simple_rule(rule, source_row, new_value, old_value)
            if updated_count > 0:
                # For simple rules, we don't have specific target names, but we can log the update
                summary_message = f"Downstream Sync: Updated {rule['update_field']} in {rule['to_doctype']}"
                details = f"""
                Source: {rule['source_doctype']} {getattr(source_row, 'name', 'Unknown')}
                Field Changed: {rule['from_field']} ({old_value} → {new_value})
                Target: {rule['to_doctype']}
                Field Updated: {rule['update_field']}
                Documents Affected: {updated_count}
                Rule: {rule.get('rule_identifier', 'N/A')}
                Time: {now()}
                """
                SafeLogger.log(f"[DOWNSTREAM SYNC] {summary_message}{details}")
            
    except Exception as e:
        SafeLogger.log_exception(f"Error executing rule {rule.get('rule_identifier', rule.get('rule_name', 'unknown'))}", e)

def execute_simple_rule(rule, source_row, new_value, old_value=None):
    """
    Execute simple parent-to-parent or child-to-parent rule
    """
    # Determine the link value based on configuration
    link_value = get_link_value(rule, source_row)
    
    if not link_value:
        SafeLogger.log(f"No link value determined for rule {rule.get('rule_identifier', rule['rule_name'])}")
        return 0
    
    SafeLogger.log(f"Linking with value: {link_value}", {
        "source_row_name": source_row.name,
        "source_row_parent": getattr(source_row, 'parent', None),
        "link_field": rule["link_field"]
    })
    
    # First, get the target document names that will be affected
    get_targets_sql = f"""
        SELECT name, `{rule['update_field']}` as current_value
        FROM `tab{rule['to_doctype']}`
        WHERE `{rule['link_field']}` = %s
        AND docstatus < 2
    """
    
    target_docs = frappe.db.sql(get_targets_sql, link_value, as_dict=True)
    
    if not target_docs:
        SafeLogger.log(f"No target documents found for {rule['link_field']} = {link_value}")
        return 0
    
    # Log what we're about to update
    for target in target_docs:
        SafeLogger.log(f"Will update {rule['to_doctype']} {target.name}: {rule['update_field']} from {target.current_value} to {new_value}")
    
    # Execute the update
    sql = f"""
        UPDATE `tab{rule['to_doctype']}`
        SET `{rule['update_field']}` = %s
        WHERE `{rule['link_field']}` = %s
        AND docstatus < 2
    """
    
    SafeLogger.log(f"Executing SQL: {sql}", {"link_value": link_value, "new_value": new_value})
    
    try:
        frappe.db.sql(sql, (new_value, link_value))
        frappe.db.commit()
        
        # Check affected rows
        count_sql = f"""
            SELECT COUNT(*) 
            FROM `tab{rule['to_doctype']}`
            WHERE `{rule['link_field']}` = %s
            AND docstatus < 2
        """
        affected = frappe.db.sql(count_sql, link_value)[0][0]
        
        SafeLogger.log(f"Simple rule executed", {
            "affected_rows": affected,
            "rule": rule.get('rule_identifier', rule['rule_name']),
            "updated": f"{rule['to_doctype']}.{rule['update_field']}",
            "where": f"{rule['link_field']} = {link_value}"
        })
        
        if affected > 0:
            SafeLogger.log(
                f"🔄 Triggering generic cascade for {rule['to_doctype']}"
            )
            trigger_generic_downstream_cascade(
                target_doctype=rule["to_doctype"],
                link_field=rule["link_field"],
                link_value=link_value
            )
        
        return affected
        
    except Exception as e:
        SafeLogger.log_exception(f"SQL Error in simple rule", e)
        return 0

def execute_child_to_child_rule(rule, source_row, new_value, old_value=None, parent_doc=None):
    """
    Execute child-to-child rule with matching
    Returns list of updated target documents
    """
    updated_targets = []
    
    # Get match rules
    matches = get_match_rules(rule["rule_name"])
    if not matches:
        SafeLogger.log(f"No match rules for child-to-child rule {rule.get('rule_identifier', rule['rule_name'])}")
        return updated_targets
    
    # Get candidate rows
    candidates = get_candidate_rows(rule, source_row, parent_doc)
    if not candidates:
        SafeLogger.log(f"No candidates found for {rule['to_doctype']}")
        return updated_targets
    
    SafeLogger.log(f"Found {len(candidates)} candidates for child-to-child rule")
    
    # Apply updates to matching candidates
    updated_count = 0
    for candidate in candidates:
        # CRITICAL: Check if candidate has 'name' field
        if 'name' not in candidate:
            SafeLogger.log(f"Candidate missing 'name' field: {candidate}")
            continue
            
        candidate_name = candidate.get('name')
        if not candidate_name:
            SafeLogger.log(f"Candidate has empty 'name' field: {candidate}")
            continue
            
        if all_match(matches, source_row, candidate, parent_doc):
            # Get current value before update for logging
            current_value = candidate.get(rule["update_field"])
            
            sql = f"""
                UPDATE `tab{rule['to_doctype']}`
                SET `{rule['update_field']}` = %s
                WHERE name = %s
            """
            
            SafeLogger.log(f"Updating {rule['to_doctype']} record: {candidate_name} with value: {new_value} (was: {current_value})")
            
            try:
                frappe.db.sql(sql, (new_value, candidate_name))
                updated_count += 1
                
                # Add to updated targets list for summary logging
                updated_targets.append({
                    "name": candidate_name,
                    "old_value": current_value,
                    "new_value": new_value
                })
                
                SafeLogger.log(f"Updated candidate {candidate_name}")
            except Exception as e:
                SafeLogger.log_exception(f"Error updating candidate {candidate_name}", e)
    
    if updated_count > 0:
        frappe.db.commit()
        SafeLogger.log(f"Committed {updated_count} updates to {rule['to_doctype']}")
    else:
        SafeLogger.log(f"No rows matched conditions for update")
    
    return updated_targets

# ---------------------------------------------------------
# Helper Functions
# ---------------------------------------------------------

def get_link_value(rule, source_row):
    """
    Determine link value based on configuration
    """
    link_value = None
    
    # Priority 1: Use parent value if configured
    if rule.get("use_parent_value") and hasattr(source_row, 'parent'):
        link_value = source_row.parent
        SafeLogger.log(f"Using parent value: {link_value}")
    
    # Priority 2: Based on link_field_type
    elif rule.get("link_field_type"):
        link_type = rule["link_field_type"]
        
        if link_type == "Parent Reference" and hasattr(source_row, 'parent'):
            link_value = source_row.parent
            SafeLogger.log(f"Using Parent Reference: {link_value}")
        
        elif link_type == "Custom Field" and rule.get("link_value_source"):
            field_name = rule["link_value_source"]
            link_value = source_row.get(field_name)
            SafeLogger.log(f"Using Custom Field '{field_name}': {link_value}")
        
        elif link_type == "Direct":
            link_value = source_row.name
            SafeLogger.log(f"Using Direct (source name): {link_value}")
    
    # Priority 3: Default to source name
    else:
        link_value = source_row.name
        SafeLogger.log(f"Using default (source name): {link_value}")
    
    return link_value

# ---------------------------------------------------------
# Matching Engine - GENERIC
# ---------------------------------------------------------

def all_match(match_rules, source_row, target_row, parent_doc=None):
    """
    Check if all match conditions are satisfied
    """
    for m in match_rules:
        from_val = fetch_value(source_row, m["from_doctype"], m["from_field"], parent_doc)
        to_val = fetch_value(target_row, m["to_doctype"], m["to_field"])
        
        from_str = cstr(from_val) if from_val is not None else None
        to_str = cstr(to_val) if to_val is not None else None
        
        SafeLogger.log(f"Matching: {m['from_doctype']}.{m['from_field']} = {from_str} vs {m['to_doctype']}.{m['to_field']} = {to_str}")
        
        if from_str != to_str:
            SafeLogger.log(f"Match failed: {from_str} != {to_str}")
            return False
    
    SafeLogger.log("All matches passed")
    return True

def fetch_value(row, doctype, field, parent_doc=None):
    """
    Generic value fetcher - works for any doctype
    """
    try:
        # If row is a dict (from frappe.get_all)
        if isinstance(row, dict):
            value = row.get(field)
            
            # If value is None, try to get from parent if this is a child doctype
            if value is None and "parent" in row and row["parent"]:
                try:
                    # Try to find parent doctype for this child
                    meta = frappe.get_meta(doctype)
                    if meta.istable:
                        # Find which parent uses this child doctype
                        parent_doctype = get_parent_doctype_for_child(doctype)
                        if parent_doctype:
                            parent_doc = frappe.get_cached_doc(parent_doctype, row["parent"])
                            return parent_doc.get(field)
                except:
                    pass
            return value
        
        # If row is a document object
        if hasattr(row, 'doctype'):
            if row.doctype == doctype:
                return row.get(field)
            # Try to get from parent if current doctype is a child table
            elif hasattr(row, 'parent') and row.parent:
                try:
                    meta = frappe.get_meta(row.doctype)
                    if meta.istable:
                        parent_doctype = row.parenttype if hasattr(row, 'parenttype') else None
                        if parent_doctype:
                            parent_doc = frappe.get_cached_doc(parent_doctype, row.parent)
                            return parent_doc.get(field)
                except:
                    pass
        
        # Check parent doc parameter
        if parent_doc and parent_doc.doctype == doctype:
            return parent_doc.get(field)
        
        # Check if field exists in row
        if hasattr(row, field):
            return row.get(field)
            
    except Exception as e:
        SafeLogger.log(f"Error fetching {doctype}.{field}: {str(e)}")
    
    return None

def get_candidate_rows(rule, source_row, parent_doc):
    """
    Generic candidate row fetcher - works for any doctype
    """
    filters = {}
    
    target_doctype = rule["to_doctype"]
    target_meta = frappe.get_meta(target_doctype)
    link_field = rule.get("link_field")
    
    # Get link value
    link_value = get_link_value(rule, source_row)
    
    if not link_value:
        SafeLogger.log(f"No link value for rule {rule.get('rule_identifier', rule['rule_name'])}")
        return []
    
    SafeLogger.log(f"Getting candidates for {target_doctype}", {
        "link_field": link_field,
        "link_value": link_value,
        "source_name": getattr(source_row, 'name', None),
        "source_parent": getattr(source_row, 'parent', None)
    })
    
    # If target is a child doctype
    if target_meta.istable:
        # Use configured parent doctype or discover it
        parent_doctype = rule.get("parent_doctype") or get_parent_doctype_for_child(target_doctype)
        
        if not parent_doctype:
            SafeLogger.log(f"Cannot find parent doctype for child doctype: {target_doctype}")
            return []
        
        # Build filters for parent documents
        if link_field and link_value:
            # Find parent documents
            parent_filters = {link_field: link_value, "docstatus": ["<", 2]}
            
            # Additional filter: target child row link field
            target_child_link_field = rule.get("target_child_row_link_field")
            if target_child_link_field and hasattr(source_row, 'name'):
                # Check if this field exists in target child doctype
                if target_child_link_field in [df.fieldname for df in target_meta.fields]:
                    filters[target_child_link_field] = source_row.name
            
            SafeLogger.log(f"Finding parent {parent_doctype} with filters: {parent_filters}")
            
            parents = frappe.get_all(parent_doctype, filters=parent_filters, fields=["name"])
            
            if not parents:
                SafeLogger.log(f"No parent documents found for {link_field} = {link_value}")
                return []
            
            parent_names = [p.name for p in parents]
            filters["parent"] = ["in", parent_names]
    
    # If target is a parent doctype
    else:
        if link_field and link_value:
            filters[link_field] = link_value
            filters["docstatus"] = ["<", 2]
    
    SafeLogger.log(f"Fetching candidates for {target_doctype} with filters: {filters}")
    
    try:
        # ALWAYS include 'name' field - this is CRITICAL for updates!
        fields_to_fetch = ["name"]
        
        if target_meta.istable:
            fields_to_fetch.append("parent")
        
        # Add all match rule fields
        matches = get_match_rules(rule["rule_name"])
        for match in matches:
            if match["to_field"] not in fields_to_fetch:
                fields_to_fetch.append(match["to_field"])
        
        # Add the field we're updating
        if rule["update_field"] not in fields_to_fetch:
            fields_to_fetch.append(rule["update_field"])
        
        # Add link field for matching
        if link_field and link_field not in fields_to_fetch:
            fields_to_fetch.append(link_field)
        
        # Verify fields exist in target doctype
        available_fields = [df.fieldname for df in target_meta.fields]
        valid_fields = [field for field in fields_to_fetch if field in available_fields]
        
        # DOUBLE CHECK: Make sure 'name' is in valid_fields
        if "name" not in valid_fields:
            valid_fields.insert(0, "name")  # Add it at the beginning
        
        SafeLogger.log(f"Fetching fields: {valid_fields}")
        
        candidates = frappe.get_all(
            target_doctype,
            filters=filters,
            fields=valid_fields,
            limit=100
        )
        
        # Log what we actually got
        if candidates:
            SafeLogger.log(f"Sample candidate data (with keys): {list(candidates[0].keys())}")
            SafeLogger.log(f"Sample candidate data: {candidates[0]}")
        
        return candidates
    except Exception as e:
        SafeLogger.log_exception(f"Error fetching candidates for {target_doctype}", e)
        return []

def get_parent_doctype_for_child(child_doctype):
    """
    Find the parent doctype for a child doctype
    """
    try:
        # Check if this child doctype is used in any parent doctype
        all_doctypes = frappe.get_all("DocType", filters={"istable": 0}, pluck="name")
        
        for parent_doctype in all_doctypes:
            meta = frappe.get_meta(parent_doctype)
            for field in meta.get_table_fields():
                if field.options == child_doctype:
                    return parent_doctype
        
        # Alternative: check custom doctypes
        custom_doctypes = frappe.get_all("DocType", filters={"custom": 1, "istable": 0}, pluck="name")
        for parent_doctype in custom_doctypes:
            meta = frappe.get_meta(parent_doctype)
            for field in meta.get_table_fields():
                if field.options == child_doctype:
                    return parent_doctype
        
        return None
    except:
        return None

# ---------------------------------------------------------
# Rule Fetchers
# ---------------------------------------------------------

def get_rules_for_doctype(doctype):
    """
    Get rules for a doctype
    """
    rules = []
    
    try:
        parents = frappe.get_all(
            "Downstream Field Updates",
            filters={"document_type": doctype},
            pluck="name"
        )
        
        for parent in parents:
            try:
                doc = frappe.get_doc("Downstream Field Updates", parent)
                
                for row in doc.downstream_document_update_items:
                    if not row.enabled:
                        continue
                    
                    rule = {
                        "rule_name": row.name,
                        "rule_identifier": row.rule_identifier if hasattr(row, 'rule_identifier') else None,
                        "source_doctype": doctype,
                        "from_field": row.from_field,
                        "to_doctype": row.to_doctype,
                        "link_field": row.field_name,
                        "update_field": row.update_field_name,
                        "link_field_type": row.link_field_type,
                        "link_value_source": row.link_value_source,
                        "use_parent_value": row.use_parent_value,
                        "parent_doctype": row.parent_doctype,
                        "target_child_row_link_field": row.target_child_row_link_field,
                        "is_child_to_child": row.is_child_to_child,
                        "enabled": row.enabled
                    }
                    
                    rules.append(rule)
                    
            except Exception as e:
                SafeLogger.log_exception(f"Error processing rule {parent}", e)
                
    except Exception as e:
        SafeLogger.log_exception(f"Error getting rules for {doctype}", e)
    
    return rules

def get_match_rules(rule_name):
    """
    Get match rules for a specific rule
    """
    try:
        matches = frappe.get_all(
            "Downstream Field Update Match",
            filters={"downstream_item": rule_name, "enabled": 1},
            fields=["from_doctype", "from_field", "to_doctype", "to_field", "match_identifier"]
        )
        return matches
    except:
        return []

# ---------------------------------------------------------
# UTILITY FUNCTIONS FOR IDENTIFIER MANAGEMENT
# ---------------------------------------------------------

@frappe.whitelist()
def regenerate_all_identifiers():
    """
    Regenerate identifiers for all Downstream Field Updates documents
    MANUAL FUNCTION - For admin use only
    """
    try:
        all_docs = frappe.get_all("Downstream Field Updates", pluck="name")
        total_updated = 0
        
        for docname in all_docs:
            try:
                doc = frappe.get_doc("Downstream Field Updates", docname)
                updated = False
                
                # Update rule identifiers
                if hasattr(doc, 'downstream_document_update_items'):
                    for item in doc.downstream_document_update_items:
                        new_identifier = generate_rule_identifier(item)
                        if new_identifier != getattr(item, 'rule_identifier', None):
                            item.rule_identifier = new_identifier
                            updated = True
                
                # Update match identifiers
                if hasattr(doc, 'downstream_field_update_match'):
                    for match in doc.downstream_field_update_match:
                        new_identifier = generate_match_identifier(match)
                        if new_identifier != getattr(match, 'match_identifier', None):
                            match.match_identifier = new_identifier
                            updated = True
                
                if updated:
                    doc.save(ignore_permissions=True)
                    total_updated += 1
                    SafeLogger.log(f"Updated identifiers for {docname}")
                    
            except Exception as e:
                SafeLogger.log_exception(f"Error updating {docname}", e)
        
        return {
            "success": True,
            "message": f"Updated identifiers for {total_updated} documents"
        }
        
    except Exception as e:
        SafeLogger.log_exception("Error in regenerate_all_identifiers", e)
        return {"success": False, "error": str(e)}

@frappe.whitelist()
def update_identifiers_for_doc(docname):
    """
    Update identifiers for a specific document
    MANUAL FUNCTION - For admin use only
    """
    try:
        doc = frappe.get_doc("Downstream Field Updates", docname)
        rule_count = 0
        match_count = 0
        
        # Update rule identifiers
        if hasattr(doc, 'downstream_document_update_items'):
            for item in doc.downstream_document_update_items:
                new_identifier = generate_rule_identifier(item)
                if new_identifier != getattr(item, 'rule_identifier', None):
                    item.rule_identifier = new_identifier
                    rule_count += 1
        
        # Update match identifiers
        if hasattr(doc, 'downstream_field_update_match'):
            for match in doc.downstream_field_update_match:
                new_identifier = generate_match_identifier(match)
                if new_identifier != getattr(match, 'match_identifier', None):
                    match.match_identifier = new_identifier
                    match_count += 1
        
        if rule_count > 0 or match_count > 0:
            doc.save(ignore_permissions=True)
        
        return {
            "success": True,
            "message": f"Updated {rule_count} rule identifiers and {match_count} match identifiers",
            "rule_count": rule_count,
            "match_count": match_count
        }
        
    except Exception as e:
        SafeLogger.log_exception(f"Error updating identifiers for {docname}", e)
        return {"success": False, "error": str(e)}

# ---------------------------------------------------------
# DEBUG UTILITY
# ---------------------------------------------------------

@frappe.whitelist()
def check_downstream_status(source_doc=None, source_doctype=None):
    """
    Generic debug endpoint
    """
    try:
        from datetime import datetime
        
        result = {
            "timestamp": datetime.now().isoformat(),
            "status": "active",
            "message": "Downstream sync is running"
        }
        
        if source_doctype:
            rules = get_rules_for_doctype(source_doctype)
            result["rules"] = rules
            
            if source_doc:
                # For each rule, show what would be updated
                for rule in rules:
                    try:
                        source_row = frappe.get_doc(source_doctype, source_doc)
                        candidates = get_candidate_rows(rule, source_row, None)
                        result[f"rule_{rule['rule_name']}"] = {
                            "rule_identifier": rule.get('rule_identifier'),
                            "target_doctype": rule["to_doctype"],
                            "candidates_found": len(candidates),
                            "sample_candidate": candidates[0] if candidates else None
                        }
                    except:
                        pass
        
        return result
        
    except Exception as e:
        SafeLogger.log_exception("Error in check_downstream_status", e)
        return {"error": str(e)}


def trigger_generic_downstream_cascade(target_doctype, link_field, link_value):
    """
    Trigger downstream sync for target doctype documents generically
    """
    try:
        SafeLogger.log(
            f"🔗 Checking downstream cascade for {target_doctype}",
            {"link_field": link_field, "link_value": link_value}
        )

        # Does this doctype even have downstream rules?
        rules_exist = frappe.get_all(
            "Downstream Field Updates",
            filters={"document_type": target_doctype},
            limit=1
        )

        if not rules_exist:
            SafeLogger.log(f"🔗 No downstream rules for {target_doctype}")
            return

        # Find affected target documents
        filters = {"docstatus": ["<", 2]}

        if link_field and link_value:
            filters[link_field] = link_value

        target_docs = frappe.get_all(
            target_doctype,
            filters=filters,
            pluck="name"
        )

        if not target_docs:
            SafeLogger.log(f"🔗 No {target_doctype} docs found for cascade")
            return

        SafeLogger.log(
            f"🔗 Found {len(target_docs)} {target_doctype} docs to cascade"
        )

        for name in target_docs:
            try:
                doc = frappe.get_doc(target_doctype, name)

                # Temporarily allow downstream execution
                previous_flag = getattr(frappe.flags, "in_downstream_sync", False)
                frappe.flags.in_downstream_sync = False

                doc.run_method("on_update")

                frappe.flags.in_downstream_sync = previous_flag

                SafeLogger.log(
                    f"🔗 Cascaded on_update for {target_doctype} {name}"
                )

            except Exception as e:
                SafeLogger.log_exception(
                    f"Error cascading {target_doctype} {name}", e
                )

    except Exception as e:
        SafeLogger.log_exception(
            f"Error in trigger_generic_downstream_cascade for {target_doctype}", e
        )


# ---------------------------------------------------------
# ADMIN UTILITIES WITH SAFETY GUARDS
# ---------------------------------------------------------

@frappe.whitelist()
def check_and_fix_identifiers(docname=None):
    """
    MANUAL ADMIN FUNCTION - Check and fix identifiers for documents
    RESTRICTED to developer mode only
    """
    if not frappe.conf.developer_mode:
        frappe.throw("This operation is restricted to developer mode for maintenance")
    
    try:
        if docname:
            # Fix specific document
            doc = frappe.get_doc("Downstream Field Updates", docname)
            rule_count = 0
            match_count = 0
            
            # Fix Downstream Field Update Items
            if hasattr(doc, 'downstream_document_update_items'):
                for item in doc.downstream_document_update_items:
                    # Ensure name is in DFI format (only if missing)
                    if not item.name or not item.name.startswith("DFI-"):
                        # Generate new name (admin override only)
                        item.name = make_autoname("DFI-.#####")
                        item.rule_identifier = item.name
                        rule_count += 1
                        SafeLogger.log(f"Generated missing name: {item.name}")
                    
                    # Ensure rule_identifier matches name
                    elif item.name.startswith("DFI-") and item.rule_identifier != item.name:
                        item.rule_identifier = item.name
                        rule_count += 1
                        SafeLogger.log(f"Synchronized rule identifier: {item.rule_identifier}")
            
            if rule_count > 0:
                doc.save(ignore_permissions=True)
                return {
                    "success": True,
                    "message": f"Fixed {rule_count} rule identifiers in {docname}",
                    "fixed_count": rule_count
                }
            else:
                return {
                    "success": True,
                    "message": "All identifiers are correct",
                    "fixed_count": 0
                }
        else:
            # Fix all documents
            all_docs = frappe.get_all("Downstream Field Updates", pluck="name")
            total_fixed = 0
            
            for docname in all_docs:
                try:
                    result = check_and_fix_identifiers(docname)
                    if result.get("success") and result.get("fixed_count", 0) > 0:
                        total_fixed += result["fixed_count"]
                except:
                    continue
            
            return {
                "success": True,
                "message": f"Fixed identifiers in {total_fixed} documents",
                "total_fixed": total_fixed
            }
    
    except Exception as e:
        SafeLogger.log_exception(f"Error in check_and_fix_identifiers", e)
        return {"success": False, "error": str(e)}


@frappe.whitelist()
def migrate_to_production_pattern():
    """
    ONE-TIME MIGRATION FUNCTION - Run after deploying new code
    RESTRICTED to developer mode only
    """
    if not frappe.conf.developer_mode:
        frappe.throw("This operation is restricted to developer mode for maintenance")
    
    try:
        SafeLogger.log("Starting migration to production pattern...")
        
        # First fix any existing hash names
        fix_missing_child_names()
        
        # Then update all identifiers
        regenerate_all_identifiers()
        
        return {
            "success": True,
            "message": "Migration completed successfully. All records now use proper atomic naming."
        }
        
    except Exception as e:
        SafeLogger.log_exception("Error in migrate_to_production_pattern", e)
        return {"success": False, "error": str(e)}

# ---------------------------------------------------------
# INITIALIZATION
# ---------------------------------------------------------

# This ensures the module is properly loaded
if __name__ == "__main__":
    SafeLogger.log("Downstream Sync module loaded successfully (Production-safe pattern)")