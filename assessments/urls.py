from django.urls import path

from . import views


app_name = "assessments"

urlpatterns = [
    path("", views.home, name="home"),
    path("interviews/new/", views.interview_start, name="interview_start"),
    path("manage/interviews/", views.interview_console, name="interview_console"),
    path(
        "manage/interviews/new/",
        views.interview_assignment_edit,
        name="interview_assignment_new",
    ),
    path(
        "manage/interviews/<int:assignment_id>/edit/",
        views.interview_assignment_edit,
        name="interview_assignment_edit",
    ),
    path(
        "manage/interviews/<int:assignment_id>/monitor/",
        views.interview_live_monitor,
        name="interview_live_monitor",
    ),
    path(
        "manage/interviews/<int:assignment_id>/monitor/data/",
        views.interview_live_monitor_data,
        name="interview_live_monitor_data",
    ),
    path(
        "manage/interviews/<int:assignment_id>/monitor/livekit-token/",
        views.interview_monitor_livekit_token,
        name="interview_monitor_livekit_token",
    ),
    path(
        "manage/interviews/<int:assignment_id>/delete/",
        views.interview_assignment_delete,
        name="interview_assignment_delete",
    ),
    path("manage/exams/new/", views.exam_assignment_edit, name="exam_assignment_new"),
    path(
        "manage/exams/<int:exam_id>/availability/",
        views.exam_assignment_edit,
        name="exam_assignment_edit",
    ),
    path(
        "manage/exams/<int:exam_id>/questions/",
        views.exam_questions_edit,
        name="exam_questions_edit",
    ),
    path(
        "manage/interviews/sessions/<int:session_id>/",
        views.interview_admin_review,
        name="interview_admin_review",
    ),
    path(
        "interviews/assignments/<int:assignment_id>/start/",
        views.assigned_interview_start,
        name="assigned_interview_start",
    ),
    path(
        "interviews/<int:session_id>/activity/",
        views.interview_session_activity,
        name="interview_session_activity",
    ),
    path(
        "interviews/<int:session_id>/livekit-token/",
        views.interview_session_livekit_token,
        name="interview_session_livekit_token",
    ),
    path(
        "exams/<uuid:scheduled_exam_id>/questions/<int:question_id>/start/",
        views.exam_ai_interview_start,
        name="exam_ai_interview_start",
    ),
    path("interviews/<int:session_id>/", views.interview_detail, name="interview_detail"),
    path("exams/<int:exam_id>/", views.exam_detail, name="exam_detail"),
    path("attempts/<int:attempt_id>/", views.exam_attempt, name="exam_attempt"),
]
