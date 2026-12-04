from django.urls import path

from library import views

app_name = 'library'

urlpatterns = [
    path('', views.MyLibraryView.as_view(), name='my-library'),
    path('add/<int:book_pk>/', views.EntryCreateView.as_view(), name='entry-create'),
    path('<int:pk>/edit/', views.EntryUpdateView.as_view(), name='entry-update'),
    path('<int:pk>/remove/', views.EntryDeleteView.as_view(), name='entry-delete'),
    path('<int:pk>/status/<str:status>/', views.EntryStatusView.as_view(), name='entry-status'),
]
