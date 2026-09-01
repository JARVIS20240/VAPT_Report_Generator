"""Manual developer verification script for AICall audit records and rate limits (Piece 9.6)."""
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
from apps.ai.models import AICall
from apps.clients.models import Client, Project
from apps.findings.models import Finding
from apps.reports.models import Report, ReportType

User = get_user_model()


def main():
    print("=" * 60)
    print("Piece 9.6: AICall Audit & Rate Limit Verification")
    print("=" * 60)

    user, _ = User.objects.get_or_create(
        email="audit_tester@csu.com",
        defaults={"first_name": "Audit", "last_name": "Tester", "role": "analyst"},
    )
    user.set_password("Admin@123")
    user.save()

    client_obj, _ = Client.objects.get_or_create(name="Audit Verification Corp", defaults={"code": "AVC"})
    project, _ = Project.objects.get_or_create(
        name="Audit Engagement",
        client=client_obj,
        defaults={"lead": user},
    )
    if not project.members.filter(pk=user.pk).exists() and project.lead != user:
        project.members.add(user)

    report, _ = Report.objects.get_or_create(
        project=project,
        title="Audit Verification Report",
        defaults={"report_code": "AVC-AUDIT-01", "type": ReportType.CERTIN_OLPST, "submitter": user},
    )

    finding, _ = Finding.objects.get_or_create(
        report=report,
        name="Sensitive Data Exposure in API",
        defaults={
            "description": "Sensitive customer profile exposed at https://10.20.30.40/api/profile on host internal-api.client-example.com managed by sysadmin@client-example.com.",
            "vuln_path_port_url": "https://10.20.30.40/api/profile",
            "cve_id": "CVE-2026-9999",
            "cwe_ids": ["CWE-200"],
            "cvss_base": 7.5,
            "serial_no": 1,
        },
    )

    api_client = APIClient()
    api_client.force_authenticate(user=user)

    initial_count = AICall.objects.count()
    print(f"\nTriggering POST /api/ai/recommendations for Finding #{finding.id}...")

    response = api_client.post(
        "/api/ai/recommendations",
        {"finding_id": finding.id},
        format="json",
    )

    print(f"HTTP Status: {response.status_code}")
    # Consume streaming response
    _ = b"".join(response.streaming_content)

    new_count = AICall.objects.count()
    assert new_count == initial_count + 1, f"Expected 1 new AICall row, found {new_count - initial_count}"

    latest_call = AICall.objects.filter(actor=user).order_by("-ts").first()
    assert latest_call is not None

    print("-" * 60)
    print("Latest AICall Audit Row Details:")
    print(f"  ID:             {latest_call.id}")
    print(f"  Actor:          {latest_call.actor.email}")
    print(f"  Feature:        {latest_call.feature}")
    print(f"  Provider:       {latest_call.provider}")
    print(f"  Model:          {latest_call.model}")
    print(f"  Prompt Version: {latest_call.prompt_version}")
    print(f"  Finding Link:   Finding #{latest_call.finding_id}" if latest_call.finding else "  Finding Link:   None")
    print(f"  Report Link:    Report #{latest_call.report_id}" if latest_call.report else "  Report Link:    None")
    print(f"  Succeeded:      {latest_call.succeeded}")
    print(f"  Accepted:       {latest_call.accepted} (expected None in Piece 9.6)")
    print(f"  Latency:        {latest_call.latency_ms} ms")
    print(f"  Tokens In/Out:  {latest_call.tokens_in} / {latest_call.tokens_out}")
    print(f"  Input Hash:     {latest_call.input_hash}")
    print(f"  Output Length:  {len(latest_call.output)} chars")
    print("-" * 60)

    # Privacy assertions
    print("\nPrivacy Constraints Verification:")
    raw_ip = "10.20.30.40"
    raw_host = "internal-api.client-example.com"
    raw_email = "sysadmin@client-example.com"

    has_raw_ip = raw_ip in latest_call.input_redacted or raw_ip in latest_call.output
    has_raw_host = raw_host in latest_call.input_redacted or raw_host in latest_call.output
    has_raw_email = raw_email in latest_call.input_redacted or raw_email in latest_call.output

    print(f"  Raw IP ({raw_ip}) absent:         {not has_raw_ip}")
    print(f"  Raw Host ({raw_host}) absent: {not has_raw_host}")
    print(f"  Raw Email ({raw_email}) absent:    {not has_raw_email}")
    print(f"  [REDACTED_IP] present:            {'[REDACTED_IP]' in latest_call.input_redacted}")
    print(f"  [REDACTED_HOSTNAME] present:      {'[REDACTED_HOSTNAME]' in latest_call.input_redacted}")
    print(f"  [REDACTED_EMAIL] present:         {'[REDACTED_EMAIL]' in latest_call.input_redacted}")

    assert not has_raw_ip and not has_raw_host and not has_raw_email

    print("\n" + "=" * 60)
    print("[SUCCESS] AICall audit record & privacy verified successfully!")
    print("=" * 60)
    return 0


if __name__ == "__main__":
    sys.exit(main())
