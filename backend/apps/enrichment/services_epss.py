import re
import httpx
from decimal import Decimal, ROUND_HALF_UP
from datetime import timedelta
from django.utils import timezone
from django.conf import settings
from rest_framework.exceptions import ValidationError, APIException
from apps.enrichment.models import EPSSCache

CVE_REGEX = re.compile(r"^CVE-\d{4}-\d{4,}$", re.IGNORECASE)


class EPSSNotFoundError(Exception):
    """Raised when a CVE does not have an EPSS score."""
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


def get_epss_enrichment(cve_id: str) -> dict:
    cve_id = validate_cve_id(cve_id)

    # 1. Check cache
    cached = EPSSCache.objects.filter(cve_id=cve_id).first()
    now = timezone.now()

    if cached and (now - cached.refreshed_at < timedelta(hours=24)):
        return {
            "cve_id": cached.cve_id,
            "score": float(cached.score),
            "percentile": float(cached.percentile),
            "refreshed_at": cached.refreshed_at.isoformat(),
            "stale": False,
        }

    # 2. Cache miss or expired -> call FIRST EPSS API
    epss_url = getattr(
        settings,
        "EPSS_BASE_URL",
        "https://api.first.org/data/v1/epss",
    )

    params = {"cve": cve_id}

    try:
        with httpx.Client(timeout=10.0) as client:
            resp = client.get(epss_url, params=params)

            if resp.status_code == 429:
                if cached:
                    return {
                        "cve_id": cached.cve_id,
                        "score": float(cached.score),
                        "percentile": float(cached.percentile),
                        "refreshed_at": cached.refreshed_at.isoformat(),
                        "stale": True,
                    }
                raise ServiceUnavailableError("EPSS service rate-limited (HTTP 429) and no cache is available.")

            resp.raise_for_status()
            data = resp.json()

            # Parse response
            results = data.get("data", [])
            if not results:
                raise EPSSNotFoundError(f"No EPSS score found for CVE {cve_id}.")

            epss_item = results[0]
            epss_str = epss_item.get("epss")
            percentile_str = epss_item.get("percentile")

            if epss_str is None or percentile_str is None:
                raise EPSSNotFoundError(f"No EPSS score found for CVE {cve_id}.")

            # Safe Decimal parsing with quantize to 4 decimal places (max_digits=5, decimal_places=4)
            score_decimal = Decimal(epss_str).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
            percentile_decimal = Decimal(percentile_str).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)

            cached_obj, created = EPSSCache.objects.update_or_create(
                cve_id=cve_id,
                defaults={
                    "score": score_decimal,
                    "percentile": percentile_decimal,
                },
            )

            return {
                "cve_id": cached_obj.cve_id,
                "score": float(cached_obj.score),
                "percentile": float(cached_obj.percentile),
                "refreshed_at": cached_obj.refreshed_at.isoformat(),
                "stale": False,
            }

    except (httpx.HTTPError, httpx.NetworkError, httpx.TimeoutException) as exc:
        if cached:
            return {
                "cve_id": cached.cve_id,
                "score": float(cached.score),
                "percentile": float(cached.percentile),
                "refreshed_at": cached.refreshed_at.isoformat(),
                "stale": True,
            }
        raise ServiceUnavailableError(f"EPSS service is currently unreachable: {str(exc)}")
