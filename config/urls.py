from django.contrib import admin
from django.urls import path, include


urlpatterns = [
    path("mtef/", include("mtef.urls")),
    path('admin/', admin.site.urls),
    path('accounts/', include('accounts.urls')),
    path('reports/', include('reports.urls')),
    path('governance/', include('governance.urls')),
    path('', include('core.urls')),
]
from django.conf import settings
from django.conf.urls.static import static


# Serve uploaded documents and media during local development.
if settings.DEBUG:
    urlpatterns += static(
        settings.MEDIA_URL,
        document_root=settings.MEDIA_ROOT,
    )


# Serve uploaded documents and media during local development.
if settings.DEBUG:
    urlpatterns += static(
        settings.MEDIA_URL,
        document_root=settings.MEDIA_ROOT,
    )
