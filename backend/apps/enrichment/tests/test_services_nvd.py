from django.test import TestCase
from unittest.mock import patch, MagicMock
from django.utils import timezone
from datetime import timedelta
from rest_framework.exceptions import ValidationError
from apps.enrichment.models import CVECache
from apps.enrichment.services_nvd import get_cve_enrichment, ServiceUnavailableError


class NvdServiceTestCase(TestCase):
    def setUp(self):
        CVECache.objects.all().delete()

    @patch("httpx.Client.get")
    def test_valid_cve_mocked_response(self, mock_get):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            "vulnerabilities": [
                {
                    "cve": {
                        "id": "CVE-2024-23897",
                        "descriptions": [
                            {
                                "lang": "en",
                                "value": "Jenkins remote code execution vulnerability.",
                            }
                        ],
                        "metrics": {
                            "cvssMetricV31": [
                                {
                                    "type": "Primary",
                                    "cvssData": {
                                        "vectorString": "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:C/C:H/I:H/A:H",
                                        "baseScore": 10.0,
                                    },
                                }
                            ]
                        },
                        "weaknesses": [
                            {
                                "description": [
                                    {"lang": "en", "value": "CWE-20"}
                                ]
                            }
                        ],
                        "published": "2024-01-24T18:15:08.520Z",
                        "lastModified": "2024-01-25T14:52:00.120Z",
                    }
                }
            ]
        }
        mock_get.return_value = mock_resp

        res = get_cve_enrichment("CVE-2024-23897")

        self.assertEqual(res["cve_id"], "CVE-2024-23897")
        self.assertEqual(
            res["description"], "Jenkins remote code execution vulnerability."
        )
        self.assertEqual(res["cvss_base"], 10.0)
        self.assertEqual(
            res["cvss_vector"],
            "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:C/C:H/I:H/A:H",
        )
        self.assertEqual(res["severity"], "Critical")
        self.assertIn("CWE-20", res["cwes"])
        self.assertFalse(res["stale"])

        # Check database
        cache_entry = CVECache.objects.get(cve_id="CVE-2024-23897")
        self.assertEqual(
            cache_entry.description, "Jenkins remote code execution vulnerability."
        )

    @patch("httpx.Client.get")
    def test_cache_hit_avoids_external_call(self, mock_get):
        CVECache.objects.create(
            cve_id="CVE-2024-23897",
            description="Cached Jenkins vuln",
            cvss_vector="CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H",
            cvss_base=9.8,
            cwes=["CWE-20"],
            published_at=timezone.now(),
            last_modified_at=timezone.now(),
        )

        res = get_cve_enrichment("CVE-2024-23897")

        self.assertEqual(res["cve_id"], "CVE-2024-23897")
        self.assertEqual(res["description"], "Cached Jenkins vuln")
        self.assertFalse(res["stale"])
        mock_get.assert_not_called()

    @patch("httpx.Client.get")
    def test_nvd_429_with_cache_returns_stale_true(self, mock_get):
        old_time = timezone.now() - timedelta(hours=25)
        cached = CVECache.objects.create(
            cve_id="CVE-2024-23897",
            description="Expired Jenkins cache",
            cvss_vector="CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H",
            cvss_base=9.8,
            cwes=["CWE-20"],
            published_at=old_time,
            last_modified_at=old_time,
        )
        CVECache.objects.filter(cve_id="CVE-2024-23897").update(
            refreshed_at=old_time
        )

        mock_resp = MagicMock()
        mock_resp.status_code = 429
        mock_get.return_value = mock_resp

        res = get_cve_enrichment("CVE-2024-23897")

        self.assertEqual(res["cve_id"], "CVE-2024-23897")
        self.assertEqual(res["description"], "Expired Jenkins cache")
        self.assertTrue(res["stale"])

    @patch("httpx.Client.get")
    def test_nvd_429_without_cache_returns_503(self, mock_get):
        mock_resp = MagicMock()
        mock_resp.status_code = 429
        mock_get.return_value = mock_resp

        with self.assertRaises(ServiceUnavailableError):
            get_cve_enrichment("CVE-2024-23897")

    def test_invalid_cve_returns_validation_error(self):
        with self.assertRaises(ValidationError):
            get_cve_enrichment("INVALID-CVE")
        with self.assertRaises(ValidationError):
            get_cve_enrichment("CVE-2024-238")

    @patch("httpx.Client.get")
    def test_cve_2017_0144_parsing_and_noinfo_cwe(self, mock_get):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            "vulnerabilities": [
                {
                    "cve": {
                        "id": "CVE-2017-0144",
                        "descriptions": [
                            {
                                "lang": "en",
                                "value": "SMBv1 vulnerability (EternalBlue).",
                            }
                        ],
                        "metrics": {
                            "cvssMetricV31": [
                                {
                                    "type": "Primary",
                                    "cvssData": {
                                        "vectorString": "CVSS:3.1/AV:N/AC:L/PR:L/UI:N/S:U/C:H/I:H/A:H",
                                        "baseScore": 8.8,
                                    },
                                }
                            ]
                        },
                        "weaknesses": [
                            {
                                "description": [
                                    {"lang": "en", "value": "NVD-CWE-noinfo"}
                                ]
                            }
                        ],
                        "published": "2017-03-16T14:59:00.000Z",
                        "lastModified": "2017-03-16T14:59:00.000Z",
                    }
                }
            ]
        }
        mock_get.return_value = mock_resp

        res = get_cve_enrichment("CVE-2017-0144")

        self.assertEqual(res["cve_id"], "CVE-2017-0144")
        self.assertEqual(res["description"], "SMBv1 vulnerability (EternalBlue).")
        self.assertEqual(res["cvss_base"], 8.8)
        self.assertEqual(res["cvss_vector"], "CVSS:3.1/AV:N/AC:L/PR:L/UI:N/S:U/C:H/I:H/A:H")
        self.assertEqual(res["severity"], "High")
        self.assertEqual(res["cwes"], [])  # NVD-CWE-noinfo is filtered out safely without crashing

