"""CVSS v3.1 helper endpoints — pure compute, no models, no auth side effects."""
from __future__ import annotations

from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from .serializers import (
    ParseOutputSerializer,
    ScoreInputSerializer,
    ScoreOutputSerializer,
)
from .services import CvssVectorError, parse, score


class CvssScoreView(APIView):
    """POST {vector} → {base, temporal, environmental, severity}."""

    permission_classes = [IsAuthenticated]

    def post(self, request: Request) -> Response:
        in_ser = ScoreInputSerializer(data=request.data)
        in_ser.is_valid(raise_exception=True)
        try:
            result = score(in_ser.validated_data["vector"])
        except CvssVectorError as exc:
            return Response({"vector": [str(exc)]}, status=status.HTTP_400_BAD_REQUEST)
        return Response(ScoreOutputSerializer(result).data)


class CvssParseView(APIView):
    """GET ?vector=... → {vector, metrics{...}}."""

    permission_classes = [IsAuthenticated]

    def get(self, request: Request) -> Response:
        vector = request.query_params.get("vector", "")
        try:
            result = parse(vector)
        except CvssVectorError as exc:
            return Response({"vector": [str(exc)]}, status=status.HTTP_400_BAD_REQUEST)
        return Response(ParseOutputSerializer(result).data)
