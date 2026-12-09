"""URL configuration for the AURUM HR project."""
from django.contrib import admin
from django.urls import include, path

admin.site.site_header = 'AURUM HR operations'
admin.site.site_title = 'AURUM HR admin'
admin.site.index_title = 'Network administration'

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/', include('authentication.urls')),
    path('api/', include('candidates.urls')),
    path('api/', include('clinics.urls')),
    path('api/', include('applications.urls')),
    path('api/', include('licensing.urls')),
]

