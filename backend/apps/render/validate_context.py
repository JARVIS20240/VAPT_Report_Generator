import os
import json
from dataclasses import dataclass, field
import jsonschema

@dataclass
class ValidationResult:
    is_valid: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def validate_context(context: dict) -> ValidationResult:
    if not isinstance(context, dict):
        raise TypeError(f"context must be a dict, got {type(context)}")

    errors = []
    warnings = []

    # 1. Schema Validation
    schema_path = os.path.join(os.path.dirname(__file__), "context_schema.json")
    with open(schema_path, "r", encoding="utf-8") as f:
        schema = json.load(f)

    validator = jsonschema.Draft7Validator(schema)
    for err in validator.iter_errors(context):
        errors.append(err.message)

    # If there are basic schema errors, business logic checks might crash due to missing keys.
    # We will try to proceed with business rules, but catch KeyErrors just in case.
    if "report" in context and isinstance(context["report"], dict):
        report = context["report"]
        
        # 2a. At least one penetration_tests entry exists
        pt_tests = report.get("penetration_tests", [])
        if not isinstance(pt_tests, list) or len(pt_tests) == 0:
            errors.append("context must have at least one penetration_tests entry")
            
        finding_ids = set()
        
        for pt in pt_tests:
            if not isinstance(pt, dict):
                continue
                
            findings = pt.get("findings", [])
            if not isinstance(findings, list):
                findings = []

            # 2b. finding_id uniqueness
            for f in findings:
                if not isinstance(f, dict):
                    continue
                f_id = f.get("finding_id")
                if f_id:
                    if f_id in finding_ids:
                        errors.append(f"Duplicate finding_id found: {f_id}")
                    finding_ids.add(f_id)
                    
            # 2c. severity_counts non-negative and sum equals len(findings)
            counts = pt.get("severity_counts", {})
            if isinstance(counts, dict):
                total_count = 0
                negative_found = False
                for sev in ["critical", "high", "medium", "low", "info"]:
                    c = counts.get(sev, 0)
                    if not isinstance(c, int):
                        c = 0
                    if c < 0:
                        negative_found = True
                    total_count += c
                
                if negative_found:
                    errors.append("severity_counts cannot contain negative values")
                elif total_count != len(findings):
                    errors.append(f"severity_counts sum ({total_count}) does not match findings length ({len(findings)})")
                    
            # 2d. Findings sorting check
            # Sorting tier ascending (0=critical, ..., 4=info) and cvss_base descending
            SEVERITY_TIERS = {"critical": 0, "high": 1, "medium": 2, "low": 3, "info": 4}
            
            for i in range(1, len(findings)):
                prev = findings[i-1]
                curr = findings[i]
                if not isinstance(prev, dict) or not isinstance(curr, dict):
                    continue
                    
                prev_sev = prev.get("severity")
                curr_sev = curr.get("severity")
                prev_tier = SEVERITY_TIERS.get(prev_sev, 99)
                curr_tier = SEVERITY_TIERS.get(curr_sev, 99)
                
                prev_base = prev.get("cvss_base")
                curr_base = curr.get("cvss_base")
                prev_val = float(prev_base) if prev_base is not None else 0.0
                curr_val = float(curr_base) if curr_base is not None else 0.0
                
                if prev_tier > curr_tier:
                    errors.append("Findings are not sorted correctly by severity")
                    break
                elif prev_tier == curr_tier and prev_val < curr_val:
                    errors.append("Findings are not sorted correctly by cvss_base descending within severity")
                    break

            # 3. Screenshot file existence warnings
            for f in findings:
                if not isinstance(f, dict):
                    continue
                f_id = f.get("finding_id", "Unknown")
                for s in f.get("screenshots", []):
                    if not isinstance(s, dict):
                        continue
                    file_path = s.get("file_path")
                    if file_path and not os.path.exists(file_path):
                        warnings.append(f"Finding {f_id}: screenshot file not found: {file_path}")

    return ValidationResult(
        is_valid=len(errors) == 0,
        errors=errors,
        warnings=warnings
    )
