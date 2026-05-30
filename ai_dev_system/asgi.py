import os

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'ai_dev_system.settings')

import django
django.setup()

from channels.routing import ProtocolTypeRouter, URLRouter
from django.core.asgi import get_asgi_application
from channels.auth import AuthMiddlewareStack
import pm.routing

application = ProtocolTypeRouter({
    "http": get_asgi_application(),

    "websocket": AuthMiddlewareStack(
        URLRouter(
            pm.routing.websocket_urlpatterns
        )
    ),
})