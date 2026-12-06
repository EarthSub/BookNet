
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path('admin/', admin.site.urls),
    path('accounts/', include('accounts.urls')),
    path('catalog/', include('catalog.urls')),
    path('clubs/', include('clubs.urls')),
    path('reviews/', include('reviews.urls')),
    path('library/', include('library.urls')),
    path('contact/', include('contact.urls')),
    path('notifications/', include('notifications.urls')),
    path('api/', include('api.urls')),
    path('', include('core.urls')),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
