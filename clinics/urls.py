"""Routes for the operations clinic directory."""
from django.urls import path

from . import views
from .vacancies import views as vacancy_views

urlpatterns = [
    path('operations/clinics/', views.OperationsClinicsView.as_view(), name='operations-clinics'),
    path(
        'operations/clinics/<int:user_id>/',
        views.OperationsClinicManageView.as_view(),
        name='operations-clinic-manage',
    ),
    path(
        'operations/clinics/<int:user_id>/verification/',
        views.OperationsClinicVerificationView.as_view(),
        name='operations-clinic-verification',
    ),
    path('clinic/profile/', views.ClinicProfileView.as_view(), name='clinic-profile'),
    path('clinic/documents/', views.ClinicDocumentsView.as_view(), name='clinic-documents'),
    path('clinic/documents/<int:pk>/file/', views.ClinicDocumentFileView.as_view(), name='clinic-document-file'),
    path('clinic/vacancies/', vacancy_views.ClinicVacancyListView.as_view(), name='clinic-vacancies'),
    path('clinic/vacancies/<int:pk>/', vacancy_views.ClinicVacancyDetailView.as_view(), name='clinic-vacancy-detail'),
    path('vacancies/', vacancy_views.CandidateVacancyListView.as_view(), name='candidate-vacancies'),
    path('operations/vacancies/', vacancy_views.OperationsVacancyListView.as_view(), name='operations-vacancies'),
]
