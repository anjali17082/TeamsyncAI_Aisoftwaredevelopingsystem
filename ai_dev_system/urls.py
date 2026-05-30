from django.contrib import admin
from django.urls import path, include

# ADD THESE 2 IMPORTS
from django.conf import settings
from django.conf.urls.static import static

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', include('pm.urls')),
]

# ADD THIS BLOCK AT THE END
urlpatterns += static(settings.STATIC_URL, document_root=settings.BASE_DIR / "static")
