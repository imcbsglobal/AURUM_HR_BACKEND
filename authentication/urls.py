"""Routes for login, registration and session endpoints."""
from django.urls import path

from . import views

urlpatterns = [
    path('health/', views.health, name='health'),
    path('auth/google/', views.GoogleAuthView.as_view(), name='google-auth'),
    path('auth/google/config/', views.google_config, name='google-config'),
    path('auth/register/', views.SignupView.as_view(), name='register'),
    path('auth/login/', views.LoginView.as_view(), name='login'),
    path('auth/me/', views.MeView.as_view(), name='me'),
    path('auth/logout/', views.LogoutView.as_view(), name='logout'),
    path('operations/settings/verification/', views.VerificationSettingsView.as_view(), name='verification-settings'),
]
