import os
import json
import zipfile
import re
from .validate_context import ValidationResult

def validate_docx_template(template_path: str) -> ValidationResult:
    if not isinstance(template_path, str):
        raise TypeError(f"template_path must be a string, got {type(template_path)}")

    errors = []
    
    if not os.path.exists(template_path):
        errors.append(f"File not found: {template_path}")
        return ValidationResult(is_valid=False, errors=errors)

    if not zipfile.is_zipfile(template_path):
        errors.append("File is not a valid DOCX (ZIP archive)")
        return ValidationResult(is_valid=False, errors=errors)

    try:
        with zipfile.ZipFile(template_path, "r") as zf:
            if "word/document.xml" not in zf.namelist():
                errors.append("File is missing word/document.xml, not a standard DOCX")
                return ValidationResult(is_valid=False, errors=errors)
                
            xml_content = zf.read("word/document.xml").decode("utf-8")
    except Exception as e:
        errors.append(f"Failed to read DOCX contents: {e}")
        return ValidationResult(is_valid=False, errors=errors)

    # Clean up the XML to combine run elements for jinja tags
    # Word often splits text across <w:t> tags. A simple way to check tags is 
    # to strip all XML tags and just look at the raw text, as jinja tags are text.
    raw_text = re.sub(r'<[^>]+>', '', xml_content)

    # 2. Jinja tag balance
    for_opens = len(re.findall(r'{%\s*for\b', raw_text))
    for_closes = len(re.findall(r'{%\s*endfor\s*%}', raw_text))
    if for_opens != for_closes:
        errors.append(f"Unbalanced {{% for %}}/{{% endfor %}}: {for_opens} opens, {for_closes} closes.")

    if_opens = len(re.findall(r'{%\s*if\b', raw_text))
    if_closes = len(re.findall(r'{%\s*endif\s*%}', raw_text))
    if if_opens != if_closes:
        errors.append(f"Unbalanced {{% if %}}/{{% endif %}}: {if_opens} opens, {if_closes} closes.")

    # 3. Leftover static placeholders
    placeholders = [
        "[Client Name]",
        "[Assessment Start Date]",
        "[Penetration Test Type]"
    ]
    for ph in placeholders:
        if ph in raw_text:
            errors.append(f"Leftover static placeholder found: {ph}")

    # 4. Extract top-level known keys from schema
    schema_path = os.path.join(os.path.dirname(__file__), "context_schema.json")
    try:
        with open(schema_path, "r", encoding="utf-8") as f:
            schema = json.load(f)
            # The schema requires "report" at the root, and "report" has its own properties
            valid_report_keys = set(schema.get("properties", {}).get("report", {}).get("properties", {}).keys())
    except Exception:
        valid_report_keys = set()
        
    # Extract variables
    # Match {{ variable }} or {{ variable | filter }}
    var_matches = re.findall(r'{{\s*(.*?)\s*}}', raw_text)
    
    # Match {% for x in variable %}
    for_matches = re.findall(r'{%\s*for\s+\w+\s+in\s+(.*?)\s*%}', raw_text)

    # Combine all extracted variable strings
    all_vars = var_matches + for_matches
    
    for var_str in all_vars:
        # Get the first part before any filters (e.g., 'report.client_name | upper')
        base_var = var_str.split('|')[0].strip()
        
        # We only validate variables that start with 'report.'
        if base_var.startswith('report.'):
            # Extract the second part: report.client_name -> client_name
            parts = base_var.split('.')
            if len(parts) >= 2:
                top_key = parts[1]
                # Allow access to list indices or methods by splitting by [ or (
                top_key = top_key.split('[')[0].split('(')[0]
                
                if top_key not in valid_report_keys:
                    errors.append(f"Unknown variable path referenced: {base_var}")

    return ValidationResult(
        is_valid=len(errors) == 0,
        errors=errors,
        warnings=[]
    )
