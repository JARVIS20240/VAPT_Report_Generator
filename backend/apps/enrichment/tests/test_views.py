from rest_framework.test import APITestCase
from unittest.mock import patch, MagicMock
from rest_framework import status
from django.contrib.auth import get_user_model
from django.utils import timezone
from datetime import timedelta
from apps.enrichment.models import CVECache, EPSSCache, CWECatalog

User = get_user_model()


class ViewsTestCase(APITestCase):
    def setUp(self):
        CVECache.objects.all().delete()
        EPSSCache.objects.all().delete()
        self.user = User.objects.create_user(
            username="testuser",
            email="testuser@example.com",
            password="testpassword",
            role="consultant",
        )
        self.client.force_authenticate(user=self.user)

    @patch("httpx.Client.get")
    def test_get_cve_enrichment_success(self, mock_get):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            "vulnerabilities": [
                {
                    "cve": {
                        "id": "CVE-2024-23897",
                        "descriptions": [{"lang": "en", "value": "NVD description."}],
                        "metrics": {
                            "cvssMetricV31": [
                                {
                                    "type": "Primary",
                                    "cvssData": {
                                        "vectorString": "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H",
                                        "baseScore": 9.8,
                                    },
                                }
                            ]
                        },
                        "weaknesses": [
                            {"description": [{"lang": "en", "value": "CWE-20"}]}
                        ],
                    }
                }
            ]
        }
        mock_get.return_value = mock_resp

        resp = self.client.get("/api/enrich/cve/CVE-2024-23897")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.data["cve_id"], "CVE-2024-23897")
        self.assertEqual(resp.data["description"], "NVD description.")
        self.assertEqual(resp.data["cvss_base"], 9.8)
        self.assertFalse(resp.data["stale"])

    def test_get_cve_enrichment_invalid_format(self):
        resp = self.client.get("/api/enrich/cve/INVALID-CVE")
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)

    @patch("httpx.Client.get")
    def test_get_cve_enrichment_404_not_found(self, mock_get):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"vulnerabilities": []}
        mock_get.return_value = mock_resp

        resp = self.client.get("/api/enrich/cve/CVE-2024-23897")
        self.assertEqual(resp.status_code, status.HTTP_404_NOT_FOUND)

    @patch("httpx.Client.get")
    def test_get_cve_enrichment_503_unavailable_without_cache(self, mock_get):
        mock_resp = MagicMock()
        mock_resp.status_code = 429
        mock_get.return_value = mock_resp

        resp = self.client.get("/api/enrich/cve/CVE-2024-23897")
        self.assertEqual(resp.status_code, status.HTTP_503_SERVICE_UNAVAILABLE)

    @patch("httpx.Client.get")
    def test_get_cve_enrichment_stale_cache_fallback(self, mock_get):
        old_time = timezone.now() - timedelta(hours=25)
        CVECache.objects.create(
            cve_id="CVE-2024-23897",
            description="Stale description",
            cvss_vector="CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H",
            cvss_base=9.8,
            cwes=["CWE-20"],
        )
        CVECache.objects.filter(cve_id="CVE-2024-23897").update(
            refreshed_at=old_time
        )

        mock_resp = MagicMock()
        mock_resp.status_code = 429
        mock_get.return_value = mock_resp

        resp = self.client.get("/api/enrich/cve/CVE-2024-23897")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.data["description"], "Stale description")
        self.assertTrue(resp.data["stale"])

    @patch("httpx.Client.get")
    def test_get_epss_enrichment_success(self, mock_get):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            "status": "OK",
            "data": [
                {
                    "cve": "CVE-2024-23897",
                    "epss": "0.9442",
                    "percentile": "0.9902",
                }
            ],
        }
        mock_get.return_value = mock_resp

        resp = self.client.get("/api/enrich/epss/CVE-2024-23897")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.data["score"], 0.9442)
        self.assertFalse(resp.data["stale"])

    def test_get_cwe_success(self):
        CWECatalog.objects.create(
            cwe_id="CWE-79-TEST",
            name="Cross-site Scripting",
            description="XSS weakness description",
            weakness_abstraction="Base",
        )

        resp = self.client.get("/api/enrich/cwe/CWE-79-TEST")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.data["name"], "Cross-site Scripting")

        resp_numeric = self.client.get("/api/enrich/cwe/79-TEST")
        self.assertEqual(resp_numeric.status_code, status.HTTP_200_OK)
        self.assertEqual(resp_numeric.data["name"], "Cross-site Scripting")

    def test_get_cwe_not_found(self):
        resp = self.client.get("/api/enrich/cwe/CWE-999999")
        self.assertEqual(resp.status_code, status.HTTP_404_NOT_FOUND)
