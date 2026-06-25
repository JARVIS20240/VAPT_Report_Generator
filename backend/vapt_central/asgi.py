import os

from django.core.asgi import get_asgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "vapt_central.settings.dev")

application = get_asgi_application()
