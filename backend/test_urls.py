import os
import django
from django.urls import resolve, Resolver404

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "vapt_central.settings")
django.setup()

try:
    match = resolve('/api/reports/12/export')
    print("MATCH EXACT:", match.func, match.view_name)
except Resolver404:
    print("RESOLVER 404 EXACT")

try:
    match = resolve('/api/reports/12/export/')
    print("MATCH SLASH:", match.func, match.view_name)
except Resolver404:
    print("RESOLVER 404 SLASH")

try:
    match = resolve('/api/reports/12/export?format=pdf')
    print("MATCH QUERY:", match.func, match.view_name)
except Resolver404:
    print("RESOLVER 404 QUERY")
