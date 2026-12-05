from django.urls import path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from rest_framework.routers import DefaultRouter

from api import views

app_name = 'api'

router = DefaultRouter()
router.register('books', views.BookViewSet, basename='book')
router.register('reviews', views.ReviewViewSet, basename='review')
router.register('clubs', views.ClubViewSet, basename='club')
router.register('my-reading-list', views.ReadingListViewSet, basename='reading-list')

urlpatterns = [
    path('auth/token/', views.ObtainTokenView.as_view(), name='token'),
    path('schema/', SpectacularAPIView.as_view(), name='schema'),
    path('docs/', SpectacularSwaggerView.as_view(url_name='api:schema'), name='docs'),
] + router.urls
