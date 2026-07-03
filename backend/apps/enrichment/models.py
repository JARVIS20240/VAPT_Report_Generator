from django.db import models


class CVECache(models.Model):
    cve_id = models.CharField(max_length=32, primary_key=True)
    description = models.TextField(blank=True)
    cvss_vector = models.CharField(max_length=200, blank=True)
    cvss_base = models.DecimalField(
        max_digits=3, decimal_places=1, null=True, blank=True
    )
    cwes = models.JSONField(default=list, blank=True)
    published_at = models.DateTimeField(null=True, blank=True)
    last_modified_at = models.DateTimeField(null=True, blank=True)
    refreshed_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "CVE Cache Entry"
        verbose_name_plural = "CVE Cache Entries"

    def __str__(self) -> str:
        return self.cve_id


class EPSSCache(models.Model):
    cve_id = models.CharField(max_length=32, primary_key=True)
    score = models.DecimalField(max_digits=5, decimal_places=4)
    percentile = models.DecimalField(max_digits=5, decimal_places=4)
    refreshed_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "EPSS Cache Entry"
        verbose_name_plural = "EPSS Cache Entries"

    def __str__(self) -> str:
        return f"{self.cve_id} (Score: {self.score})"


class CWECatalog(models.Model):
    cwe_id = models.CharField(max_length=16, primary_key=True)
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    weakness_abstraction = models.CharField(max_length=50, blank=True)

    class Meta:
        verbose_name = "CWE Catalog Entry"
        verbose_name_plural = "CWE Catalog Entries"
        ordering = ["cwe_id"]

    def __str__(self) -> str:
        return f"{self.cwe_id}: {self.name}"
