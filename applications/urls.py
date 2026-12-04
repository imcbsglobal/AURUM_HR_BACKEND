from django.urls import path

from . import views

urlpatterns = [
    path('applications/<int:pk>/cv/', views.ApplicationCvFileView.as_view(), name='application-cv-file'),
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
    # Public endpoints (no authentication required)
    path('public/clinic/<int:clinic_id>/vacancies/', views.PublicClinicVacanciesView.as_view(), name='public-clinic-vacancies'),
    path('public/resume/parse/', views.PublicResumeParseView.as_view(), name='public-resume-parse'),
    path('public/vacancy/<int:vacancy_id>/apply/', views.PublicApplyView.as_view(), name='public-apply'),
]
