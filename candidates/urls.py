"""Routes for candidate self-service and the operations candidate directory."""
from django.urls import path

from . import views

urlpatterns = [
    path('profile/candidate/', views.CandidateProfileView.as_view(), name='candidate-profile'),
    path('profile/candidate/resume/', views.CandidateResumeView.as_view(), name='candidate-resume'),
    path('operations/candidates/', views.OperationsCandidatesView.as_view(), name='operations-candidates'),
]
