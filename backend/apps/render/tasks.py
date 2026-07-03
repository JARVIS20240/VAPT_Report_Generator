import os
import shutil
import tempfile
import subprocess
import logging
from celery import shared_task
from django.conf import settings
from apps.reports.models import Report
from .services import render_docx

logger = logging.getLogger(__name__)

@shared_task(bind=True, max_retries=3)
def render_pdf_task(self, report_id, template_path, output_pdf_path):
    soffice_path = shutil.which("soffice")
    
    # --- NEW: Windows Fallback ---
    # --- ENHANCED: Aggressive Windows Fallback ---
    if not soffice_path and os.name == 'nt':
        common_paths = [
            r"C:\Program Files\LibreOffice\program\soffice.exe",
        ]
        for path in common_paths:
            if os.path.exists(path):
                soffice_path = path
                break
            
    if not soffice_path:
        logger.critical("LibreOffice not found on worker PATH or default Windows location")
        raise RuntimeError("LibreOffice not found on worker PATH")
        
    if not os.path.exists(template_path):
        raise FileNotFoundError(f"Template path missing: {template_path}")

    # Use a safe temp directory
    reports_tmp_dir = os.path.join(tempfile.gettempdir(), "reports")
    os.makedirs(reports_tmp_dir, exist_ok=True)
    
    fd, temp_docx_path = tempfile.mkstemp(suffix='.docx', prefix=f'report_{report_id}_', dir=reports_tmp_dir)
    os.close(fd)
    
    try:
        report = Report.objects.get(pk=report_id)
        render_docx(report, template_path, temp_docx_path)
        
        output_dir = reports_tmp_dir
        expected_pdf_name = os.path.splitext(os.path.basename(temp_docx_path))[0] + ".pdf"
        expected_pdf_path = os.path.join(output_dir, expected_pdf_name)
        
        # --- FIX: Safe LibreOffice Command (No TOC Flag) ---
        cmd = [soffice_path, "--headless", "--convert-to", "pdf", "--outdir", output_dir, temp_docx_path]
        result = subprocess.run(cmd, shell=False, capture_output=True, timeout=120)
            
        if result.returncode == 0 and os.path.exists(expected_pdf_path):
            os.makedirs(os.path.dirname(output_pdf_path), exist_ok=True)
            shutil.move(expected_pdf_path, output_pdf_path)
            return output_pdf_path
        else:
            stderr_out = result.stderr.decode() if result.stderr else "Timeout or Unknown Error"
            logger.error(f"LibreOffice failed: {stderr_out[:500]}")
            if os.path.exists(expected_pdf_path):
                os.remove(expected_pdf_path)
            raise Exception(f"LibreOffice failed: {stderr_out[:500]}")
            
    except Exception as exc:
        # Avoid retry on RuntimeError / FileNotFoundError raised above
        if isinstance(exc, (RuntimeError, FileNotFoundError, Report.DoesNotExist)):
            raise exc
            
        countdown = 2 ** self.request.retries * 60
        raise self.retry(exc=exc, countdown=countdown)
    finally:
        if os.path.exists(temp_docx_path):
            try:
                os.remove(temp_docx_path)
            except Exception as e:
                logger.error(f"Failed to cleanup temp docx: {e}")
