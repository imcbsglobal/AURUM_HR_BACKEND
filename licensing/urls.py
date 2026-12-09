from django.urls import path

from . import views


urlpatterns = [
    path('license/status/', views.status, name='license-status'),
]

