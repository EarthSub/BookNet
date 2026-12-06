from django.urls import path

from notifications import views

app_name = 'notifications'

urlpatterns = [
    path('', views.NotificationListView.as_view(), name='notification-list'),
    path('read-all/', views.MarkAllReadView.as_view(), name='mark-all-read'),
    path('<int:pk>/read/', views.NotificationReadView.as_view(), name='notification-read'),
]
