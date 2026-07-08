import re
import httpx
from datetime import timedelta
from django.utils import timezone
from django.conf import settings
from rest_framework.exceptions import ValidationError, APIException
from apps.enrichment.models import CVECache

CVE_REGEX = re.compile(r"^CVE-\d{4}-\d{4,}$", re.IGNORECASE)


class CVENotFoundError(Exception):
    """Raised when a CVE does not exist in the NVD."""
    pass


class ServiceUnavailableError(APIException):
    status_code = 503
    default_detail = "External enrichment service is temporarily unavailable."
    default_code = "service_unavailable"


def validate_cve_id(cve_id: str) -> str:
    if not cve_id:
        raise ValidationError("CVE ID is required.")
    cleaned = cve_id.strip().upper()
    if not CVE_REGEX.match(cleaned):
        raise ValidationError(f"Invalid CVE format: '{cve_id}'. Must follow CVE-YYYY-NNNN pattern.")
    return cleaned


def get_cve_enrichment(cve_id: str) -> dict:
    cve_id = validate_cve_id(cve_id)

    # 1. Check cache
    cached = CVECache.objects.filter(cve_id=cve_id).first()
    now = timezone.now()

    if cached and (now - cached.refreshed_at < timedelta(hours=24)):
        return {
            "cve_id": cached.cve_id,
            "description": cached.description,
            "cvss_vector": cached.cvss_vector,
            "cvss_base": float(cached.cvss_base) if cached.cvss_base is not None else None,
            "severity": derive_severity(cached.cvss_base),
            "cwes": cached.cwes,
            "published_at": cached.published_at.isoformat() if cached.published_at else None,
            "last_modified_at": cached.last_modified_at.isoformat() if cached.last_modified_at else None,
            "refreshed_at": cached.refreshed_at.isoformat(),
            "stale": False,
        }

    # 2. Cache miss or expired -> call NVD
    nvd_url = getattr(
        settings,
        "NVD_BASE_URL",
        "https://services.nvd.nist.gov/rest/json/cves/2.0",
    )
    api_key = getattr(settings, "NVD_API_KEY", None)

    headers = {}
    if api_key:
        headers["apiKey"] = api_key

    params = {"cveIds": cve_id}

    try:
        with httpx.Client(timeout=10.0) as client:
            resp = client.get(nvd_url, params=params, headers=headers)

            if resp.status_code == 404:
                raise CVENotFoundError(f"CVE {cve_id} not found in NVD.")
            elif resp.status_code == 429:
                if cached:
                    return {
                        "cve_id": cached.cve_id,
                        "description": cached.description,
                        "cvss_vector": cached.cvss_vector,
                        "cvss_base": float(cached.cvss_base) if cached.cvss_base is not None else None,
                        "severity": derive_severity(cached.cvss_base),
                        "cwes": cached.cwes,
                        "published_at": cached.published_at.isoformat() if cached.published_at else None,
                        "last_modified_at": cached.last_modified_at.isoformat() if cached.last_modified_at else None,
                        "refreshed_at": cached.refreshed_at.isoformat(),
                        "stale": True,
                    }
                raise ServiceUnavailableError("NVD service rate-limited (HTTP 429) and no cache is available.")

            resp.raise_for_status()
            data = resp.json()

            parsed = parse_nvd_response(cve_id, data)

            cached_obj, created = CVECache.objects.update_or_create(
                cve_id=cve_id,
                defaults={
                    "description": parsed["description"],
                    "cvss_vector": parsed["cvss_vector"],
                    "cvss_base": parsed["cvss_base"],
                    "cwes": parsed["cwes"],
                    "published_at": parsed["published_at"],
                    "last_modified_at": parsed["last_modified_at"],
                },
            )

            return {
                "cve_id": cached_obj.cve_id,
                "description": cached_obj.description,
                "cvss_vector": cached_obj.cvss_vector,
                "cvss_base": float(cached_obj.cvss_base) if cached_obj.cvss_base is not None else None,
                "severity": derive_severity(cached_obj.cvss_base),
                "cwes": cached_obj.cwes,
                "published_at": cached_obj.published_at.isoformat() if cached_obj.published_at else None,
                "last_modified_at": cached_obj.last_modified_at.isoformat() if cached_obj.last_modified_at else None,
                "refreshed_at": cached_obj.refreshed_at.isoformat(),
                "stale": False,
            }

    except (httpx.HTTPError, httpx.NetworkError, httpx.TimeoutException) as exc:
        if cached:
            return {
                "cve_id": cached.cve_id,
                "description": cached.description,
                "cvss_vector": cached.cvss_vector,
                "cvss_base": float(cached.cvss_base) if cached.cvss_base is not None else None,
                "severity": derive_severity(cached.cvss_base),
                "cwes": cached.cwes,
                "published_at": cached.published_at.isoformat() if cached.published_at else None,
                "last_modified_at": cached.last_modified_at.isoformat() if cached.last_modified_at else None,
                "refreshed_at": cached.refreshed_at.isoformat(),
                "stale": True,
            }
        raise ServiceUnavailableError(f"NVD service is currently unreachable: {str(exc)}")


def derive_severity(score) -> str:
    if score is None:
        return "Info"
    s = float(score)
    if s == 0.0:
        return "Info"
    if s < 4.0:
        return "Low"
    if s < 7.0:
        return "Medium"
    if s < 9.0:
        return "High"
    return "Critical"


def parse_nvd_response(cve_id: str, data: dict) -> dict:
    vulns = data.get("vulnerabilities", [])
    if not vulns:
        raise CVENotFoundError(f"CVE {cve_id} not found in NVD.")

    cve_data = vulns[0].get("cve", {})

    # Description
    descriptions = cve_data.get("descriptions", [])
    desc_val = ""
    for d in descriptions:
        if d.get("lang") == "en":
            desc_val = d.get("value", "")
            break
    if not desc_val and descriptions:
        desc_val = descriptions[0].get("value", "")

    # CVSS (prefer 3.1, fallback to 3.0)
    cvss_vector = ""
    cvss_base = None

    metrics = cve_data.get("metrics", {})
    v31_metrics = metrics.get("cvssMetricV31", [])
    v30_metrics = metrics.get("cvssMetricV30", [])

    selected_metric = None
    if v31_metrics:
        selected_metric = next(
            (m for m in v31_metrics if m.get("type") == "Primary"),
            v31_metrics[0],
        )
    elif v30_metrics:
        selected_metric = next(
            (m for m in v30_metrics if m.get("type") == "Primary"),
            v30_metrics[0],
        )

    if selected_metric:
        cvss_data = selected_metric.get("cvssData", {})
        cvss_vector = cvss_data.get("vectorString", "")
        cvss_base = cvss_data.get("baseScore")

    # CWEs
    cwe_list = []
    weaknesses = cve_data.get("weaknesses", [])
    for w in weaknesses:
        desc_list = w.get("description", [])
        for desc in desc_list:
            val = desc.get("value", "")
            if val.startswith("CWE-"):
                cwe_list.append(val)
    cwe_list = list(sorted(set(cwe_list)))

    # Dates
    from django.utils.dateparse import parse_datetime
    from django.utils import timezone

    published_str = cve_data.get("published")
    modified_str = cve_data.get("lastModified")

    published_at = parse_datetime(published_str) if published_str else None
    if published_at and timezone.is_naive(published_at):
        published_at = timezone.make_aware(published_at)

    last_modified_at = parse_datetime(modified_str) if modified_str else None
    if last_modified_at and timezone.is_naive(last_modified_at):
        last_modified_at = timezone.make_aware(last_modified_at)

    return {
        "cve_id": cve_id,
        "description": desc_val,
        "cvss_vector": cvss_vector,
        "cvss_base": cvss_base,
        "cwes": cwe_list,
        "published_at": published_at,
        "last_modified_at": last_modified_at,
    }
