from django.urls import path

from . import views

urlpatterns = [
    path('vacancies/<int:pk>/apply/', views.CandidateApplyView.as_view(), name='candidate-apply'),
    path('applications/mine/', views.CandidateApplicationsView.as_view(), name='candidate-applications'),
    path('operations/applications/', views.OperationsApplicationsView.as_view(), name='operations-applications'),
    path(
        'operations/applications/<int:pk>/share/',
        views.OperationsApplicationShareView.as_view(),
        name='operations-application-share',
    ),
    path('clinic/applications/', views.ClinicApplicationsView.as_view(), name='clinic-applications'),
    path(
        'clinic/applications/<int:pk>/',
        views.ClinicApplicationUpdateView.as_view(),
        name='clinic-application-update',
    ),
]
