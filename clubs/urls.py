from django.urls import path

from clubs import views

app_name = 'clubs'

urlpatterns = [
    path('', views.ClubListView.as_view(), name='club-list'),
    path('add/', views.ClubCreateView.as_view(), name='club-create'),
    path('<int:pk>/', views.ClubDetailView.as_view(), name='club-detail'),
    path('<int:pk>/edit/', views.ClubUpdateView.as_view(), name='club-update'),
    path('<int:pk>/delete/', views.ClubDeleteView.as_view(), name='club-delete'),
    path('<int:pk>/join/', views.ClubJoinView.as_view(), name='club-join'),
    path('<int:pk>/leave/', views.ClubLeaveView.as_view(), name='club-leave'),
    path('memberships/<int:pk>/approve/', views.MembershipApproveView.as_view(), name='membership-approve'),
    path('memberships/<int:pk>/remove/', views.MembershipRemoveView.as_view(), name='membership-remove'),
    path('<int:club_pk>/meetings/', views.MeetingListView.as_view(), name='meeting-list'),
    path('<int:club_pk>/meetings/add/', views.MeetingCreateView.as_view(), name='meeting-create'),
    path('meetings/<int:pk>/', views.MeetingDetailView.as_view(), name='meeting-detail'),
    path('meetings/<int:pk>/edit/', views.MeetingUpdateView.as_view(), name='meeting-update'),
    path('meetings/<int:pk>/delete/', views.MeetingDeleteView.as_view(), name='meeting-delete'),
    path('<int:club_pk>/polls/add/', views.PollCreateView.as_view(), name='poll-create'),
    path('polls/<int:pk>/', views.PollDetailView.as_view(), name='poll-detail'),
    path('polls/<int:pk>/vote/', views.PollVoteView.as_view(), name='poll-vote'),
    path('polls/<int:pk>/close/', views.PollCloseView.as_view(), name='poll-close'),
    path('polls/<int:pk>/delete/', views.PollDeleteView.as_view(), name='poll-delete'),
]
