from celery import shared_task
from apps.enrichment.services_nvd import get_cve_enrichment
from apps.enrichment.services_epss import get_epss_enrichment


@shared_task
def fetch_nvd(cve_id: str) -> dict:
    """Asynchronous task calling NVD enrichment service."""
    # This will propagate any ValidationError or APIException directly
    return get_cve_enrichment(cve_id)


@shared_task
def fetch_epss(cve_id: str) -> dict:
    """Asynchronous task calling EPSS enrichment service."""
    return get_epss_enrichment(cve_id)
