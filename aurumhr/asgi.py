"""ASGI config for the AURUM HR project."""
import os

from django.core.asgi import get_asgi_application

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'aurumhr.settings')

application = get_asgi_application()
