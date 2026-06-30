from django.test import TestCase
from unittest.mock import patch, MagicMock
from django.utils import timezone
from datetime import timedelta
from apps.enrichment.models import EPSSCache
from apps.enrichment.services_epss import get_epss_enrichment, ServiceUnavailableError


class EpssServiceTestCase(TestCase):
    def setUp(self):
        EPSSCache.objects.all().delete()

    @patch("httpx.Client.get")
    def test_valid_epss_mocked_response(self, mock_get):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            "status": "OK",
            "status-code": 200,
            "data": [
                {
                    "cve": "CVE-2024-23897",
                    "epss": "0.9442",
                    "percentile": "0.9902",
                }
            ],
        }
        mock_get.return_value = mock_resp

        res = get_epss_enrichment("CVE-2024-23897")

        self.assertEqual(res["cve_id"], "CVE-2024-23897")
        self.assertEqual(res["score"], 0.9442)
        self.assertEqual(res["percentile"], 0.9902)
        self.assertFalse(res["stale"])

        # Check database cache was populated
        cache_entry = EPSSCache.objects.get(cve_id="CVE-2024-23897")
        self.assertEqual(float(cache_entry.score), 0.9442)

    @patch("httpx.Client.get")
    def test_cache_hit_avoids_external_call(self, mock_get):
        EPSSCache.objects.create(
            cve_id="CVE-2024-23897",
            score=0.9442,
            percentile=0.9902,
        )

        res = get_epss_enrichment("CVE-2024-23897")

        self.assertEqual(res["cve_id"], "CVE-2024-23897")
        self.assertEqual(res["score"], 0.9442)
        self.assertEqual(res["percentile"], 0.9902)
        self.assertFalse(res["stale"])
        mock_get.assert_not_called()

    @patch("httpx.Client.get")
    def test_epss_failure_fallback_behavior(self, mock_get):
        old_time = timezone.now() - timedelta(hours=25)
        cached = EPSSCache.objects.create(
            cve_id="CVE-2024-23897",
            score=0.9442,
            percentile=0.9902,
        )
        EPSSCache.objects.filter(cve_id="CVE-2024-23897").update(
            refreshed_at=old_time
        )

        mock_resp = MagicMock()
        mock_resp.status_code = 500
        import httpx
        mock_resp.raise_for_status.side_effect = httpx.HTTPStatusError(
            "Internal Server Error",
            request=MagicMock(),
            response=mock_resp
        )
        mock_get.return_value = mock_resp

        res = get_epss_enrichment("CVE-2024-23897")

        self.assertEqual(res["cve_id"], "CVE-2024-23897")
        self.assertEqual(res["score"], 0.9442)
        self.assertTrue(res["stale"])
