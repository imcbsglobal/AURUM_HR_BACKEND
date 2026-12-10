"""Routes for candidate self-service and the operations candidate directory."""
from django.urls import path

from . import views

urlpatterns = [
    path('profile/candidate/', views.CandidateProfileView.as_view(), name='candidate-profile'),
    path('profile/candidate/resume/', views.CandidateResumeView.as_view(), name='candidate-resume'),
    path('profile/candidate/saved-jobs/', views.CandidateSavedJobsView.as_view(), name='candidate-saved-jobs'),
    path('profile/candidate/saved-jobs/<int:vacancy_id>/', views.CandidateSavedJobDetailView.as_view(), name='candidate-saved-job-detail'),
    path('operations/candidates/<int:user_id>/resume/', views.CandidateResumeFileView.as_view(), name='candidate-resume-file'),
    path('operations/candidates/<int:user_id>/', views.OperationsCandidatesView.as_view(), name='operations-candidate-detail'),
    path('operations/candidates/', views.OperationsCandidatesView.as_view(), name='operations-candidates'),
]
