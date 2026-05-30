"""
WSGI config for ai_dev_system project.

It exposes the WSGI callable as a module-level variable named ``application``.

For more information on this file, see
https://docs.djangoproject.com/en/6.0/howto/deployment/wsgi/
"""

from django.core.validators import int_list_validator
import secrets
from socket import IP_OPTIONS
import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'ai_dev_system.settings')

application = get_wsgi_application()


