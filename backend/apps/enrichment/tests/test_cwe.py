from django.test import TestCase
from django.core.management import call_command
from apps.enrichment.models import CWECatalog


class CweTestCase(TestCase):
    def test_seed_cwe_command_and_fetch(self):
        # Verify DB is empty first
        CWECatalog.objects.all().delete()
        self.assertEqual(CWECatalog.objects.count(), 0)

        # Call management command
        call_command("seed_cwe")

        # Assert rows were created in DB
        count = CWECatalog.objects.count()
        self.assertTrue(count > 1000)  # We expect 1391 entries

        # Retrieve specific entry
        cwe_1004 = CWECatalog.objects.get(cwe_id="CWE-1004")
        self.assertEqual(cwe_1004.name, "Sensitive Cookie Without 'HttpOnly' Flag")
        self.assertIn("HttpOnly flag", cwe_1004.description)
        self.assertEqual(cwe_1004.weakness_abstraction, "Variant")

        # Retrieve a View
        cwe_1000 = CWECatalog.objects.get(cwe_id="CWE-1000")
        self.assertEqual(cwe_1000.name, "Research Concepts")
        self.assertEqual(cwe_1000.weakness_abstraction, "View")
