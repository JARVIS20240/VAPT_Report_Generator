from django.http import Http404
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework import status

from apps.enrichment.services_nvd import get_cve_enrichment, CVENotFoundError
from apps.enrichment.services_epss import get_epss_enrichment, EPSSNotFoundError
from apps.enrichment.models import CWECatalog
from apps.enrichment.serializers import (
    CveEnrichmentSerializer,
    EpssEnrichmentSerializer,
    CweCatalogSerializer,
)


class CveEnrichmentView(APIView):
    permission_classes = (IsAuthenticated,)

    def get(self, request, cve_id):
        try:
            data = get_cve_enrichment(cve_id)
            serializer = CveEnrichmentSerializer(data)
            return Response(serializer.data, status=status.HTTP_200_OK)
        except CVENotFoundError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_404_NOT_FOUND)


class EpssEnrichmentView(APIView):
    permission_classes = (IsAuthenticated,)

    def get(self, request, cve_id):
        try:
            data = get_epss_enrichment(cve_id)
            serializer = EpssEnrichmentSerializer(data)
            return Response(serializer.data, status=status.HTTP_200_OK)
        except EPSSNotFoundError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_404_NOT_FOUND)


class CweView(APIView):
    permission_classes = (IsAuthenticated,)

    def get(self, request, cwe_id):
        cwe_id_str = cwe_id.strip().upper()
        if not cwe_id_str.startswith("CWE-"):
            cwe_id_str = f"CWE-{cwe_id_str}"
        try:
            cwe = CWECatalog.objects.get(cwe_id=cwe_id_str)
        except CWECatalog.DoesNotExist:
            raise Http404(f"CWE with ID {cwe_id_str} not found in local catalog.")

        serializer = CweCatalogSerializer(cwe)
        return Response(serializer.data, status=status.HTTP_200_OK)
