# student/urls.py
from django.urls import path
from student import views as student_views
from student import ai_assessment_views
from exam import views as exam_views

urlpatterns = [
    # Main pages
    path('', student_views.student_redirect_to_home, name='student_redirect'),
    path('home/', student_views.student_home_page, name='student_home_page'),
    path('dashboard/', student_views.student_dashboard, name='student_dashboard_page'),
    path('materials/', student_views.materials_page, name='student_materials_page'),
    path('exam/', student_views.exam_page, name='student_exam_page'),
    path('my-interviews/', student_views.student_interviews_page, name='student_interviews_page'),
    path('practice-test/', student_views.practice_test_page, name='student_practice_test_page'),
    path('ai-assessment/', ai_assessment_views.student_ai_assessment_page, name='student_ai_assessment_page'),
    path('ai-assessment/take/<uuid:session_id>/', ai_assessment_views.student_ai_test_session_page, name='student_ai_take_test_page'),
    path('ai-assessment/result/<uuid:session_id>/', ai_assessment_views.student_ai_result_page, name='student_ai_result_page'),
    path('api/ai-assessment/generate/', ai_assessment_views.student_ai_generate_test_api, name='student_ai_generate_test_api'),
    path('api/ai-assessment/submit/<uuid:session_id>/', ai_assessment_views.student_ai_submit_test_api, name='student_ai_submit_test_api'),
    path('api/ai-assessment/hint/<uuid:session_id>/<uuid:question_id>/', ai_assessment_views.student_ai_get_hint_api, name='student_ai_get_hint_api'),
    path('performance/', student_views.performance_page, name='student_performance_page'),
    path('resume/', student_views.resume_page, name='student_resume_page'),
    path('feedback/', student_views.feedback_page, name='student_feedback_page'),

    # Resume API
    path('upload_resume/', student_views.upload_resume, name='upload_resume'),
    path('save_resume_draft/', student_views.save_resume_draft, name='save_resume_draft'),
    path('generate_ats_resume/', student_views.generate_ats_resume, name='generate_ats_resume'),
    path('api/resumes/', student_views.get_uploaded_resumes, name='student_uploaded_resumes'),
    path('api/saved-resumes/', student_views.list_saved_resumes, name='list_saved_resumes'),
    path('resumes/<uuid:resume_id>/select/', student_views.select_saved_resume, name='select_saved_resume'),
    path('resumes/<uuid:resume_id>/delete/', student_views.delete_saved_resume, name='delete_saved_resume'),

    # Dashboard & performance APIs
   path('dashboard/data/', student_views.student_dashboard_data, name='dashboard_api'),

    path('api/performance/', exam_views.api_student_performance, name='student_get_performance'),


    path('feedback/give/', student_views.give_student_feedback, name='give_student_feedback'),

    path('redirect-after-login/', student_views.role_based_redirect, name='role_based_redirect'),

    path(
    "profile/",
    student_views.student_profile,
    name="student_profile_page"
),

path(
    "profile/edit/",
    student_views.edit_student_profile,
    name="student_profile_edit"
),
    
]
