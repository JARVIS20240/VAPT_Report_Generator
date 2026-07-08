import sys
import os
import django

# Setup django
sys.path.append('d:/VAPT/VAPT_Report_Generator/backend')
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'vapt_central.settings.base')
django.setup()

from django.urls import get_resolver

resolver = get_resolver()
def dump_urls(resolver, prefix=''):
    for pattern in resolver.url_patterns:
        if hasattr(pattern, 'url_patterns'):
            print(f"INCLUDE: {prefix}{pattern.pattern}")
            dump_urls(pattern, prefix + str(pattern.pattern))
        else:
            print(f"PATH: {prefix}{pattern.pattern} -> {pattern.callback.__name__ if hasattr(pattern.callback, '__name__') else pattern.callback}")

with open('d:/VAPT/VAPT_Report_Generator/backend/url_dump.txt', 'w') as f:
    sys.stdout = f
    dump_urls(resolver)
    sys.stdout = sys.__stdout__
