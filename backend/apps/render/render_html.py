import base64
import mimetypes
import os
import jinja2
from django.conf import settings
from .charts import generate_severity_chart

class RenderHTMLError(Exception):
    """Raised when rendering HTML template fails or template file is missing."""
    pass

TEMPLATES_DIR = os.path.join(os.path.dirname(__file__), "templates")
STATIC_DIR = os.path.join(os.path.dirname(__file__), "static")

def static_asset_helper(path: str) -> str:
    """
    Jinja2 helper matching Django's static() template tag.
    Reads static file from apps/render/static or Django STATIC_ROOT/STATICFILES_DIRS
    and returns a base64 data URI so static images render natively in srcDoc iframes,
    PDF engines, and standalone HTML files without external HTTP requests.
    """
    relative_path = path.lstrip("/")
    target_path = os.path.join(STATIC_DIR, relative_path)

    if not os.path.exists(target_path) and hasattr(settings, "STATIC_ROOT") and settings.STATIC_ROOT:
        target_path = os.path.join(settings.STATIC_ROOT, relative_path)

    # Fallback to alternate image extensions if requested file extension isn't found
    if not os.path.exists(target_path):
        base, ext = os.path.splitext(target_path)
        if ext.lower() in [".png", ".jpg", ".jpeg", ".webp"]:
            for alt_ext in [".jpeg", ".jpg", ".png", ".webp"]:
                cand = base + alt_ext
                if os.path.exists(cand) and os.path.isfile(cand):
                    target_path = cand
                    break

    if os.path.exists(target_path) and os.path.isfile(target_path):
        mime_type, _ = mimetypes.guess_type(target_path)
        mime_type = mime_type or "image/jpeg" if target_path.lower().endswith((".jpg", ".jpeg")) else (mime_type or "image/png")
        try:
            with open(target_path, "rb") as f:
                encoded = base64.b64encode(f.read()).decode("ascii")
                return f"data:{mime_type};base64,{encoded}"
        except Exception:
            pass

    static_url = getattr(settings, "STATIC_URL", "/static/")
    return f"{static_url}{relative_path}"

def _process_screenshots_and_media(context: dict) -> None:
    """
    Converts finding screenshots and appendix media from local file paths
    or /media/ URLs into base64 data URIs so they render cleanly in iframe srcDoc,
    PDF export engines, and standalone HTML files without broken 404 image links.
    """
    report_data = context.get("report", {})
    pts = report_data.get("penetration_tests", [])
    for pt in pts:
        for finding in pt.get("findings", []):
            for ss in finding.get("screenshots", []):
                file_path = ss.get("file_path")
                file_url = ss.get("file_url")

                target_disk_path = None
                if file_path and os.path.exists(file_path) and os.path.isfile(file_path):
                    target_disk_path = file_path
                elif file_url:
                    rel_url = file_url
                    if rel_url.startswith("/media/"):
                        rel_url = rel_url[len("/media/"):]
                    elif rel_url.startswith("media/"):
                        rel_url = rel_url[len("media/"):]

                    media_root = getattr(settings, "MEDIA_ROOT", None)
                    if media_root:
                        cand = os.path.join(media_root, rel_url)
                        if os.path.exists(cand) and os.path.isfile(cand):
                            target_disk_path = cand
                    if not target_disk_path:
                        base_dir = getattr(settings, "BASE_DIR", None)
                        if base_dir:
                            cand = os.path.join(base_dir, "media", rel_url)
                            if os.path.exists(cand) and os.path.isfile(cand):
                                target_disk_path = cand

                if target_disk_path:
                    mime_type, _ = mimetypes.guess_type(target_disk_path)
                    mime_type = mime_type or "image/png"
                    try:
                        with open(target_disk_path, "rb") as f:
                            encoded = base64.b64encode(f.read()).decode("ascii")
                            ss["file_url"] = f"data:{mime_type};base64,{encoded}"
                    except Exception:
                        pass

    for app in report_data.get("appendices", []):
        img = app.get("image")
        if img and isinstance(img, str) and not img.startswith("data:"):
            if os.path.exists(img) and os.path.isfile(img):
                mime_type, _ = mimetypes.guess_type(img)
                mime_type = mime_type or "image/png"
                try:
                    with open(img, "rb") as f:
                        encoded = base64.b64encode(f.read()).decode("ascii")
                        app["image"] = f"data:{mime_type};base64,{encoded}"
                except Exception:
                    pass

def render_report_html(context: dict) -> str:
    """
    Renders report_preview.html with the given context dict.
    Returns a self-contained HTML string with inlined preview.css.
    """
    if not isinstance(context, dict) or "report" not in context:
        raise RenderHTMLError("Invalid context dictionary: missing 'report' key")

    template_path = os.path.join(TEMPLATES_DIR, "report_preview.html")
    css_path = os.path.join(TEMPLATES_DIR, "preview.css")

    if not os.path.exists(template_path):
        raise RenderHTMLError(f"Template file missing at {template_path}")
    if not os.path.exists(css_path):
        raise RenderHTMLError(f"CSS file missing at {css_path}")

    # Process finding screenshots to convert local/media files to base64
    _process_screenshots_and_media(context)

    # Generate severity chart image as base64 data URI string
    try:
        report_data = context.get("report", {})
        pts = report_data.get("penetration_tests", [])
        if pts and isinstance(pts, list) and len(pts) > 0:
            severity_counts = pts[0].get("severity_counts", {})
        else:
            severity_counts = {"critical": 0, "high": 0, "medium": 0, "low": 0, "info": 0}

        chart_png_bytes = generate_severity_chart(severity_counts)
        severity_chart_base64 = base64.b64encode(chart_png_bytes).decode("ascii")
    except Exception as e:
        raise RenderHTMLError(f"Failed to generate severity chart: {e}") from e

    try:
        env = jinja2.Environment(
            loader=jinja2.FileSystemLoader(TEMPLATES_DIR),
            autoescape=True
        )
        env.globals["static"] = static_asset_helper
        template = env.get_template("report_preview.html")
        rendered_html = template.render(
            context=context,
            report=context.get("report"),
            severity_chart_base64=severity_chart_base64
        )
    except jinja2.TemplateError as e:
        raise RenderHTMLError(f"Jinja2 template rendering failed: {e}") from e
    except Exception as e:
        raise RenderHTMLError(f"Unexpected error during template rendering: {e}") from e

    try:
        with open(css_path, "r", encoding="utf-8") as f:
            css_content = f.read()
    except Exception as e:
        raise RenderHTMLError(f"Failed to read preview.css: {e}") from e

    # Inline preview.css into <style> tag for iframe srcDoc compatibility
    if '<link rel="stylesheet" href="preview.css">' in rendered_html:
        rendered_html = rendered_html.replace(
            '<link rel="stylesheet" href="preview.css">',
            f"<style>\n{css_content}\n</style>"
        )
    else:
        # Fallback if link tag was removed or changed
        rendered_html = rendered_html.replace("</head>", f"<style>\n{css_content}\n</style>\n</head>")

    return rendered_html

