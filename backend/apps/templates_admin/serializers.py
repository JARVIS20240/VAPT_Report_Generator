import os
import zipfile
from rest_framework import serializers
from .models import ReportTemplate
from .services import extract_jinja_tags

class ReportTemplateSerializer(serializers.ModelSerializer):
    class Meta:
        model = ReportTemplate
        fields = (
            "id", "name", "file", "is_default", "owner", 
            "detected_tags", "created_at", "updated_at"
        )
        read_only_fields = ("id", "owner", "detected_tags", "created_at", "updated_at")

    def validate_file(self, value):
        if not value:
            return value

        # 1. Extension must be .docx (case-insensitive)
        ext = os.path.splitext(value.name)[1].lower()
        if ext != '.docx':
            raise serializers.ValidationError("Only .docx files are allowed.")

        # 2. File size must be under 10MB
        max_size = 10 * 1024 * 1024
        if value.size > max_size:
            raise serializers.ValidationError("File size must be under 10MB.")

        # 3. Must be a valid ZIP containing word/document.xml
        try:
            with zipfile.ZipFile(value, 'r') as docx:
                if 'word/document.xml' not in docx.namelist():
                    raise serializers.ValidationError("Invalid .docx format: missing word/document.xml.")
        except zipfile.BadZipFile:
            raise serializers.ValidationError("File is not a valid ZIP archive.")
        except Exception:
            raise serializers.ValidationError("Error reading the uploaded file.")
            
        # Reset file pointer after zip reading
        value.seek(0)
        return value

    def save(self, **kwargs):
        # We need to save the model first to have the file on disk before running detection
        instance = super().save(**kwargs)
        
        # Check if file was updated
        if 'file' in self.validated_data and instance.file:
            tags = extract_jinja_tags(instance.file.path)
            instance.detected_tags = tags
            instance.save(update_fields=["detected_tags"])
            
        return instance
