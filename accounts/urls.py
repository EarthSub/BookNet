from django.contrib.auth.views import LogoutView
from django.urls import path

from accounts import views

app_name = 'accounts'

urlpatterns = [
    path('register/', views.RegisterView.as_view(), name='register'),
    path('login/', views.UserLoginView.as_view(), name='login'),
    path('logout/', LogoutView.as_view(), name='logout'),
    path('profile/', views.MyProfileRedirectView.as_view(), name='profile-me'),
    path('profile/edit/', views.ProfileUpdateView.as_view(), name='profile-edit'),
    path('users/<str:username>/', views.ProfileDetailView.as_view(), name='profile-detail'),
    path('password-change/', views.UserPasswordChangeView.as_view(), name='password-change'),
    path('password-reset/', views.UserPasswordResetView.as_view(), name='password-reset'),
    path('password-reset/done/', views.UserPasswordResetDoneView.as_view(), name='password-reset-done'),
    path('reset/<uidb64>/<token>/', views.UserPasswordResetConfirmView.as_view(), name='password-reset-confirm'),
    path('reset/done/', views.UserPasswordResetCompleteView.as_view(), name='password-reset-complete'),
    path('delete/', views.AccountDeleteView.as_view(), name='delete-account'),
]
