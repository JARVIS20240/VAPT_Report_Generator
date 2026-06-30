import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from apps.enrichment.models import CWECatalog


class Command(BaseCommand):
    help = "Seed local CWE database catalog from bundled MITRE XML ZIP"

    def handle(self, *args, **options):
        cwe_zip_path = (
            Path(__file__).resolve().parent.parent.parent
            / "fixtures"
            / "cwec_latest.xml.zip"
        )
        if not cwe_zip_path.exists():
            raise CommandError(f"Fixture not found at: {cwe_zip_path}")

        self.stdout.write(f"Reading fixture from: {cwe_zip_path}")

        created_count = 0
        updated_count = 0
        skipped_count = 0

        with zipfile.ZipFile(cwe_zip_path) as z:
            xml_filenames = [name for name in z.namelist() if name.endswith(".xml")]
            if not xml_filenames:
                raise CommandError("No XML file found inside the ZIP archive.")
            xml_filename = xml_filenames[0]
            self.stdout.write(f"Parsing XML file: {xml_filename}")

            with z.open(xml_filename) as f:
                tree = ET.parse(f)
                root = tree.getroot()

        # The namespace is usually http://cwe.mitre.org/cwe-7
        ns_url = ""
        if root.tag.startswith("{"):
            ns_url = root.tag.split("}")[0][1:]

        ns = {"ns": ns_url} if ns_url else {}

        def get_tag_path(path_str):
            if ns_url:
                parts = path_str.split("/")
                ns_parts = [f"{{{ns_url}}}{part}" for part in parts]
                return "/".join(ns_parts)
            return path_str

        # Weaknesses
        weaknesses_node = root.find(get_tag_path("Weaknesses"))
        weakness_tag = f"{{{ns_url}}}Weakness" if ns_url else "Weakness"
        description_tag = f"{{{ns_url}}}Description" if ns_url else "Description"

        entries_to_save = []

        if weaknesses_node is not None:
            for weakness in weaknesses_node.findall(weakness_tag):
                w_id = weakness.attrib.get("ID")
                name = weakness.attrib.get("Name")
                abstraction = weakness.attrib.get("Abstraction", "")

                desc_node = weakness.find(description_tag)
                description = (
                    desc_node.text.strip()
                    if desc_node is not None and desc_node.text
                    else ""
                )

                if w_id and name:
                    cwe_id = f"CWE-{w_id}"
                    entries_to_save.append(
                        {
                            "cwe_id": cwe_id,
                            "name": name,
                            "description": description,
                            "weakness_abstraction": abstraction,
                        }
                    )
                else:
                    skipped_count += 1

        # Categories
        categories_node = root.find(get_tag_path("Categories"))
        category_tag = f"{{{ns_url}}}Category" if ns_url else "Category"
        if categories_node is not None:
            for category in categories_node.findall(category_tag):
                c_id = category.attrib.get("ID")
                name = category.attrib.get("Name")

                desc_node = category.find(description_tag)
                description = (
                    desc_node.text.strip()
                    if desc_node is not None and desc_node.text
                    else ""
                )

                if c_id and name:
                    cwe_id = f"CWE-{c_id}"
                    entries_to_save.append(
                        {
                            "cwe_id": cwe_id,
                            "name": name,
                            "description": description,
                            "weakness_abstraction": "Category",
                        }
                    )
                else:
                    skipped_count += 1

        # Views
        views_node = root.find(get_tag_path("Views"))
        view_tag = f"{{{ns_url}}}View" if ns_url else "View"
        objective_tag = f"{{{ns_url}}}Objective" if ns_url else "Objective"
        if views_node is not None:
            for view in views_node.findall(view_tag):
                v_id = view.attrib.get("ID")
                name = view.attrib.get("Name")

                desc_node = view.find(description_tag)
                if desc_node is None:
                    desc_node = view.find(objective_tag)
                description = (
                    desc_node.text.strip()
                    if desc_node is not None and desc_node.text
                    else ""
                )

                if v_id and name:
                    cwe_id = f"CWE-{v_id}"
                    entries_to_save.append(
                        {
                            "cwe_id": cwe_id,
                            "name": name,
                            "description": description,
                            "weakness_abstraction": "View",
                        }
                    )
                else:
                    skipped_count += 1


        self.stdout.write(
            f"Parsed {len(entries_to_save)} total entries. Writing to database..."
        )

        with transaction.atomic():
            for entry in entries_to_save:
                obj, created = CWECatalog.objects.update_or_create(
                    cwe_id=entry["cwe_id"],
                    defaults={
                        "name": entry["name"],
                        "description": entry["description"],
                        "weakness_abstraction": entry["weakness_abstraction"],
                    },
                )
                if created:
                    created_count += 1
                else:
                    updated_count += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"CWE Catalog Seeding Completed:\n"
                f"  Created: {created_count}\n"
                f"  Updated: {updated_count}\n"
                f"  Skipped: {skipped_count}"
            )
        )
