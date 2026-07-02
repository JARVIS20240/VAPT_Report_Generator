from rest_framework import serializers


class CveEnrichmentSerializer(serializers.Serializer):
    cve_id = serializers.CharField()
    description = serializers.CharField(allow_blank=True, required=False)
    cvss_vector = serializers.CharField(allow_blank=True, required=False)
    cvss_base = serializers.FloatField(allow_null=True, required=False)
    severity = serializers.CharField(required=False)
    cwes = serializers.ListField(child=serializers.CharField(), required=False)
    published_at = serializers.DateTimeField(allow_null=True, required=False)
    last_modified_at = serializers.DateTimeField(allow_null=True, required=False)
    refreshed_at = serializers.DateTimeField(required=False)
    stale = serializers.BooleanField(default=False)


class EpssEnrichmentSerializer(serializers.Serializer):
    cve_id = serializers.CharField()
    score = serializers.FloatField()
    percentile = serializers.FloatField()
    refreshed_at = serializers.DateTimeField(required=False)
    stale = serializers.BooleanField(default=False)


class CweCatalogSerializer(serializers.Serializer):
    cwe_id = serializers.CharField()
    name = serializers.CharField()
    description = serializers.CharField(allow_blank=True, required=False)
    weakness_abstraction = serializers.CharField(allow_blank=True, required=False)
