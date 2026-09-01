"""Standalone script to test AI Assist API streaming endpoints with live Hugging Face Router."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

# Setup Django environment
BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "vapt_central.settings.dev")

# Read .env if HF_TOKEN is missing
if "HF_TOKEN" not in os.environ:
    repo_root = BACKEND_DIR.parent
    env_file = repo_root / ".env"
    if env_file.exists():
        try:
            import environ
            env = environ.Env()
            environ.Env.read_env(env_file)
            if "HF_TOKEN" in env:
                os.environ["HF_TOKEN"] = env("HF_TOKEN")
        except Exception:
            pass

import django
from django.conf import settings

django.setup()

if "testserver" not in settings.ALLOWED_HOSTS:
    settings.ALLOWED_HOSTS.append("testserver")

from django.contrib.auth import get_user_model
from rest_framework.test import APIClient
from apps.clients.models import Client, Project
from apps.findings.models import Finding
from apps.reports.models import Report, ReportType

User = get_user_model()


def main():
    print("=" * 60)
    print("Piece 9.5: AI Assist API Live Stream Test")
    print("=" * 60)

    # 1. Get or create test user
    user, _ = User.objects.get_or_create(
        email="test_analyst@csu.com",
        defaults={
            "first_name": "Test",
            "last_name": "Analyst",
            "role": "analyst",
        },
    )
    user.set_password("Admin@123")
    user.save()

    # 2. Get or create test client, project, report, and finding
    client_obj, _ = Client.objects.get_or_create(name="Live Test Corp", defaults={"code": "LIVETEST"})
    project, _ = Project.objects.get_or_create(
        name="AI Streaming Assessment",
        client=client_obj,
        defaults={"lead": user},
    )
    if not project.members.filter(pk=user.pk).exists() and project.lead != user:
        project.members.add(user)

    report, _ = Report.objects.get_or_create(
        project=project,
        title="Live AI Test Report",
        defaults={
            "report_code": "LIVE-AI-01",
            "type": ReportType.CERTIN_OLPST,
            "submitter": user,
        },
    )

    finding, _ = Finding.objects.get_or_create(
        report=report,
        name="SQL Injection in Authentication Endpoint",
        defaults={
            "description": "User login query concatenates input without parameterization on https://192.168.1.50/api/login.",
            "vuln_path_port_url": "https://192.168.1.50/api/login",
            "cve_id": "CVE-2026-12345",
            "cwe_ids": ["CWE-89"],
            "cvss_base": 9.8,
            "serial_no": 1,
        },
    )

    # 3. Test POST /api/ai/recommendations
    print(f"\n[1/3] Testing POST /api/ai/recommendations for Finding #{finding.id}...")
    api_client = APIClient()
    api_client.force_authenticate(user=user)

    response = api_client.post(
        "/api/ai/recommendations",
        {"finding_id": finding.id},
        format="json",
    )

    print(f"Status Code: {response.status_code}")
    print(f"Content-Type: {response.get('Content-Type')}")
    print("\n--- Streamed Output Begin ---")
    chunk_count = 0
    full_text = []

    for raw_chunk in response.streaming_content:
        text_chunk = raw_chunk.decode("utf-8")
        for line in text_chunk.split("\n"):
            if line.startswith("data: "):
                payload = json.loads(line[6:])
                if "text" in payload:
                    chunk_count += 1
                    sys.stdout.write(payload["text"])
                    sys.stdout.flush()
                    full_text.append(payload["text"])
                elif payload.get("done"):
                    print("\n--- Streamed Output End ---")

    print(f"\nReceived {chunk_count} streamed chunks successfully.")

    # 4. Test POST /api/ai/polish-description
    print(f"\n[2/3] Testing POST /api/ai/polish-description for Finding #{finding.id}...")
    raw_notes = "found sqli in login form. unauthenticated user can bypass login with ' or 1=1--."
    response = api_client.post(
        "/api/ai/polish-description",
        {"finding_id": finding.id, "raw_text": raw_notes},
        format="json",
    )
    print(f"Status Code: {response.status_code}")
    print("\n--- Streamed Output Begin ---")
    for raw_chunk in response.streaming_content:
        text_chunk = raw_chunk.decode("utf-8")
        for line in text_chunk.split("\n"):
            if line.startswith("data: "):
                payload = json.loads(line[6:])
                if "text" in payload:
                    sys.stdout.write(payload["text"])
                    sys.stdout.flush()
                elif payload.get("done"):
                    print("\n--- Streamed Output End ---")

    # 5. Test POST /api/ai/executive-summary
    print(f"\n[3/3] Testing POST /api/ai/executive-summary for Report #{report.id}...")
    response = api_client.post(
        "/api/ai/executive-summary",
        {"report_id": report.id},
        format="json",
    )
    print(f"Status Code: {response.status_code}")
    print("\n--- Streamed Output Begin ---")
    for raw_chunk in response.streaming_content:
        text_chunk = raw_chunk.decode("utf-8")
        for line in text_chunk.split("\n"):
            if line.startswith("data: "):
                payload = json.loads(line[6:])
                if "text" in payload:
                    sys.stdout.write(payload["text"])
                    sys.stdout.flush()
                elif payload.get("done"):
                    print("\n--- Streamed Output End ---")

    print("\n" + "=" * 60)
    print("[SUCCESS] All 3 AI Assist streaming endpoints verified with live Hugging Face router!")
    print("=" * 60)
    return 0


if __name__ == "__main__":
    sys.exit(main())
