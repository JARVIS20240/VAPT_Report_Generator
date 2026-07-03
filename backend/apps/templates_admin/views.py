from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import IsAdminUser
from django.db import transaction
from .models import ReportTemplate
from .serializers import ReportTemplateSerializer

class ReportTemplateViewSet(viewsets.ModelViewSet):
    queryset = ReportTemplate.objects.all().order_by('-created_at')
    serializer_class = ReportTemplateSerializer
    permission_classes = [IsAdminUser]

    def perform_create(self, serializer):
        serializer.save(owner=self.request.user)

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        if instance.is_default:
            return Response(
                {"detail": "Cannot delete the default template. Set another template as default first."},
                status=status.HTTP_400_BAD_REQUEST
            )
        return super().destroy(request, *args, **kwargs)

    @action(detail=True, methods=['post'], url_path='set-default')
    @transaction.atomic
    def set_default(self, request, pk=None):
        instance = self.get_object()
        if instance.is_default:
            return Response({"detail": "Template is already the default."}, status=status.HTTP_200_OK)

        # Unset current default
        ReportTemplate.objects.filter(is_default=True).update(is_default=False)
        
        # Set new default
        instance.is_default = True
        instance.save(update_fields=['is_default'])
        
        serializer = self.get_serializer(instance)
        return Response(serializer.data, status=status.HTTP_200_OK)
