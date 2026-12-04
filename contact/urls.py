from django.urls import path

from contact import views

app_name = 'contact'

urlpatterns = [
    path('', views.ContactView.as_view(), name='contact'),
    path('thanks/', views.ContactThanksView.as_view(), name='thanks'),
]
