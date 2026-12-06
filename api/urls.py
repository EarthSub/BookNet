from django.urls import path
from django.utils.csp import CSP
from django.views.decorators.csp import csp_override
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from rest_framework.routers import DefaultRouter

from api import views

app_name = 'api'

SWAGGER_CSP = {
    'default-src': [CSP.SELF],
    'script-src': [CSP.SELF, CSP.UNSAFE_INLINE, 'https://cdn.jsdelivr.net'],
    'style-src': [CSP.SELF, CSP.UNSAFE_INLINE, 'https://cdn.jsdelivr.net'],
    'img-src': [CSP.SELF, 'data:', 'https://cdn.jsdelivr.net'],
    'connect-src': [CSP.SELF],
    'object-src': [CSP.NONE],
    'frame-ancestors': [CSP.NONE],
}

router = DefaultRouter()
router.register('books', views.BookViewSet, basename='book')
router.register('reviews', views.ReviewViewSet, basename='review')
router.register('clubs', views.ClubViewSet, basename='club')
router.register('my-reading-list', views.ReadingListViewSet, basename='reading-list')

urlpatterns = [
    path('auth/token/', views.ObtainTokenView.as_view(), name='token'),
    path('schema/', SpectacularAPIView.as_view(), name='schema'),
    path('docs/', csp_override(SWAGGER_CSP)(SpectacularSwaggerView.as_view(url_name='api:schema')), name='docs'),
] + router.urls
