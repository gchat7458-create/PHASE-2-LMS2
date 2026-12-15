from django.urls import path
from . import faculty_views

urlpatterns = [
    path('dashboard/', faculty_views.faculty_dashboard, name='faculty_dashboard'),
    path('attendance/', faculty_views.faculty_attendance, name='faculty_attendance'),
    path('attendance/submit/', faculty_views.faculty_attendance_submit, name='faculty_attendance_submit'),
    path('exam-monitor/', faculty_views.faculty_exam_monitor, name='faculty_exam_monitor'),
    path('exam-monitor/<uuid:schedule_id>/', faculty_views.faculty_exam_monitor_detail, name='faculty_exam_monitor_detail'),
    path('performance/', faculty_views.faculty_performance, name='faculty_performance'),
    path('practice-tests/', faculty_views.faculty_practice_tests, name='faculty_practice_tests'),
    path('materials/', faculty_views.faculty_materials, name='faculty_materials'),
]

