#admin_panel/views.py
import re
import json
from college.permissions import feature_required
from django.views.decorators.http import require_http_methods
from django.shortcuts import render,redirect
from django.urls import reverse
from django.contrib.auth.decorators import login_required, user_passes_test
from django.views.decorators.http import require_GET, require_POST
from django.db.models import F, Q
import csv
from django.forms.models import model_to_dict
from openpyxl import styles
from trainer.models import AttendanceRecord
from django.http import JsonResponse, HttpResponse, Http404
from django.core.exceptions import FieldDoesNotExist
from django.core.exceptions import FieldDoesNotExist
from django.utils.timezone import localtime
from datetime import datetime
import openpyxl
from openpyxl.utils import get_column_letter
from collections import defaultdict
from practicetest.models import PracticeTest, PracticeQuestion, PracticeResult, ScheduledPracticeTest
from exam.models import Exam, ExamQuestion, ExamResult, ScheduledExam
from pre_assessment.models import PreAssessmentExam
from assessments.models import InterviewAssignment
from college.permissions import get_user_college
from college.forms import CollegeForm
from college.models import College,Course,Section
from material.models import Domain,SubDomain,Module
from student.models import StudentProfile
from django.db.models import F
from django.views.decorators.http import require_http_methods
from django.core.paginator import Paginator
from django.db.models import Q
from django.db.models import Count
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.drawing.image import Image
from openpyxl.chart import BarChart, Reference, PieChart
from openpyxl.chart.label import DataLabelList
from io import BytesIO
from datetime import datetime
from django.http import HttpResponse
import json, csv
from trainer.models import TrainerProfile  # <-- missing import
from college.models import College
import csv
from django.http import JsonResponse, HttpResponse
from django.utils.timezone import localtime
from django.contrib.auth.decorators import login_required, user_passes_test
from django.utils.dateparse import parse_date
from django.forms.models import model_to_dict
from django.db.models import Avg, Count
from django.shortcuts import render, get_object_or_404
from django.forms.models import model_to_dict
from django.db import transaction, IntegrityError
from student.models import StudentProfile, StudentFeedback, SessionTrainerFeedback
from college.models import College, Course, Section
from admin_panel.models import SessionSchedule
from .models import SessionSchedule, ValidationError
from trainer.models import TrainerSessionReport
from trainer.models import TrainerProfile
from django.db.models import Prefetch
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.drawing.image import Image
from openpyxl.chart import BarChart, Reference, PieChart
from openpyxl.chart.label import DataLabelList
from io import BytesIO
from datetime import datetime
from django.contrib import messages
from .forms import (
    StudentRegistrationForm, BulkStudentUploadForm,
    TrainerRegistrationForm, TpoRegistrationForm, StudentEditForm
)

def _student_name(student):
    """Helper function to safely get student full name."""
    try:
        if hasattr(student.user, 'get_full_name'):
            name = student.user.get_full_name()
            if name and name.strip():
                return name
        first = getattr(student.user, 'first_name', '') or ''
        last = getattr(student.user, 'last_name', '') or ''
        name = f'{first} {last}'.strip()
        return name if name else getattr(student.user, 'username', '—')
    except Exception:
        return '—'


def _format_question_time_map(time_map):
    if not isinstance(time_map, dict) or not time_map:
        return "-"

    def _sort_key(item):
        key = str(item[0])
        return (0, int(key)) if key.isdigit() else (1, key)

    pairs = sorted(time_map.items(), key=_sort_key)
    return " | ".join([f"Q{k}: {v}s" for k, v in pairs])


def _submission_mode_for_exam(result):
    status_key = str(getattr(result, "submission_status", "") or "").lower()
    tab_limit = 3
    if result.scheduled_exam:
        tab_limit = int(getattr(result.scheduled_exam, "allowed_tab_switches", 3) or 3)
    tab_switch_count = getattr(result, "tab_switch_count", 0) or 0

    if tab_switch_count >= tab_limit or status_key == "accidental_submit":
        return "Auto Submitted"
    if status_key in {"submitted", "retaken"}:
        return "Self Submitted"
    if status_key == "retake_allowed":
        return "Retake Allowed"
    if status_key:
        return status_key.replace("_", " ").title()
    return "-"


def _topic_analysis_for_exam_result(result, question_meta):
    breakdown = getattr(result, "question_wise_breakdown", None)
    if not isinstance(breakdown, list) or not breakdown:
        return {"text": "-", "topics": []}

    by_topic = {}
    for item in breakdown:
        if not isinstance(item, dict):
            continue

        qid = str(item.get("question_id") or "")
        qmeta = question_meta.get(qid, {"topic": "General", "marks": 0.0})
        topic = (qmeta.get("topic") or "General").strip() or "General"

        if topic not in by_topic:
            by_topic[topic] = {
                "attempted": 0,
                "correct": 0,
                "marks_obtained": 0.0,
                "total_marks": 0.0,
                "total_questions": 0,
            }

        bucket = by_topic[topic]
        bucket["total_questions"] += 1
        bucket["total_marks"] += float(qmeta.get("marks") or 0)

        student_answer = item.get("student_answer")
        if student_answer not in (None, ""):
            bucket["attempted"] += 1
        if bool(item.get("correct")):
            bucket["correct"] += 1
        bucket["marks_obtained"] += float(item.get("marks_awarded") or 0)

    if not by_topic:
        return {"text": "-", "topics": []}

    def _pretty_num(value):
        try:
            num = float(value)
        except (TypeError, ValueError):
            return "0"
        if num.is_integer():
            return str(int(num))
        return f"{num:.2f}".rstrip("0").rstrip(".")

    chunks = []
    topics = []
    for topic in sorted(by_topic.keys()):
        d = by_topic[topic]
        unattempted = max(d["total_questions"] - d["attempted"], 0)
        marks_obtained = _pretty_num(d["marks_obtained"])
        total_marks = _pretty_num(d["total_marks"])
        topics.append(topic.title())
        chunks.append(
            f"{topic.title()} -> Attempted: {d['attempted']}, Unattempted: {unattempted}, Correct: {d['correct']}, Score: {marks_obtained}/{total_marks}"
        )
    return {"text": " ; ".join(chunks), "topics": topics}


def is_super_admin(user):
    return user.is_authenticated and user.role == 'admin'

def is_admin(user):
    return user.is_authenticated and user.role in ('admin', 'college_admin', 'faculty')


def _build_admin_dashboard_stats(request=None):
    today = datetime.today().date()
    from college.permissions import get_user_college
    user_col = get_user_college(request.user) if request and request.user.is_authenticated and request.user.role in ('college_admin', 'faculty') else None

    if user_col:
        students_count = StudentProfile.objects.filter(college=user_col).count()
        colleges_count = 1
        active_colleges_count = 1 if user_col.is_active else 0
        courses_count = Course.objects.filter(college_courses__college=user_col).count()
        sections_count = Section.objects.filter(studentprofile__college=user_col).distinct().count()
        trainers_count = TrainerProfile.objects.filter(Q(college=user_col) | Q(college__isnull=True)).count()
        exams_count = Exam.objects.filter(
            Q(created_by=request.user) |
            Q(created_by__college_admin_profile__college=user_col) |
            Q(created_by__faculty_profile__college=user_col) |
            Q(schedules__college=user_col)
        ).distinct().count()
        scheduled_exams_count = ScheduledExam.objects.filter(college=user_col).count()
        sessions_count = SessionSchedule.objects.filter(college=user_col).count()
        today_sessions_count = SessionSchedule.objects.filter(college=user_col, date=today).count()
        feedback_count = SessionTrainerFeedback.objects.filter(session__college=user_col).count()
        domains_count = Domain.objects.count()
        subdomains_count = SubDomain.objects.count()
    else:
        students_count = StudentProfile.objects.count()
        colleges_count = College.objects.count()
        active_colleges_count = College.objects.filter(is_active=True).count()
        courses_count = Course.objects.count()
        sections_count = Section.objects.count()
        trainers_count = TrainerProfile.objects.count()
        domains_count = Domain.objects.count()
        subdomains_count = SubDomain.objects.count()
        exams_count = Exam.objects.count()
        scheduled_exams_count = ScheduledExam.objects.count()
        sessions_count = SessionSchedule.objects.count()
        today_sessions_count = SessionSchedule.objects.filter(date=today).count()
        feedback_count = SessionTrainerFeedback.objects.count()

    return {
        "students": students_count,
        "colleges": colleges_count,
        "active_colleges": active_colleges_count,
        "courses": courses_count,
        "sections": sections_count,
        "trainers": trainers_count,
        "domains": domains_count,
        "subdomains": subdomains_count,
        "exams": exams_count,
        "scheduled_exams": scheduled_exams_count,
        "sessions": sessions_count,
        "today_sessions": today_sessions_count,
        "feedback_entries": feedback_count,
    }

@login_required
@user_passes_test(is_admin)
def admin_dashboard_page(request):
<<<<<<< HEAD
    from admin_panel.tracker_service import build_admin_tracker_data

    stats = _build_admin_dashboard_stats(request)
    tracker = build_admin_tracker_data(
        request.user,
        period=request.GET.get('period', 'month'),
        start_date=request.GET.get('start_date'),
        end_date=request.GET.get('end_date'),
        college_id=request.GET.get('college_id'),
    )
=======
    stats = _build_admin_dashboard_stats(request)
>>>>>>> origin/my-lms-contribution

    return render(request, 'admin_dashboard.html', {
        'stats': stats,
        'tracker': tracker,
    })


@login_required
@user_passes_test(is_admin)
@require_GET
def admin_dashboard_stats_api(request):
    return JsonResponse({
        "stats": _build_admin_dashboard_stats(request),
        "updated_at": datetime.now().strftime("%H:%M:%S"),
    })


@login_required
@user_passes_test(is_admin)
@require_GET
def admin_dashboard_tracker_api(request):
    from admin_panel.tracker_service import build_admin_tracker_data

    tracker = build_admin_tracker_data(
        request.user,
        period=request.GET.get('period', 'month'),
        start_date=request.GET.get('start_date'),
        end_date=request.GET.get('end_date'),
        college_id=request.GET.get('college_id'),
    )
    return JsonResponse({'status': 'success', 'tracker': tracker})


@login_required
@user_passes_test(is_admin)
@require_GET
def admin_dashboard_tracker_download(request):
    from admin_panel.tracker_service import build_admin_tracker_data, build_admin_tracker_workbook

    tracker = build_admin_tracker_data(
        request.user,
        period=request.GET.get('period', 'month'),
        start_date=request.GET.get('start_date'),
        end_date=request.GET.get('end_date'),
        college_id=request.GET.get('college_id'),
    )
    xlsx_bytes = build_admin_tracker_workbook(tracker)
    filename = f"LMS_Complete_Tracker_{tracker['period']}_{tracker['start_date']}_to_{tracker['end_date']}.xlsx"
    resp = HttpResponse(
        xlsx_bytes,
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )
    resp['Content-Disposition'] = f'attachment; filename="{filename}"'
    return resp


@login_required
@user_passes_test(is_admin)
@require_POST
def admin_dashboard_tracker_resend_verification(request):
    """Allow admins to resend verification email to a pending student directly from the tracker."""
    import json
    from django.contrib.auth import get_user_model
    from college.permissions import get_user_college
    from users.utils import send_verification_email

    try:
        payload = json.loads(request.body or "{}")
    except json.JSONDecodeError:
        return JsonResponse({'status': 'error', 'message': 'Invalid request payload'}, status=400)

    user_id = str(payload.get('user_id') or '').strip()
    if not user_id:
        return JsonResponse({'status': 'error', 'message': 'User ID is required'}, status=400)

    target_user = get_user_model().objects.filter(id=user_id, role='student').first()
    if not target_user:
        return JsonResponse({'status': 'error', 'message': 'Student account not found'}, status=404)

    if request.user.role in ('college_admin', 'faculty'):
        user_col = get_user_college(request.user)
        in_college = bool(
            user_col and StudentProfile.objects.filter(user=target_user, college=user_col).exists()
        )
        if not in_college:
            return JsonResponse({'status': 'error', 'message': 'Permission denied for this college'}, status=403)

    if target_user.is_verified or target_user.is_active:
        return JsonResponse(
            {'status': 'error', 'message': 'This student account is already verified and active.'},
            status=400,
        )

    sent = send_verification_email(request, target_user)
    if sent:
        return JsonResponse({
            'status': 'success',
            'message': f'Verification email re-sent to {target_user.email}.',
        })
    return JsonResponse({
        'status': 'error',
        'message': f'Failed to send verification email to {target_user.email}. Check SMTP settings.',
    }, status=502)

@login_required
@user_passes_test(is_admin)
def registration_page(request):
    return render(request, 'admin_registration.html')

@login_required
@user_passes_test(is_admin)
def admin_trainer_view_page(request):
    return render(request, 'admin_trainer.html')

@login_required
@user_passes_test(is_admin)
@feature_required('enable_exams', 'Online Exams & Assessments')
def admin_assessment_page(request):
    return render(request, 'admin_assessment.html')


def _admin_assessment_college(request):
    if request.user.role in ('college_admin', 'faculty'):
        return get_user_college(request.user)
    college_id = request.GET.get('college') or request.POST.get('college')
    if college_id:
        return College.objects.filter(pk=college_id, is_active=True).first()
    return None


def _admin_assessment_assignment_queryset(request):
    college = _admin_assessment_college(request)
    if college:
        return InterviewAssignment.objects.filter(college=college)
    if request.user.role == 'admin':
        return InterviewAssignment.objects.all()
    return InterviewAssignment.objects.none()


def _admin_assessment_students(college):
    if not college:
        return []
    from django.contrib.auth import get_user_model
    users = get_user_model().objects.filter(
        role='student',
        is_active=True,
        studentprofile__college=college,
        studentprofile__is_current=True,
    ).distinct().order_by('first_name', 'last_name', 'email')
    return [
        {
            'id': str(user.pk),
            'name': user.get_full_name() or user.email,
            'email': user.email,
        }
        for user in users
    ]


@login_required
@user_passes_test(is_admin)
<<<<<<< HEAD
=======
@require_http_methods(["GET", "POST"])
def admin_ai_interviews_api(request):
    if request.method == 'GET':
        college = _admin_assessment_college(request)
        qs = _admin_assessment_assignment_queryset(request).select_related(
            'college'
        ).prefetch_related('students').order_by('-created_at')
        assignments = []
        for assignment in qs:
            assignments.append({
                'id': assignment.pk,
                'title': assignment.title,
                'role': assignment.role,
                'job_description': assignment.job_description,
                'question_limit': assignment.question_limit,
                'is_active': assignment.is_active,
                'college_id': str(assignment.college_id) if assignment.college_id else '',
                'college_name': assignment.college.name if assignment.college else '',
                'student_ids': [str(user.pk) for user in assignment.students.all()],
                'student_count': assignment.students.count(),
                'session_count': assignment.sessions.count(),
                'monitor_url': f"/prepwise/manage/interviews/{assignment.pk}/monitor/",
                'edit_url': f"/prepwise/manage/interviews/{assignment.pk}/edit/",
                'delete_url': f"/prepwise/manage/interviews/{assignment.pk}/delete/",
            })
        colleges = College.objects.filter(is_active=True).order_by('name')
        if request.user.role in ('college_admin', 'faculty'):
            user_college = get_user_college(request.user)
            colleges = College.objects.filter(pk=user_college.pk) if user_college else College.objects.none()
        return JsonResponse({
            'assignments': assignments,
            'colleges': [{'id': str(item.pk), 'name': item.name} for item in colleges],
            'students': _admin_assessment_students(college or (colleges.first() if request.user.role == 'admin' else None)),
        })

    data = request.POST
    if request.content_type and 'application/json' in request.content_type:
        data = json.loads(request.body or '{}')
    title = str(data.get('title', '')).strip()
    role_name = str(data.get('role', '')).strip()
    job_description = str(data.get('job_description', '')).strip()
    college_id = str(data.get('college_id', '')).strip()
    try:
        question_limit = int(data.get('question_limit', 6))
    except (TypeError, ValueError):
        question_limit = 0
    if not title or len(title) > 160:
        return JsonResponse({'status': 'error', 'message': 'Enter an interview title.'}, status=400)
    if not role_name or len(role_name) > 160:
        return JsonResponse({'status': 'error', 'message': 'Enter a role title.'}, status=400)
    if not job_description or len(job_description) > 12000:
        return JsonResponse({'status': 'error', 'message': 'Enter a job description of 1–12,000 characters.'}, status=400)
    if not 1 <= question_limit <= 20:
        return JsonResponse({'status': 'error', 'message': 'Choose between 1 and 20 questions.'}, status=400)

    college = None
    if request.user.role in ('college_admin', 'faculty'):
        college = get_user_college(request.user)
    elif college_id:
        college = College.objects.filter(pk=college_id, is_active=True).first()
    if not college:
        return JsonResponse({'status': 'error', 'message': 'Select a college.'}, status=400)

    assignment = InterviewAssignment.objects.create(
        college=college,
        title=title,
        role=role_name,
        job_description=job_description,
        question_limit=question_limit,
        is_active=True,
    )
    raw_student_ids = data.get('student_ids', [])
    if isinstance(raw_student_ids, str):
        raw_student_ids = [item.strip() for item in raw_student_ids.split(',') if item.strip()]
    from django.contrib.auth import get_user_model
    students = get_user_model().objects.filter(
        pk__in=raw_student_ids,
        role='student',
        is_active=True,
        studentprofile__college=college,
        studentprofile__is_current=True,
    ).distinct()
    assignment.students.set(students)
    return JsonResponse({
        'status': 'success',
        'message': f'"{assignment.title}" was created with {students.count()} student(s).',
        'assignment': {
            'id': assignment.pk,
            'title': assignment.title,
            'monitor_url': f"/prepwise/manage/interviews/{assignment.pk}/monitor/",
        },
    })


@login_required
@user_passes_test(is_admin)
@require_http_methods(["GET", "POST", "DELETE"])
def admin_ai_interview_detail_api(request, assignment_id):
    college = _admin_assessment_college(request)
    qs = _admin_assessment_assignment_queryset(request)
    assignment = qs.filter(pk=assignment_id).first()
    if not assignment:
        return JsonResponse({'status': 'error', 'message': 'Interview assignment not found.'}, status=404)

    if request.method == 'DELETE':
        title = assignment.title
        session_count = assignment.sessions.count()
        assignment.sessions.update(assignment_title_snapshot=title)
        assignment.delete()
        return JsonResponse({
            'status': 'success',
            'message': f'"{title}" was deleted. {session_count} interview session(s) were kept.',
        })

    data = request.POST
    if request.content_type and 'application/json' in request.content_type:
        data = json.loads(request.body or '{}')
    title = str(data.get('title', assignment.title)).strip()
    role_name = str(data.get('role', assignment.role)).strip()
    job_description = str(data.get('job_description', assignment.job_description)).strip()
    try:
        question_limit = int(data.get('question_limit', assignment.question_limit))
    except (TypeError, ValueError):
        question_limit = 0
    if not title or len(title) > 160:
        return JsonResponse({'status': 'error', 'message': 'Enter an interview title.'}, status=400)
    if not role_name or len(role_name) > 160:
        return JsonResponse({'status': 'error', 'message': 'Enter a role title.'}, status=400)
    if not job_description or len(job_description) > 12000:
        return JsonResponse({'status': 'error', 'message': 'Enter a job description of 1–12,000 characters.'}, status=400)
    if not 1 <= question_limit <= 20:
        return JsonResponse({'status': 'error', 'message': 'Choose between 1 and 20 questions.'}, status=400)

    assignment.title = title
    assignment.role = role_name
    assignment.job_description = job_description
    assignment.question_limit = question_limit
    if 'is_active' in data:
        assignment.is_active = data.get('is_active') in (True, 'true', 'True', 1, '1')
    assignment.save(update_fields=['title', 'role', 'job_description', 'question_limit', 'is_active'])
    if 'student_ids' in data:
        raw_student_ids = data.get('student_ids') or []
        if isinstance(raw_student_ids, str):
            raw_student_ids = [item.strip() for item in raw_student_ids.split(',') if item.strip()]
        from django.contrib.auth import get_user_model
        students = get_user_model().objects.filter(
            pk__in=raw_student_ids,
            role='student',
            is_active=True,
            studentprofile__college=assignment.college,
            studentprofile__is_current=True,
        ).distinct()
        assignment.students.set(students)
    return JsonResponse({'status': 'success', 'message': f'"{assignment.title}" was updated.'})

@login_required
@user_passes_test(is_admin)
>>>>>>> origin/my-lms-contribution
@feature_required('enable_practice_tests', 'Practice Tests')
def admin_question_bank_page(request):
    return render(request, 'admin_practice_test.html')

@login_required
@user_passes_test(is_admin)
@feature_required('enable_materials', 'Course Materials & Modules')
def admin_material_page(request):
    return render(request,'admin_material.html')

@login_required
@user_passes_test(is_admin)
@feature_required('enable_trainer_sessions', 'Trainer Scheduling & Reports')
def admin_trainer_page(request):
    return render(request, "admin_trainer.html")

@login_required
@user_passes_test(is_admin)
def admin_student_performance_page(request):
    return render(request, "admin_student_performance.html")

@login_required
@user_passes_test(is_admin)
@feature_required('enable_resumes', 'Resume Builder & Analyzer')
def admin_student_resume_page(request):
    return render(request, 'admin_student_resume.html')

@login_required
@user_passes_test(is_admin)
def admin_schedule_page(request):
    return render(request, 'admin_schedule.html')

@login_required
@user_passes_test(is_admin)
@feature_required('enable_attendance', 'Attendance Tracking')
def admin_attendance_page(request):
    return render(request, 'admin_attendance.html')

@login_required
@user_passes_test(is_admin)
def admin_feedback_page(request):
    return render(request, "admin_feedback.html")

@login_required
@user_passes_test(is_admin)
@feature_required('enable_trainer_sessions', 'Trainer Scheduling & Reports')
def admin_trainer_reports_page(request):
    return render(request, "admin_trainer_reports.html")


@login_required
def college_html_page(request):
    if request.user.role != 'admin':
        messages.warning(request, "Managing multiple institutions is restricted to platform administrators.")
        return redirect('college_admin_dashboard')
    colleges = College.objects.order_by('name')
    courses = Course.objects.order_by('name')
    sections = Section.objects.order_by('name')
    return render(request, 'admin_college.html', {
        'colleges': colleges,
        'courses': courses,
        'sections': sections,
    })

@login_required
@user_passes_test(is_admin)
def domain_module_page(request):
    from college.permissions import get_user_college, get_user_feature_access
    user_college = None
    if request.user.role in ('college_admin', 'faculty'):
        user_college = get_user_college(request.user)
        feature_access = get_user_feature_access(request.user)
        if not feature_access or not getattr(feature_access, 'enable_materials', True) or not getattr(feature_access, 'is_active', True) or getattr(feature_access, 'is_expired', False):
            messages.error(request, "Domain & Module management access has not been granted to your institution.")
            return redirect('college_admin_dashboard' if request.user.role == 'college_admin' else 'faculty_dashboard')

    all_colleges = None
    if request.user.role == 'admin':
        all_colleges = College.objects.filter(is_active=True).order_by('name')

    if user_college:
        domains_qs = Domain.objects.filter(Q(college=user_college) | Q(college__isnull=True)).order_by('domain_name')
        subdomains_qs = SubDomain.objects.filter(Q(college=user_college) | Q(college__isnull=True)).select_related('domain').order_by('subdomain_name')
        modules_qs = Module.objects.filter(Q(college=user_college) | Q(college__isnull=True)).select_related('domain', 'subdomain').order_by('module_name')
    else:
        domains_qs = Domain.objects.all().order_by('domain_name')
        subdomains_qs = SubDomain.objects.select_related('domain').order_by('subdomain_name')
        modules_qs = Module.objects.select_related('domain', 'subdomain').order_by('module_name')

    return render(request, 'domain_module.html', {
        'domains': domains_qs,
        'subdomains': subdomains_qs,
        'modules': modules_qs,
        'user_college': user_college,
        'all_colleges': all_colleges,
    })

@login_required
@user_passes_test(is_admin)
def admin_registration(request):
    if request.user.role == 'college_admin':
        return redirect('college_admin_dashboard')
    student_form = StudentRegistrationForm()
    bulk_form    = BulkStudentUploadForm()
    trainer_form = TrainerRegistrationForm()
    tpo_form     = TpoRegistrationForm()

    if request.method == 'POST':
        if 'student_single' in request.POST:
            student_form = StudentRegistrationForm(request.POST)
            if student_form.is_valid():
                _, email_sent = student_form.save(request)
                if email_sent is True:
                    messages.success(request, "Student created; verification email sent.")
                elif email_sent is False:
                    messages.warning(request, "Student created, but the verification email could not be sent. Check the SMTP configuration and server logs.")
                else:
                    messages.success(request, "Student created; verification email queued for delivery.")
                return redirect('admin_registration')

        elif 'student_bulk' in request.POST:
            bulk_form = BulkStudentUploadForm(request.POST, request.FILES)
            if bulk_form.is_valid():
                created, failed, email_queued, email_failed = bulk_form.process(request)

                if created:
                    messages.success(
                        request,
                        f"Student accounts/profiles created for {len(created)} rows."
                    )

                for err in failed[:10]:
                    messages.error(
                        request,
                        f"Row {err['row']} ({err['email']}): {err['error']}"
                    )

                if len(failed) > 10:
                    messages.error(
                        request,
                        f"{len(failed) - 10} additional rows failed. Review the upload and logs for details."
                    )

                if email_queued:
                    messages.info(
                        request,
                        f"Queued verification emails for {email_queued} new students. Delivery will continue in the background."
                    )

                if email_failed:
                    messages.warning(
                        request,
                        f"Could not queue verification emails for {len(email_failed)} students. First affected addresses: {', '.join(email_failed[:10])}. Check the email worker and broker logs."
                    )

                return redirect('admin_registration')

        elif 'trainer' in request.POST:
            trainer_form = TrainerRegistrationForm(request.POST, request.FILES)
            if trainer_form.is_valid():
                _, email_sent = trainer_form.save(request)
                if email_sent is True:
                    messages.success(request, "Trainer created; verification email sent.")
                elif email_sent is False:
                    messages.warning(request, "Trainer created, but the verification email could not be sent. Check the SMTP configuration and server logs.")
                else:
                    messages.success(request, "Trainer created; verification email queued for delivery.")
                return redirect('admin_registration')

        elif 'tpo' in request.POST:
            tpo_form = TpoRegistrationForm(request.POST)
            if tpo_form.is_valid():
                _, email_sent = tpo_form.save(request)
                if email_sent is True:
                    messages.success(request, "TPO created; verification email sent.")
                elif email_sent is False:
                    messages.warning(request, "TPO created, but the verification email could not be sent. Check the SMTP configuration and server logs.")
                else:
                    messages.success(request, "TPO created; verification email queued for delivery.")
                return redirect('admin_registration')

    return render(request, 'admin_registration.html', {
        'student_form': student_form,
        'bulk_form':    bulk_form,
        'trainer_form': trainer_form,
        'tpo_form':     tpo_form,
    })


@login_required
@user_passes_test(is_admin)
def admin_download_student_template(request):
    """Download a formatted .xlsx template matching BulkStudentUploadForm columns."""
    from admin_panel.tracker_service import _auto_fit_columns

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Student Upload Template"

    headers = [
        "first_name",
        "email",
        "usn",
        "college",
        "course",
        "section",
        "semester",
        "year",
        "year_of_passing",
        "gender",
        "mobile_number",
    ]
    ws.append(headers)
    table_header_row = ws.max_row

    header_fill = PatternFill(start_color="008037", end_color="008037", fill_type="solid")
    header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[1].height = 24
    ws.freeze_panes = "A2"

    sample_college = College.objects.order_by("name").values_list("name", flat=True).first() or "Atom College"
    sample_course = Course.objects.order_by("name").values_list("name", flat=True).first() or "B.TECH CSE"
    sample_section = Section.objects.order_by("name").values_list("name", flat=True).first() or "A"

    ws.append([
        "John Doe",
        "john.doe@example.com",
        "1RV21CS001",
        sample_college,
        sample_course,
        sample_section,
        1,
        1,
        datetime.now().year,
        "Male",
        "9876543210",
    ])
    _auto_fit_columns(ws)

    # Helpful reference sheet with valid Colleges, Courses, and Sections in the database
    ref_ws = wb.create_sheet(title="Reference Values")
    ref_headers = ["Colleges", "Courses", "Sections", "Gender Options"]
    ref_ws.append(ref_headers)
    for col_idx in range(1, len(ref_headers) + 1):
        c = ref_ws.cell(row=1, column=col_idx)
        c.fill = header_fill
        c.font = header_font
        c.alignment = Alignment(horizontal="center", vertical="center")
    ref_ws.row_dimensions[1].height = 24

    colleges_list = list(College.objects.order_by("name").values_list("name", flat=True))
    courses_list = list(Course.objects.order_by("name").values_list("name", flat=True))
    sections_list = list(Section.objects.order_by("name").values_list("name", flat=True))
    genders_list = ["Male", "Female", "Other", "NA"]
    max_len = max(len(colleges_list), len(courses_list), len(sections_list), len(genders_list), 1)
    for idx in range(max_len):
        ref_ws.append([
            colleges_list[idx] if idx < len(colleges_list) else "",
            courses_list[idx] if idx < len(courses_list) else "",
            sections_list[idx] if idx < len(sections_list) else "",
            genders_list[idx] if idx < len(genders_list) else "",
        ])
    _auto_fit_columns(ref_ws)

    output = BytesIO()
    wb.save(output)
    output.seek(0)

    response = HttpResponse(
        output.getvalue(),
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    response["Content-Disposition"] = 'attachment; filename="admin_student_registration_template.xlsx"'
    return response


#---------- STUDENT_PERFORMANCE---------------#


@login_required
@user_passes_test(is_admin)
def admin_perf_dropdowns(request):
    """
    Returns colleges, courses, and year options.
    Optionally filter courses by ?college=<uuid> if the Course model supports it.
    """
    from college.permissions import get_user_college
    user_col = get_user_college(request.user) if request.user.role in ('college_admin', 'faculty') else None
    if user_col:
        college_qs = College.objects.filter(pk=user_col.pk)
    else:
        college_qs = College.objects.all().order_by("name")

    colleges = [{"id": str(c.id), "name": c.name} for c in college_qs]

    course_qs = Course.objects.all().order_by("name")
    college_id = request.GET.get("college")
    if not college_id and user_col and colleges:
        college_id = colleges[0]['id']

    if college_id:
        course_qs = course_qs.filter(college_courses__college_id=college_id)

    # id + name are enough for the dropdown; don't reference non-existent fields
    courses = [{"id": str(c.id), "name": c.name} for c in course_qs]

    years = [{"value": i, "label": str(i)} for i in range(1, 6)]
    return JsonResponse({"colleges": colleges, "courses": courses, "years": years})

@login_required
@user_passes_test(is_admin)
def admin_perf_tests(request):
    """
    Return tests (PracticeTest/Exam) scheduled for the given filters:
    ?type=practice|exam&college=<id>&course=<id>&year=<int|list>&semester=<int|list>
    Shows only the exams/tests scheduled for that cohort.
    """
    ttype = request.GET.get("type")
    college_id = request.GET.get("college")
    if request.user.role in ('college_admin', 'faculty'):
        from college.permissions import get_user_college
        user_col = get_user_college(request.user)
        if user_col:
            college_id = str(user_col.id)
    course_raw = request.GET.get("course")
    year_raw = request.GET.get("year", "")
    semester_raw = request.GET.get("semester", "")

    # Validate required filters (Pre-assessment is open-guest and not scheduled to strict student cohorts)
    if ttype != "pre_assessment":
        if not (ttype and college_id and course_raw and year_raw and semester_raw):
            return JsonResponse({"tests": []})

        course_ids = [c.strip() for c in course_raw.split(",") if c.strip()]
        year_ids = [int(y.strip()) for y in year_raw.split(",") if y.strip().isdigit()]
        semester_ids = [int(s.strip()) for s in semester_raw.split(",") if s.strip().isdigit()]

        if not (course_ids and year_ids and semester_ids):
            return JsonResponse({"tests": []})

    tests = []

    # ---------------- PRACTICE TESTS ---------------- #
    if ttype == "practice":
        sched = (
            ScheduledPracticeTest.objects.filter(
                college_id=college_id,
                course_id__in=course_ids,
                year__in=year_ids,
                semester__in=semester_ids,
            )
            .select_related("practice_test")
            .order_by("practice_test__title")
        )

        seen = set()
        for s in sched:
            if s.practice_test_id not in seen:
                seen.add(s.practice_test_id)
                tests.append({
                    "id": str(s.practice_test_id),
                    "title": s.practice_test.title
                })

    # ---------------- EXAMS ---------------- #
    elif ttype == "exam":
        sched = (
            ScheduledExam.objects.filter(
                college_id=college_id,
                course_id__in=course_ids,
                year__in=year_ids,
                semester__in=semester_ids,
            )
            .select_related("exam")
            .order_by("exam__title")
        )

        seen = set()
        for s in sched:
            if s.exam_id not in seen:
                seen.add(s.exam_id)
                tests.append({
                    "id": str(s.exam_id),
                    "title": s.exam.title
                })

    # ---------------- ONE TIME ASSESSMENT / PRE-ASSESSMENT ---------------- #
    elif ttype == "pre_assessment":
        pre_exams = PreAssessmentExam.objects.all().select_related("exam").order_by("exam__title")
        for pe in pre_exams:
            tests.append({
                "id": str(pe.id),
                "title": f"{pe.exam.title} ({pe.code})"
            })

    return JsonResponse({"tests": tests})



@login_required
@user_passes_test(is_admin)
def admin_perf_results(request):
    """
    Return per-student results for Practice or Exam.
    Params:
      ?type=practice|exam&college=<id>&course=<id>&year=<int|list>&semester=<int|list>&test=<uuid|optional>
    """
    ttype = request.GET.get("type")
    college_id = request.GET.get("college")
    if request.user.role in ('college_admin', 'faculty'):
        from college.permissions import get_user_college
        user_col = get_user_college(request.user)
        if user_col:
            college_id = str(user_col.id)
    course_raw = request.GET.get("course", "")
    year_raw = request.GET.get("year", "")
    semester_raw = request.GET.get("semester", "")
    test_id = request.GET.get("test")  # optional

    if not (ttype and college_id and course_raw and year_raw):
        return JsonResponse({"results": [], "summary": {}, "chart": {} })

    course_ids = [c.strip() for c in course_raw.split(",") if c.strip()]
    year_ids = [int(y.strip()) for y in year_raw.split(",") if y.strip().isdigit()]
    semester_ids = [int(s.strip()) for s in semester_raw.split(",") if s.strip().isdigit()]

    if not (course_ids and year_ids):
        return JsonResponse({"results": [], "summary": {}, "chart": {} })

    section_raw = request.GET.get("section", "")
    section_names = [s.strip() for s in section_raw.split(",") if s.strip()]

    from admin_panel.performance_compare import (
        get_scheduled_unattempted_students,
        unattempted_status_for_student,
    )

    results_payload = []
    pass_count = 0
    fail_count = 0
    not_taken_count = 0
    not_registered_count = 0
    marks_list = []
    domain_scores = defaultdict(list)

    if ttype == "practice":
        # Limit to tests scheduled for that cohort
        sched = ScheduledPracticeTest.objects.filter(
            college_id=college_id, course_id__in=course_ids, year__in=year_ids
        )
        if semester_ids:
            sched = sched.filter(semester__in=semester_ids)
        sched = sched.values_list("practice_test_id", flat=True)

        if test_id and test_id.strip() and test_id.strip() not in ("all", "undefined", "null"):
<<<<<<< HEAD
            sched = [t.strip() for t in test_id.split(",") if t.strip()]
=======
            sched = [test_id.strip()]
>>>>>>> origin/my-lms-contribution

        test_ids = list(set(sched))
        if not test_ids:
            return JsonResponse({"results": [], "summary": {}, "chart": {} })

        # Fetch practice results
        qs = (
            PracticeResult.objects
            .filter(
                practice_test_id__in=test_ids,
                student__college_id=college_id,
                student__course_id__in=course_ids,
                student__year__in=year_ids,
            )
        )
        if semester_ids:
            qs = qs.filter(student__semester__in=semester_ids)
        if section_names:
            include_none = any(s.lower() in ("none", "n/a", "null", "unassigned", "no section") for s in section_names)
            named_sections = [s for s in section_names if s.lower() not in ("none", "n/a", "null", "unassigned", "no section")]
            from college.models import Section
            all_college_sections = set(Section.objects.filter(
                college_course_sections__college_course__college_id=college_id,
                college_course_sections__college_course__course_id__in=course_ids
            ).values_list("name", flat=True))
            is_all_sections = all_college_sections and set(named_sections).issuperset(all_college_sections)
            if is_all_sections or include_none:
                qs = qs.filter(Q(student__section__name__in=named_sections) | Q(student__section__isnull=True))
            elif named_sections:
                courses_without_sections = Course.objects.filter(
                    id__in=course_ids
                ).exclude(
                    college_courses__college_course_sections__isnull=False,
                    college_courses__college_id=college_id
                ).values_list("id", flat=True)
                qs = qs.filter(
                    Q(student__section__name__in=named_sections) | 
                    Q(student__course_id__in=courses_without_sections, student__section__isnull=True)
                )
            
        qs = (
            qs
            .select_related("student", "practice_test")
            .order_by("-submitted_at")
        )

        # Deduplicate to keep only the most recent attempt per student for this practice test
        grouped = defaultdict(list)
        for r in qs:
            grouped[(r.student_id, r.practice_test_id)].append(r)
        deduped = []
        for key, attempts in grouped.items():
            deduped.append(attempts[0])
        qs = deduped


        # Prepare map for passing marks + total per test
        tmap = {t.id: t for t in PracticeTest.objects.filter(id__in=test_ids)}
        practice_question_count = {
            q["practice_test_id"]: q["cnt"]
            for q in (
                PracticeQuestion.objects
                .filter(practice_test_id__in=test_ids)
                .values("practice_test_id")
                .annotate(cnt=Count("id"))
            )
        }

        for r in qs:
            test = tmap.get(r.practice_test_id)
            if not test:
                continue
            percentage = (r.marks_obtained / r.total_marks * 100.0) if r.total_marks else 0.0
            status = "Pass" if r.marks_obtained >= float(test.passing_marks) else "Fail"
            if status == "Pass":
                pass_count += 1
            else:
                fail_count += 1
            marks_list.append(percentage)
            if test and test.domain:
                dname = getattr(test.domain, "domain_name", "") or "General"
                domain_scores[dname].append(percentage)

            total_questions = int(practice_question_count.get(r.practice_test_id, 0) or 0)
            attempted = int(r.attempted_questions or 0)
            unattempted = max(total_questions - attempted, 0)

            results_payload.append({
                "result_id": r.id,
                "taken": True,
                "student_id": r.student_id,
                "usn": getattr(r.student, "usn", "") or "N/A",
                "student_name": _student_name(r.student),
                "college": getattr(getattr(r.student, "college", None), "name", ""),
                "course": getattr(getattr(r.student, "course", None), "name", ""),
                "title": test.title,
                "marks_obtained": r.marks_obtained,
                "total_marks": r.total_marks,
                "percentage": round(percentage, 2),
                "status": status,
                "attempted": attempted,
                "correct": r.correct_answers,
                "wrong": r.wrong_answers,
                "unattempted": unattempted,
                "tab_switch_count": "-",
                "time_spent_each_question": "-",
                "submission_mode": "Self Submitted",
                "topic_analysis": "-",
                "topic_list": ["General"],
                "time_taken": str(r.time_taken) if r.time_taken else "",
                "submitted_at": localtime(r.submitted_at).strftime("%Y-%m-%d %H:%M"),
            })

        attempted_prac_by_tid = defaultdict(set)
        for r in qs:
            if r.student_id:
                attempted_prac_by_tid[r.practice_test_id].add(r.student_id)
        for tid in test_ids:
            test = tmap.get(tid) or PracticeTest.objects.filter(id=tid).first()
            if not test:
                continue
            q_cnt = int(practice_question_count.get(test.id, 0) or 0)
            unattempted_stus = get_scheduled_unattempted_students(
                "practice",
                test.id,
                attempted_prac_by_tid.get(test.id, set()),
                college_id=college_id,
                course_ids=course_ids,
                year_ids=year_ids,
                semester_ids=semester_ids,
                section_names=section_names,
            )
            for st in unattempted_stus:
                unatt_status = unattempted_status_for_student(st)
                if unatt_status == "Not Registered":
                    not_registered_count += 1
                else:
                    not_taken_count += 1
                results_payload.append({
                    "result_id": None,
                    "taken": False,
                    "registered": unatt_status == "Not Taken",
                    "student_id": str(st.id),
                    "usn": st.usn or "N/A",
                    "student_name": _student_name(st),
                    "college": st.college.name if st.college else "",
                    "course": st.course.name if st.course else "",
                    "title": test.title,
                    "marks_obtained": "-",
                    "total_marks": test.max_marks,
                    "percentage": None,
                    "status": unatt_status,
                    "attempted": "-",
                    "correct": "-",
                    "wrong": "-",
                    "unattempted": q_cnt,
                    "tab_switch_count": "-",
                    "time_spent_each_question": "-",
                    "submission_mode": unatt_status,
                    "topic_analysis": "-",
                    "topic_list": [],
                    "time_taken": "-",
                    "submitted_at": "-",
                })

    elif ttype == "exam":
        sched = ScheduledExam.objects.filter(
            college_id=college_id, course_id__in=course_ids, year__in=year_ids
        )
        if semester_ids:
            sched = sched.filter(semester__in=semester_ids)
        sched = sched.values_list("exam_id", flat=True)

        if test_id and test_id.strip() and test_id.strip() not in ("all", "undefined", "null"):
<<<<<<< HEAD
            sched = [t.strip() for t in test_id.split(",") if t.strip()]
=======
            sched = [test_id.strip()]
>>>>>>> origin/my-lms-contribution

        test_ids = list(set(sched))
        if not test_ids:
            return JsonResponse({"results": [], "summary": {}, "chart": {} })

        qs = (
            ExamResult.objects
            .filter(
                exam_id__in=test_ids,
                student__college_id=college_id,
                student__course_id__in=course_ids,
                student__year__in=year_ids,
            )
        )
        if semester_ids:
            qs = qs.filter(student__semester__in=semester_ids)
        if section_names:
            include_none = any(s.lower() in ("none", "n/a", "null", "unassigned", "no section") for s in section_names)
            named_sections = [s for s in section_names if s.lower() not in ("none", "n/a", "null", "unassigned", "no section")]
            from college.models import Section
            all_college_sections = set(Section.objects.filter(
                college_course_sections__college_course__college_id=college_id,
                college_course_sections__college_course__course_id__in=course_ids
            ).values_list("name", flat=True))
            is_all_sections = all_college_sections and set(named_sections).issuperset(all_college_sections)
            if is_all_sections or include_none:
                qs = qs.filter(Q(student__section__name__in=named_sections) | Q(student__section__isnull=True))
            elif named_sections:
                courses_without_sections = Course.objects.filter(
                    id__in=course_ids
                ).exclude(
                    college_courses__college_course_sections__isnull=False,
                    college_courses__college_id=college_id
                ).values_list("id", flat=True)
                qs = qs.filter(
                    Q(student__section__name__in=named_sections) | 
                    Q(student__course_id__in=courses_without_sections, student__section__isnull=True)
                )
            
        qs = (
            qs
            .select_related("student", "exam")
            .order_by("-submitted_at")
        )

        # Deduplicate: prefer final/submitted attempts over active/in-progress, and keep only one per student/exam
        grouped = defaultdict(list)
        for r in qs:
            grouped[(r.student_id, r.exam_id)].append(r)
        deduped = []
        for key, attempts in grouped.items():
            final_attempts = [a for a in attempts if a.submission_status in ['submitted', 'accidental_submit', 'suspicious', 'retaken', 'retake_allowed']]
            if final_attempts:
                deduped.append(final_attempts[0])
            else:
                deduped.append(attempts[0])
        qs = deduped


        tmap = {t.id: t for t in Exam.objects.filter(id__in=test_ids)}
        question_meta_by_exam = defaultdict(dict)
        for q in ExamQuestion.objects.filter(exam_id__in=test_ids).values("id", "exam_id", "section_tag", "marks"):
            question_meta_by_exam[q["exam_id"]][str(q["id"])] = {
                "topic": (q.get("section_tag") or "General").strip() or "General",
                "marks": float(q.get("marks") or 0),
            }

        for r in qs:
            test = tmap.get(r.exam_id)
            if not test:
                continue
            percentage = (r.marks_obtained / r.total_marks * 100.0) if r.total_marks else 0.0
            status = "Pass" if r.marks_obtained >= float(test.passing_marks) else "Fail"
            if status == "Pass":
                pass_count += 1
            else:
                fail_count += 1
            marks_list.append(percentage)
            if test and test.domain:
                dname = getattr(test.domain, "domain_name", "") or "General"
                domain_scores[dname].append(percentage)

            attempted = int(r.attempted_questions or 0)
            total_questions = len(question_meta_by_exam.get(r.exam_id, {}))
            unattempted = max(total_questions - attempted, 0)
            tab_switch_count = int(getattr(r, "tab_switch_count", 0) or 0)
            submission_mode = _submission_mode_for_exam(r)
            time_spent_each_question = _format_question_time_map(getattr(r, "question_time_map", {}) or {})
            topic_summary = _topic_analysis_for_exam_result(r, question_meta_by_exam.get(r.exam_id, {}))
            topic_analysis = topic_summary["text"]
            topic_list = topic_summary["topics"]

            results_payload.append({
                "result_id": r.id,
                "taken": True,
                "student_id": r.student_id,
                "usn": getattr(r.student, "usn", "") or "N/A",
                "student_name": _student_name(r.student),
                "college": getattr(getattr(r.student, "college", None), "name", ""),
                "course": getattr(getattr(r.student, "course", None), "name", ""),
                "title": test.title,
                "marks_obtained": r.marks_obtained,
                "total_marks": r.total_marks,
                "percentage": round(percentage, 2),
                "status": status,
                "attempted": attempted,
                "correct": r.correct_answers,
                "wrong": r.wrong_answers,
                "unattempted": unattempted,
                "tab_switch_count": tab_switch_count,
                "time_spent_each_question": time_spent_each_question,
                "submission_mode": submission_mode,
                "topic_analysis": topic_analysis,
                "topic_list": topic_list,
                "time_taken": str(r.time_taken) if r.time_taken else "",
                "submitted_at": localtime(r.submitted_at).strftime("%Y-%m-%d %H:%M"),
                "device_info": getattr(r, "device_info", "") or "-",
                "device_type": getattr(r, "device_type", "") or "-",
                "os_name": getattr(r, "os_name", "") or "-",
                "browser_name": getattr(r, "browser_name", "") or "-",
                "ip_address": getattr(r, "ip_address", "") or "-",
            })

        attempted_exam_by_eid = defaultdict(set)
        for r in qs:
            if r.student_id:
                attempted_exam_by_eid[r.exam_id].add(r.student_id)
        for tid in test_ids:
            test = tmap.get(tid) or Exam.objects.filter(id=tid).first()
            if not test:
                continue
            q_cnt = len(question_meta_by_exam.get(test.id, {}))
            unattempted_stus = get_scheduled_unattempted_students(
                "exam",
                test.id,
                attempted_exam_by_eid.get(test.id, set()),
                college_id=college_id,
                course_ids=course_ids,
                year_ids=year_ids,
                semester_ids=semester_ids,
                section_names=section_names,
            )
            for st in unattempted_stus:
                unatt_status = unattempted_status_for_student(st)
                if unatt_status == "Not Registered":
                    not_registered_count += 1
                else:
                    not_taken_count += 1
                results_payload.append({
                    "result_id": None,
                    "taken": False,
                    "registered": unatt_status == "Not Taken",
                    "student_id": str(st.id),
                    "usn": st.usn or "N/A",
                    "student_name": _student_name(st),
                    "college": st.college.name if st.college else "",
                    "course": st.course.name if st.course else "",
                    "title": test.title,
                    "marks_obtained": "-",
                    "total_marks": test.max_marks,
                    "percentage": None,
                    "status": unatt_status,
                    "attempted": "-",
                    "correct": "-",
                    "wrong": "-",
                    "unattempted": q_cnt,
                    "tab_switch_count": "-",
                    "time_spent_each_question": "-",
                    "submission_mode": unatt_status,
                    "topic_analysis": "-",
                    "topic_list": [],
                    "time_taken": "-",
                    "submitted_at": "-",
                    "device_info": "-",
                    "device_type": "-",
                    "os_name": "-",
                    "browser_name": "-",
                    "ip_address": "-",
                })

    elif ttype == "pre_assessment":
        # 1. Translate college and course UUID/IDs to text values for guest match
        college_name = College.objects.filter(id=college_id).values_list("name", flat=True).first() or ""
        course_names = list(Course.objects.filter(id__in=course_ids).values_list("name", flat=True))

        # Auto-evaluate and submit any pending in-progress attempts
        unsubmitted = ExamResult.objects.filter(
            pre_assessment__isnull=False
        ).exclude(submission_status__in=['submitted', 'accidental_submit', 'retaken'])
        for un_res in unsubmitted:
            try:
                from pre_assessment.views import evaluate_and_finalize_pre_assessment_result
                evaluate_and_finalize_pre_assessment_result(un_res)
            except Exception:
                pass

        qs = ExamResult.objects.filter(pre_assessment__isnull=False)

        if test_id and test_id.strip() and test_id.strip() not in ("all", "undefined", "null"):
            pre_ids = [t.strip() for t in test_id.split(",") if t.strip()]
            if pre_ids:
                qs = qs.filter(pre_assessment_id__in=pre_ids)

        if college_name:
            qs = qs.filter(candidate_college=college_name)
        if course_names:
            qs = qs.filter(candidate_course__in=course_names)
        if year_ids:
            qs = qs.filter(candidate_year__in=year_ids)
        if semester_ids:
            qs = qs.filter(candidate_sem__in=semester_ids)

        # Fetch and deduplicate to get the latest attempt per candidate email
        qs = qs.select_related("pre_assessment", "pre_assessment__exam").order_by("-submitted_at")
        grouped = defaultdict(list)
        for r in qs:
            grouped[(r.candidate_email, r.pre_assessment_id)].append(r)
        deduped = []
        for key, attempts in grouped.items():
            final_attempts = [a for a in attempts if a.submission_status in ['submitted', 'accidental_submit', 'suspicious', 'retaken', 'retake_allowed']]
            if final_attempts:
                deduped.append(final_attempts[0])
            else:
                deduped.append(attempts[0])
        qs = deduped

        # Map exams metadata
        pre_exam_ids = list(set([r.pre_assessment_id for r in qs]))
        pre_exams = {pe.id: pe for pe in PreAssessmentExam.objects.filter(id__in=pre_exam_ids).select_related("exam")}
        
        exam_ids = list(set([pe.exam_id for pe in pre_exams.values()]))
        tmap = {pe.id: pe.exam for pe in pre_exams.values()}
        
        question_meta_by_exam = defaultdict(dict)
        for q in ExamQuestion.objects.filter(exam_id__in=exam_ids).values("id", "exam_id", "section_tag", "marks"):
            question_meta_by_exam[q["exam_id"]][str(q["id"])] = {
                "topic": (q.get("section_tag") or "General").strip() or "General",
                "marks": float(q.get("marks") or 0),
            }

        # Populate payload
        for r in qs:
            pe_obj = pre_exams.get(r.pre_assessment_id)
            if not pe_obj:
                continue
            test = pe_obj.exam
            
            percentage = (r.marks_obtained / r.total_marks * 100.0) if r.total_marks else 0.0
            status = "Pass" if r.marks_obtained >= float(test.passing_marks) else "Fail"
            if status == "Pass":
                pass_count += 1
            else:
                fail_count += 1
            marks_list.append(percentage)
            if test and test.domain:
                dname = getattr(test.domain, "domain_name", "") or "General"
                domain_scores[dname].append(percentage)

            attempted = int(r.attempted_questions or 0)
            total_questions = len(question_meta_by_exam.get(test.id, {}))
            unattempted = max(total_questions - attempted, 0)
            tab_switch_count = int(getattr(r, "tab_switch_count", 0) or 0)
            submission_mode = _submission_mode_for_exam(r)
            time_spent_each_question = _format_question_time_map(getattr(r, "question_time_map", {}) or {})
            topic_summary = _topic_analysis_for_exam_result(r, question_meta_by_exam.get(test.id, {}))
            topic_analysis = topic_summary["text"]
            topic_list = topic_summary["topics"]

            results_payload.append({
                "result_id": r.id,
                "student_id": None,
                "usn": getattr(r, "candidate_usn", "") or "N/A",
                "student_name": r.candidate_name or "Guest",
                "email": getattr(r, "candidate_email", "") or "-",
                "phone": getattr(r, "candidate_phone", "") or "-",
                "college": r.candidate_college or "-",
                "course": r.candidate_course or "-",
                "title": f"{test.title} ({pe_obj.code})",
                "custom_data": getattr(r, "candidate_custom_data", {}) or {},
                "marks_obtained": r.marks_obtained,
                "total_marks": r.total_marks,
                "percentage": round(percentage, 2),
                "status": status,
                "attempted": attempted,
                "correct": r.correct_answers,
                "wrong": r.wrong_answers,
                "unattempted": unattempted,
                "tab_switch_count": tab_switch_count,
                "time_spent_each_question": time_spent_each_question,
                "submission_mode": submission_mode,
                "topic_analysis": topic_analysis,
                "topic_list": topic_list,
                "time_taken": str(r.time_taken) if r.time_taken else "",
                "submitted_at": localtime(r.submitted_at).strftime("%Y-%m-%d %H:%M"),
                "device_info": getattr(r, "device_info", "") or "-",
                "device_type": getattr(r, "device_type", "") or "-",
                "os_name": getattr(r, "os_name", "") or "-",
                "browser_name": getattr(r, "browser_name", "") or "-",
                "ip_address": getattr(r, "ip_address", "") or "-",
            })

        test_ids = list(set([pe.exam_id for pe in pre_exams.values()]))

    # Summary & chart
    avg = round(sum(marks_list) / len(marks_list), 2) if marks_list else 0.0
    best = round(max(marks_list), 2) if marks_list else 0.0
    worst = round(min(marks_list), 2) if marks_list else 0.0

    topic_to_students = defaultdict(set)
    for row in results_payload:
        student_name = row.get("student_name", "")
        for topic in row.get("topic_list", []):
            topic_name = str(topic or "").strip()
            if topic_name:
                topic_to_students[topic_name].add(student_name)

    topic_items = sorted(
        topic_to_students.items(),
        key=lambda item: (-len(item[1]), item[0].lower())
    )

    # Chart.js payload (only attempted submissions)
    attempted_rows_for_chart = [r for r in results_payload if r.get("taken", True) and r.get("percentage") is not None]
    chart = {
        "labels": [f"{r['student_name']}" for r in attempted_rows_for_chart],
        "values": [r["percentage"] for r in attempted_rows_for_chart],
        "topic_labels": [topic for topic, _students in topic_items],
        "topic_values": [len(students) for _topic, students in topic_items],
        "topic_students": {
            topic: sorted(list(students))
            for topic, students in topic_items
        },
    }

    # Aggregate Coding Metrics for Coding Analytics Dashboard
    coding_attempts = 0
    coding_passed_cases = 0
    coding_total_cases = 0
    languages_map = defaultdict(int)
    verdicts_map = defaultdict(int)

    for r in qs:
        breakdown = r.question_wise_breakdown or []
        if not isinstance(breakdown, list):
            continue
        for q_attempt in breakdown:
            ans_str = q_attempt.get("student_answer", "")
            is_code = False
            lang = None
            if ans_str:
                try:
                    import json
                    ans_data = json.loads(ans_str)
                    if isinstance(ans_data, dict) and "language" in ans_data:
                        is_code = True
                        lang = ans_data.get("language")
                except Exception:
                    pass
            if not is_code and ("passed_cases" in q_attempt or "verdict" in q_attempt):
                is_code = True

            if is_code:
                coding_attempts += 1
                if lang:
                    languages_map[str(lang).lower()] += 1
                
                verdict = q_attempt.get("verdict")
                if verdict:
                    verdicts_map[str(verdict)] += 1
                
                passed = q_attempt.get("passed_cases", 0)
                total = q_attempt.get("total_cases", 0)
                try:
                    coding_passed_cases += int(passed or 0)
                    coding_total_cases += int(total or 0)
                except Exception:
                    pass

    # Calculate test summary stats
    test_negative_marking = "No"
    total_questions_count = 0
    test_duration = 0
    test_max_marks = 0
    
    if test_ids:
        test_obj = next(iter(tmap.values())) if tmap else None
        if test_obj:
            test_duration = getattr(test_obj, "duration_minutes", 0) or 0
            test_max_marks = getattr(test_obj, "max_marks", 0) or 0
            
        if ttype == "practice":
            total_questions_count = sum(practice_question_count.values())
            has_negative = PracticeQuestion.objects.filter(practice_test_id__in=test_ids, negative_mark__gt=0).exists()
            test_negative_marking = "Yes" if has_negative else "No"
        else:
            total_questions_count = len(question_meta_by_exam.get(test_ids[0], {})) if test_ids else 0
            has_negative = ExamQuestion.objects.filter(exam_id__in=test_ids, negative_mark__gt=0).exists()
            test_negative_marking = "Yes" if has_negative else "No"

    # Calculate average time spent
    time_secs = []
    for r in qs:
        t_taken = getattr(r, "time_taken", None)
        if t_taken:
            if hasattr(t_taken, "total_seconds"):
                time_secs.append(t_taken.total_seconds())
    
    avg_secs = sum(time_secs) / len(time_secs) if time_secs else 0.0
    avg_minutes = int(avg_secs // 60)
    avg_remaining_secs = int(avg_secs % 60)
    avg_time_taken_formatted = f"{avg_minutes:02d}:{avg_remaining_secs:02d}"

    summary = {
        "pass": pass_count,
        "fail": fail_count,
        "not_taken": not_taken_count,
        "not_registered": not_registered_count,
        "avg": avg,
        "best": best,
        "worst": worst,
        "test_metadata": {
            "total_questions": total_questions_count,
            "max_marks": test_max_marks,
            "duration": test_duration,
            "negative_marking": test_negative_marking
        },
        "avg_time_taken_formatted": avg_time_taken_formatted,
        "coding": {
            "attempts": coding_attempts,
            "passed_cases": coding_passed_cases,
            "total_cases": coding_total_cases,
            "languages": dict(languages_map),
            "verdicts": dict(verdicts_map)
        }
    }
    domains_payload = [
        {"domain": name, "avg": round(sum(scores) / len(scores), 2)}
        for name, scores in domain_scores.items()
    ]
    return JsonResponse({"results": results_payload, "summary": summary, "chart": chart, "domains": domains_payload})


@login_required
@user_passes_test(is_admin)
@require_GET
def admin_perf_compare(request):
    """Compare multiple exams / practice tests / one-time assessments side-by-side and per student."""
    from admin_panel.performance_compare import build_exam_comparison_data, parse_compare_items

    items = parse_compare_items(request.GET.get("items", ""))
    if not items:
        return JsonResponse(
            {"status": "error", "message": "Select at least 1 exam to compare."},
            status=400,
        )

    data = build_exam_comparison_data(
        request.user,
        items=items,
        college_id=request.GET.get("college") or None,
        course_raw=request.GET.get("course", ""),
        year_raw=request.GET.get("year", ""),
        semester_raw=request.GET.get("semester", ""),
        section_raw=request.GET.get("section", ""),
    )
    return JsonResponse({"status": "success", **data})


@login_required
@user_passes_test(is_admin)
@require_GET
def admin_perf_compare_download(request):
    """Download styled multi-sheet Excel comparison workbook for selected exams."""
    from admin_panel.performance_compare import (
        build_exam_comparison_data,
        build_exam_comparison_workbook,
        parse_compare_items,
    )

    items = parse_compare_items(request.GET.get("items", ""))
    if not items:
        return JsonResponse(
            {"status": "error", "message": "Select at least 1 exam to export comparison."},
            status=400,
        )

    data = build_exam_comparison_data(
        request.user,
        items=items,
        college_id=request.GET.get("college") or None,
        course_raw=request.GET.get("course", ""),
        year_raw=request.GET.get("year", ""),
        semester_raw=request.GET.get("semester", ""),
        section_raw=request.GET.get("section", ""),
    )
    xlsx_bytes = build_exam_comparison_workbook(data)
    resp = HttpResponse(
        xlsx_bytes,
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    resp["Content-Disposition"] = 'attachment; filename="Multi_Exam_Comparison_Analysis.xlsx"'
    return resp


def is_admin_or_tpo(user):
    return user.is_authenticated and user.role in ('admin', 'college_admin', 'tpo', 'faculty')
<<<<<<< HEAD


def _parse_code_answer(ans_str):
    """Parse JSON-encoded coding response if present."""
    if not ans_str:
        return None
    try:
        parsed = json.loads(ans_str)
        if isinstance(parsed, dict) and "code" in parsed:
            return {
                "code": parsed.get("code", ""),
                "language": parsed.get("language", "python"),
            }
    except Exception:
        pass
    return None


def _build_question_breakdown(questions, raw_breakdown, unanswered_label="— (Unanswered)"):
    """Build ordered question-by-question breakdown dicts for ExamResult or PracticeResult."""
    question_map = {str(q.id): q for q in questions}
    breakdown_map = {}
    for item in (raw_breakdown or []):
        if isinstance(item, dict):
            q_id = str(item.get("question_id") or "")
            if q_id:
                breakdown_map[q_id] = item

    breakdown_data = []
    seen_ids = set()

    def _entry_from_item(q_id, q_obj, item):
        ans_str = item.get("student_answer") or item.get("answer") or ""
        return {
            "question_id": q_id,
            "question_text": q_obj.question_text if q_obj else "Question text not available",
            "type": item.get("type") or (q_obj.type if q_obj else "N/A"),
            "max_marks": q_obj.marks if q_obj else None,
            "student_answer": ans_str,
            "parsed_code": _parse_code_answer(ans_str),
            "correct_answer": item.get("correct_answer") or (q_obj.correct_answer if q_obj else "N/A"),
            "correct": item.get("correct", False),
            "marks_awarded": item.get("marks_awarded", 0),
            "verdict": item.get("verdict") or ("Accepted" if item.get("correct") else "Wrong Answer"),
            "passed": item.get("passed", 0),
            "total": item.get("total", 0),
            "test_results": item.get("test_results") or [],
        }

    for q in questions:
        q_id = str(q.id)
        seen_ids.add(q_id)
        item = breakdown_map.get(q_id)
        if item is not None:
            breakdown_data.append(_entry_from_item(q_id, q, item))
        else:
            breakdown_data.append({
                "question_id": q_id,
                "question_text": q.question_text,
                "type": q.type,
                "max_marks": q.marks,
                "student_answer": unanswered_label,
                "parsed_code": None,
                "correct_answer": q.correct_answer if q.type in ["MCQ", "TF"] else "—",
                "correct": False,
                "marks_awarded": 0,
                "verdict": "Completed",
                "passed": 0,
                "total": 0,
                "test_results": [],
            })

    for item in (raw_breakdown or []):
        if isinstance(item, dict):
            q_id = str(item.get("question_id") or "")
            if q_id and q_id not in seen_ids:
                breakdown_data.append(_entry_from_item(q_id, question_map.get(q_id), item))

    return breakdown_data


def _build_perf_result_detail_data(ttype, result_id, prefetched_result=None, questions_cache=None):
    """
    Build the complete Student Detailed Report payload for an ExamResult or PracticeResult.
    Shared by both the JSON detail API, single PDF download, and bulk ZIP PDF export.
    """
    if ttype in ("exam", "pre_assessment"):
        if prefetched_result is not None:
            result = prefetched_result
        else:
            result = get_object_or_404(
                ExamResult.objects.select_related(
                    "student", "student__user", "student__college", "student__course", "student__section",
                    "exam", "pre_assessment", "pre_assessment__exam", "scheduled_exam",
                ),
                id=result_id,
            )
        exam_obj = result.exam or (result.pre_assessment.exam if result.pre_assessment else None)
        test_title = result.exam_title or (exam_obj.title if exam_obj else "N/A")
        passing_marks = float(exam_obj.passing_marks) if (exam_obj and exam_obj.passing_marks) else 0.0
        if exam_obj:
            cache_key = ("exam", exam_obj.id)
            if questions_cache is not None and cache_key in questions_cache:
                exam_questions = questions_cache[cache_key]
            else:
                exam_questions = list(ExamQuestion.objects.filter(exam=exam_obj))
                if questions_cache is not None:
                    questions_cache[cache_key] = exam_questions
        else:
            exam_questions = []
        unanswered_label = (
            "— (Recorded in final score)" if (result.attempted_questions or 0) > 0 else "— (Unanswered)"
        )
        breakdown_data = _build_question_breakdown(exam_questions, result.question_wise_breakdown, unanswered_label)
    elif ttype == "practice":
        if prefetched_result is not None:
            result = prefetched_result
        else:
            result = get_object_or_404(
                PracticeResult.objects.select_related(
                    "student", "student__user", "student__college", "student__course", "student__section",
                    "practice_test",
                ),
                id=result_id,
            )
        test_title = result.practice_title or (result.practice_test.title if result.practice_test else "N/A")
        passing_marks = float(result.practice_test.passing_marks) if (result.practice_test and result.practice_test.passing_marks) else 0.0
        if result.practice_test:
            cache_key = ("practice", result.practice_test_id)
            if questions_cache is not None and cache_key in questions_cache:
                practice_questions = questions_cache[cache_key]
            else:
                practice_questions = list(PracticeQuestion.objects.filter(practice_test=result.practice_test))
                if questions_cache is not None:
                    questions_cache[cache_key] = practice_questions
        else:
            practice_questions = []
        breakdown_data = _build_question_breakdown(practice_questions, result.question_wise_breakdown)
    else:
        raise ValueError("Invalid test type")

    student = result.student
    if student:
        mobile = getattr(student, "phone", None) or (
            str(student.user.mobile_number) if student.user and getattr(student.user, "mobile_number", None) else None
        )
        student_data = {
            "name": _student_name(student),
            "usn": student.usn or "N/A",
            "email": student.user.email if (student.user and student.user.email) else "N/A",
            "phone": mobile or "N/A",
            "college": student.college.name if student.college else "N/A",
            "course": student.course.name if student.course else "N/A",
            "semester": student.semester,
            "year": student.year,
            "section": student.section.name if student.section else "N/A",
            "custom_data": {},
        }
    else:
        student_data = {
            "name": getattr(result, "candidate_name", "N/A") or "N/A",
            "usn": getattr(result, "candidate_usn", "N/A") or "N/A",
            "email": getattr(result, "candidate_email", "N/A") or "N/A",
            "phone": getattr(result, "candidate_phone", "N/A") or "N/A",
            "college": getattr(result, "candidate_college", "N/A") or "N/A",
            "course": getattr(result, "candidate_course", "N/A") or "N/A",
            "semester": getattr(result, "candidate_sem", "N/A") or "N/A",
            "year": getattr(result, "candidate_year", "N/A") or "N/A",
            "section": "N/A",
            "custom_data": getattr(result, "candidate_custom_data", {}) or {},
        }

    time_taken_str = "N/A"
    if result.time_taken:
        total_seconds = int(result.time_taken.total_seconds())
        mins = total_seconds // 60
        secs = total_seconds % 60
        time_taken_str = f"{mins}m {secs}s"

    response_data = {
        "student": student_data,
        "test_title": test_title,
        "test_type": ttype.upper(),
        "total_marks": result.total_marks,
        "marks_obtained": result.marks_obtained,
        "passing_marks": passing_marks,
        "percentage": round((result.marks_obtained / result.total_marks * 100.0) if result.total_marks else 0.0, 2),
        "status": "Pass" if result.marks_obtained >= passing_marks else "Fail",
        "attempted_questions": result.attempted_questions,
        "correct_answers": result.correct_answers,
        "wrong_answers": result.wrong_answers,
        "time_taken": time_taken_str,
        "submitted_at": localtime(result.submitted_at).strftime("%Y-%m-%d %I:%M %p"),
        "question_wise_breakdown": breakdown_data,
    }

    if ttype in ("exam", "pre_assessment"):
        response_data.update({
            "tab_switch_count": getattr(result, "tab_switch_count", 0),
            "submission_mode": _submission_mode_for_exam(result),
            "device_info": getattr(result, "device_info", "") or "-",
            "device_type": getattr(result, "device_type", "") or "-",
            "os_name": getattr(result, "os_name", "") or "-",
            "browser_name": getattr(result, "browser_name", "") or "-",
            "ip_address": getattr(result, "ip_address", "") or "-",
        })

    return response_data
=======
>>>>>>> origin/my-lms-contribution


@login_required
@user_passes_test(is_admin_or_tpo)
def admin_perf_result_detail(request):
    """
    Returns detailed question-by-question result for an ExamResult or PracticeResult.
    """
    ttype = request.GET.get("type")
    result_id = request.GET.get("id")

    if not ttype or not result_id:
        return JsonResponse({"error": "Missing parameters"}, status=400)

    try:
<<<<<<< Updated upstream
        response_data = _build_perf_result_detail_data(ttype, result_id)
=======
        if ttype in ("exam", "pre_assessment"):
            result = get_object_or_404(ExamResult.objects.select_related("student", "exam", "pre_assessment", "pre_assessment__exam"), id=result_id)
            if request.user.role in ('college_admin', 'faculty'):
                from college.permissions import get_user_college
                user_col = get_user_college(request.user)
                if user_col and result.student and result.student.college_id != user_col.id:
                    return JsonResponse({"error": "Unauthorized access"}, status=403)
            exam_obj = result.exam or (result.pre_assessment.exam if result.pre_assessment else None)
            test_title = result.exam_title or (exam_obj.title if exam_obj else "N/A")
            passing_marks = float(exam_obj.passing_marks) if (exam_obj and exam_obj.passing_marks) else 0.0
            
            # Fetch exam questions to map the text
            exam_questions = list(ExamQuestion.objects.filter(exam=exam_obj)) if exam_obj else []
            question_map = {str(q.id): q for q in exam_questions}
            interview_by_question = {}
            if result.scheduled_exam_id and result.student_id:
                from assessments.models import InterviewSession

                sessions = (
                    InterviewSession.objects.filter(
                        user=result.student.user,
                        scheduled_exam_id=result.scheduled_exam_id,
                        exam_question__in=exam_questions,
                        completed_at__isnull=False,
                    )
                    .prefetch_related("messages")
                    .order_by("-completed_at", "-pk")
                )
                for session in sessions:
                    interview_by_question.setdefault(session.exam_question_id, session)
            
            breakdown_map = {}
            for item in (result.question_wise_breakdown or []):
                if isinstance(item, dict):
                    q_id = str(item.get("question_id") or "")
                    if q_id:
                        breakdown_map[q_id] = item

            breakdown_data = []
            seen_ids = set()

            # Iterate through exam_questions in natural exam order
            for q in exam_questions:
                q_id = str(q.id)
                seen_ids.add(q_id)
                item = breakdown_map.get(q_id)

                if item is not None:
                    ans_str = item.get("student_answer") or item.get("answer") or ""
                    interview = interview_by_question.get(q.pk) if q else None
                    interview_answers = (
                        "\n\n".join(
                            message.content
                            for message in interview.messages.all()
                            if message.speaker == "candidate"
                        )
                        if interview
                        else ""
                    )
                    if interview_answers:
                        ans_str = interview_answers
                    parsed_code = None
                    if ans_str:
                        try:
                            import json
                            parsed = json.loads(ans_str)
                            if isinstance(parsed, dict) and "code" in parsed:
                                parsed_code = {
                                    "code": parsed.get("code", ""),
                                    "language": parsed.get("language", "python")
                                }
                        except Exception:
                            pass

                    breakdown_data.append({
                        "question_id": q_id,
                        "question_text": q.question_text if q else "Question text not available",
                        "type": item.get("type") or (q.type if q else "N/A"),
                        "student_answer": ans_str,
                        "parsed_code": parsed_code,
                        "correct_answer": (
                            item.get("correct_answer")
                            or (
                                q.voice_response_rubric
                                if q and q.type == "VOICE"
                                else q.correct_answer
                                if q and q.type in {"MCQ", "TF"}
                                else "—"
                            )
                        ),
                        "correct": item.get("correct", False),
                        "marks_awarded": item.get("marks_awarded", 0),
                        "verdict": item.get("verdict") or ("Accepted" if item.get("correct") else "Wrong Answer"),
                        "passed": item.get("passed", 0),
                        "total": item.get("total", 0),
                        "test_results": item.get("test_results") or [],
                        "voice_response_score": item.get("voice_response_score"),
                        "voice_response_human_rating": item.get(
                            "voice_response_human_rating"
                        ),
                        "voice_response_stt_accuracy_score": item.get(
                            "voice_response_stt_accuracy_score"
                        ),
                        "voice_response_stt_accuracy_status": item.get(
                            "voice_response_stt_accuracy_status", ""
                        ),
                        "voice_response_stt_accuracy_rationale": item.get(
                            "voice_response_stt_accuracy_rationale", ""
                        ),
                        "voice_response_combined_decision": item.get(
                            "voice_response_combined_decision", ""
                        ),
                        "voice_response_combined_decision_rationale": item.get(
                            "voice_response_combined_decision_rationale", ""
                        ),
                        "voice_response_feedback": item.get("voice_response_feedback", ""),
                        "voice_response_rationale": item.get("voice_response_rationale", ""),
                        "voice_response_criteria": item.get("voice_response_criteria", []),
                        "voice_response_competency_profile": item.get(
                            "voice_response_competency_profile", []
                        ),
                        "voice_response_competency_profile_note": item.get(
                            "voice_response_competency_profile_note", ""
                        ),
                        "voice_response_matched_points": item.get("voice_response_matched_points", []),
                        "voice_response_missing_points": item.get("voice_response_missing_points", []),
                        "voice_response_evaluation_status": (
                            item.get("voice_response_evaluation_status")
                            or ("legacy_length_only" if q and q.type == "VOICE" else "")
                        ),
                        "interview_score": (
                            interview.evaluation_score
                            if interview
                            else item.get("interview_score")
                        ),
                        "interview_evaluation": (
                            interview.evaluation
                            if interview
                            else item.get("interview_evaluation")
                        ),
                        "interview_feedback": (
                            interview.feedback
                            if interview
                            else item.get("interview_feedback", "")
                        ),
                    })
                else:
                    # Fallback for historical results where only some questions were captured in breakdown JSON
                    breakdown_data.append({
                        "question_id": q_id,
                        "question_text": q.question_text,
                        "type": q.type,
                        "student_answer": "— (Recorded in final score)" if (result.attempted_questions or 0) > 0 else "— (Unanswered)",
                        "parsed_code": None,
                        "correct_answer": q.correct_answer if q.type in ["MCQ", "TF"] else "—",
                        "correct": False,
                        "marks_awarded": 0,
                        "verdict": "Completed",
                        "passed": 0,
                        "total": 0,
                        "test_results": [],
                        "voice_response_evaluation_status": "",
                        "interview_evaluation": None,
                    })

            # Append any leftover breakdown items (e.g. dynamic questions)
            for item in (result.question_wise_breakdown or []):
                if isinstance(item, dict):
                    q_id = str(item.get("question_id") or "")
                    if q_id and q_id not in seen_ids:
                        q_obj = question_map.get(q_id)
                        ans_str = item.get("student_answer") or item.get("answer") or ""
                        parsed_code = None
                        if ans_str:
                            try:
                                import json
                                parsed = json.loads(ans_str)
                                if isinstance(parsed, dict) and "code" in parsed:
                                    parsed_code = {
                                        "code": parsed.get("code", ""),
                                        "language": parsed.get("language", "python")
                                    }
                            except Exception:
                                pass

                        breakdown_data.append({
                            "question_id": q_id,
                            "question_text": q_obj.question_text if q_obj else "Question text not available",
                            "type": item.get("type") or (q_obj.type if q_obj else "N/A"),
                            "student_answer": ans_str,
                            "parsed_code": parsed_code,
                            "correct_answer": item.get("correct_answer") or (q_obj.correct_answer if q_obj else "N/A"),
                            "correct": item.get("correct", False),
                            "marks_awarded": item.get("marks_awarded", 0),
                            "verdict": item.get("verdict") or ("Accepted" if item.get("correct") else "Wrong Answer"),
                            "passed": item.get("passed", 0),
                            "total": item.get("total", 0),
                            "test_results": item.get("test_results") or [],
                            "voice_response_score": item.get("voice_response_score"),
                            "voice_response_human_rating": item.get(
                                "voice_response_human_rating"
                            ),
                            "voice_response_stt_accuracy_score": item.get(
                                "voice_response_stt_accuracy_score"
                            ),
                            "voice_response_stt_accuracy_status": item.get(
                                "voice_response_stt_accuracy_status", ""
                            ),
                            "voice_response_stt_accuracy_rationale": item.get(
                                "voice_response_stt_accuracy_rationale", ""
                            ),
                            "voice_response_combined_decision": item.get(
                                "voice_response_combined_decision", ""
                            ),
                            "voice_response_combined_decision_rationale": item.get(
                                "voice_response_combined_decision_rationale", ""
                            ),
                            "voice_response_feedback": item.get("voice_response_feedback", ""),
                            "voice_response_rationale": item.get("voice_response_rationale", ""),
                            "voice_response_criteria": item.get("voice_response_criteria", []),
                            "voice_response_competency_profile": item.get(
                                "voice_response_competency_profile", []
                            ),
                            "voice_response_competency_profile_note": item.get(
                                "voice_response_competency_profile_note", ""
                            ),
                            "voice_response_matched_points": item.get("voice_response_matched_points", []),
                            "voice_response_missing_points": item.get("voice_response_missing_points", []),
                            "voice_response_evaluation_status": item.get("voice_response_evaluation_status", ""),
                            "interview_score": item.get("interview_score"),
                            "interview_evaluation": item.get("interview_evaluation"),
                            "interview_feedback": item.get("interview_feedback", ""),
                        })

        elif ttype == "practice":
            result = get_object_or_404(PracticeResult.objects.select_related("student", "practice_test"), id=result_id)
            if request.user.role in ('college_admin', 'faculty'):
                from college.permissions import get_user_college
                user_col = get_user_college(request.user)
                if user_col and result.student and result.student.college_id != user_col.id:
                    return JsonResponse({"error": "Unauthorized access"}, status=403)
            test_title = result.practice_title or (result.practice_test.title if result.practice_test else "N/A")
            passing_marks = float(result.practice_test.passing_marks) if (result.practice_test and result.practice_test.passing_marks) else 0.0
            
            # Fetch practice questions
            practice_questions = list(PracticeQuestion.objects.filter(practice_test=result.practice_test)) if result.practice_test else []
            question_map = {str(q.id): q for q in practice_questions}
            
            breakdown_map = {}
            for item in (result.question_wise_breakdown or []):
                if isinstance(item, dict):
                    q_id = str(item.get("question_id") or "")
                    if q_id:
                        breakdown_map[q_id] = item

            breakdown_data = []
            seen_ids = set()

            for q in practice_questions:
                q_id = str(q.id)
                seen_ids.add(q_id)
                item = breakdown_map.get(q_id)

                if item is not None:
                    ans_str = item.get("student_answer") or item.get("answer") or ""
                    parsed_code = None
                    if ans_str:
                        try:
                            import json
                            parsed = json.loads(ans_str)
                            if isinstance(parsed, dict) and "code" in parsed:
                                parsed_code = {
                                    "code": parsed.get("code", ""),
                                    "language": parsed.get("language", "python")
                                }
                        except Exception:
                            pass

                    breakdown_data.append({
                        "question_id": q_id,
                        "question_text": q.question_text if q else "Question text not available",
                        "type": item.get("type") or (q.type if q else "N/A"),
                        "student_answer": ans_str,
                        "parsed_code": parsed_code,
                        "correct_answer": item.get("correct_answer") or (q.correct_answer if q else "N/A"),
                        "correct": item.get("correct", False),
                        "marks_awarded": item.get("marks_awarded", 0),
                        "verdict": item.get("verdict") or ("Accepted" if item.get("correct") else "Wrong Answer"),
                        "passed": item.get("passed", 0),
                        "total": item.get("total", 0),
                    })
                else:
                    breakdown_data.append({
                        "question_id": q_id,
                        "question_text": q.question_text,
                        "type": q.type,
                        "student_answer": "— (Unanswered)",
                        "parsed_code": None,
                        "correct_answer": q.correct_answer if q.type in ["MCQ", "TF"] else "—",
                        "correct": False,
                        "marks_awarded": 0,
                        "verdict": "Completed",
                        "passed": 0,
                        "total": 0,
                    })

            for item in (result.question_wise_breakdown or []):
                if isinstance(item, dict):
                    q_id = str(item.get("question_id") or "")
                    if q_id and q_id not in seen_ids:
                        q_obj = question_map.get(q_id)
                        ans_str = item.get("student_answer") or item.get("answer") or ""
                        parsed_code = None
                        if ans_str:
                            try:
                                import json
                                parsed = json.loads(ans_str)
                                if isinstance(parsed, dict) and "code" in parsed:
                                    parsed_code = {
                                        "code": parsed.get("code", ""),
                                        "language": parsed.get("language", "python")
                                    }
                            except Exception:
                                pass

                        breakdown_data.append({
                            "question_id": q_id,
                            "question_text": q_obj.question_text if q_obj else "Question text not available",
                            "type": item.get("type") or (q_obj.type if q_obj else "N/A"),
                            "student_answer": ans_str,
                            "parsed_code": parsed_code,
                            "correct_answer": item.get("correct_answer") or (q_obj.correct_answer if q_obj else "N/A"),
                            "correct": item.get("correct", False),
                            "marks_awarded": item.get("marks_awarded", 0),
                            "verdict": item.get("verdict") or ("Accepted" if item.get("correct") else "Wrong Answer"),
                            "passed": item.get("passed", 0),
                            "total": item.get("total", 0),
                        })
        else:
            return JsonResponse({"error": "Invalid test type"}, status=400)

        # Basic student details
        student = result.student
        if student:
            student_data = {
                "name": _student_name(student),
                "usn": student.usn or "N/A",
                "email": student.user.email if (student.user and student.user.email) else "N/A",
                "phone": getattr(student, "phone", "N/A") or "N/A",
                "college": student.college.name if student.college else "N/A",
                "course": student.course.name if student.course else "N/A",
                "semester": student.semester,
                "year": student.year,
                "section": student.section.name if student.section else "N/A",
                "custom_data": {},
            }
        else:
            student_data = {
                "name": getattr(result, "candidate_name", "N/A") or "N/A",
                "usn": getattr(result, "candidate_usn", "N/A") or "N/A",
                "email": getattr(result, "candidate_email", "N/A") or "N/A",
                "phone": getattr(result, "candidate_phone", "N/A") or "N/A",
                "college": getattr(result, "candidate_college", "N/A") or "N/A",
                "course": getattr(result, "candidate_course", "N/A") or "N/A",
                "semester": getattr(result, "candidate_sem", "N/A") or "N/A",
                "year": getattr(result, "candidate_year", "N/A") or "N/A",
                "section": "N/A",
                "custom_data": getattr(result, "candidate_custom_data", {}) or {},
            }

        # Format time taken
        time_taken_str = "N/A"
        if result.time_taken:
            total_seconds = int(result.time_taken.total_seconds())
            mins = total_seconds // 60
            secs = total_seconds % 60
            time_taken_str = f"{mins}m {secs}s"

        response_data = {
            "student_id": str(student.id) if student else None,
            "student": student_data,
            "test_title": test_title,
            "test_type": ttype.upper(),
            "total_marks": result.total_marks,
            "marks_obtained": result.marks_obtained,
            "passing_marks": passing_marks,
            "percentage": round((result.marks_obtained / result.total_marks * 100.0) if result.total_marks else 0.0, 2),
            "status": "Pass" if result.marks_obtained >= passing_marks else "Fail",
            "attempted_questions": result.attempted_questions,
            "correct_answers": result.correct_answers,
            "wrong_answers": result.wrong_answers,
            "time_taken": time_taken_str,
            "submitted_at": localtime(result.submitted_at).strftime("%Y-%m-%d %I:%M %p"),
            "question_wise_breakdown": breakdown_data,
        }

        if ttype in ("exam", "pre_assessment"):
            response_data.update({
                "tab_switch_count": getattr(result, "tab_switch_count", 0),
                "submission_mode": _submission_mode_for_exam(result),
                "device_info": getattr(result, "device_info", "") or "-",
                "device_type": getattr(result, "device_type", "") or "-",
                "os_name": getattr(result, "os_name", "") or "-",
                "browser_name": getattr(result, "browser_name", "") or "-",
                "ip_address": getattr(result, "ip_address", "") or "-",
            })

>>>>>>> Stashed changes
        return JsonResponse(response_data)
    except ValueError as e:
        return JsonResponse({"error": str(e)}, status=400)
    except Http404:
        return JsonResponse({"error": "Result not found"}, status=404)
    except Exception as e:
        import logging
        logger = logging.getLogger(__name__)
        logger.exception("Error in admin_perf_result_detail API")
        return JsonResponse({"error": str(e)}, status=500)


@login_required
@user_passes_test(is_admin_or_tpo)
def admin_perf_result_detail_pdf(request):
    """
    Download the complete Student Detailed Report as a formatted multi-page PDF.
    """
    from admin_panel.pdf_reports import generate_student_detail_pdf

    ttype = request.GET.get("type")
    result_id = request.GET.get("id")

    if not ttype or not result_id:
        return HttpResponse("Missing required parameters: type and id", status=400)

    try:
        detail_data = _build_perf_result_detail_data(ttype, result_id)
        pdf_bytes = generate_student_detail_pdf(detail_data)

        student = detail_data.get("student") or {}
        identifier = student.get("usn") if student.get("usn") not in (None, "", "N/A") else student.get("name", "Student")
        safe_id = re.sub(r"[^A-Za-z0-9_-]+", "_", str(identifier)).strip("_") or "Student"
        safe_test = re.sub(r"[^A-Za-z0-9_-]+", "_", str(detail_data.get("test_title") or ttype)).strip("_") or "Report"
        filename = f"Student_Detailed_Report_{safe_id}_{safe_test}.pdf"

        response = HttpResponse(pdf_bytes, content_type="application/pdf")
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        return response
    except ValueError as e:
        return HttpResponse(str(e), status=400)
    except Http404:
        return HttpResponse("Result not found", status=404)
    except Exception as e:
        import logging
        logger = logging.getLogger(__name__)
        logger.exception("Error generating Student Detailed Report PDF")
        return HttpResponse(f"Failed to generate PDF report: {e}", status=500)


@login_required
@user_passes_test(is_admin)
def admin_perf_download_zip(request):
    """
    Generate individual Student Detailed Report PDFs for every student matching the
    selected performance filters and bundle them into a single ZIP download.
    """
    import zipfile
    from io import BytesIO
    from django.test.client import RequestFactory
    from admin_panel.pdf_reports import generate_student_detail_pdf

    ttype = request.GET.get("type")
    if ttype not in ("practice", "exam", "pre_assessment"):
        return HttpResponse("Invalid type", status=400)

    rf = RequestFactory()
    fake = rf.get("/fake", data=request.GET)
    fake.user = request.user
    res = admin_perf_results(fake)
    data = json.loads(res.content.decode("utf-8"))
    results = data.get("results", [])

    if not results:
        return HttpResponse("No student reports found for the selected filters.", status=404)

    result_ids = [r.get("result_id") for r in results if r.get("result_id") is not None]
    if not result_ids:
        return HttpResponse("No student reports found for the selected filters.", status=404)

    # Batch-fetch ORM objects in one query to avoid N+1 overhead
    if ttype in ("exam", "pre_assessment"):
        prefetched_map = {
            obj.id: obj
            for obj in ExamResult.objects.select_related(
                "student", "student__user", "student__college", "student__course", "student__section",
                "exam", "pre_assessment", "pre_assessment__exam", "scheduled_exam",
            ).filter(id__in=result_ids)
        }
    else:
        prefetched_map = {
            obj.id: obj
            for obj in PracticeResult.objects.select_related(
                "student", "student__user", "student__college", "student__course", "student__section",
                "practice_test",
            ).filter(id__in=result_ids)
        }

    questions_cache = {}
    used_filenames = set()
    zip_buffer = BytesIO()

    with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        for r_item in results:
            rid = r_item.get("result_id")
            prefetched_obj = prefetched_map.get(rid)
            if not prefetched_obj:
                continue

            detail_data = _build_perf_result_detail_data(
                ttype,
                rid,
                prefetched_result=prefetched_obj,
                questions_cache=questions_cache,
            )
            pdf_bytes = generate_student_detail_pdf(detail_data)

            student = detail_data.get("student") or {}
            usn = student.get("usn") if student.get("usn") not in (None, "", "N/A") else ""
            name = student.get("name") or "Student"
            test_title = detail_data.get("test_title") or ttype

            safe_usn = re.sub(r"[^A-Za-z0-9_-]+", "_", str(usn)).strip("_")
            safe_name = re.sub(r"[^A-Za-z0-9_-]+", "_", str(name)).strip("_") or "Student"
            safe_test = re.sub(r"[^A-Za-z0-9_-]+", "_", str(test_title)).strip("_")[:40] or "Report"

            base_parts = [p for p in (safe_usn, safe_name, safe_test) if p]
            base_name = "_".join(base_parts)
            pdf_name = f"{base_name}.pdf"
            counter = 2
            while pdf_name.lower() in used_filenames:
                pdf_name = f"{base_name}_{counter}.pdf"
                counter += 1
            used_filenames.add(pdf_name.lower())

            zf.writestr(pdf_name, pdf_bytes)

    zip_buffer.seek(0)
    college_label = (results[0].get("college") or "College") if results else "College"
    safe_college = re.sub(r"[^A-Za-z0-9_-]+", "_", str(college_label)).strip("_") or "College"
    zip_filename = f"All_Student_Detailed_Reports_{safe_college}_{ttype}.zip"

    response = HttpResponse(zip_buffer.getvalue(), content_type="application/zip")
    response["Content-Disposition"] = f'attachment; filename="{zip_filename}"'
    return response


@login_required
@user_passes_test(is_admin)
def admin_perf_selected_students_download(request):
    """Download an Excel performance report for one or more selected students from Admin Performance."""
    from admin_panel.performance_compare import (
        build_selected_students_workbook,
        parse_selected_student_uuids,
    )
    from college.permissions import get_user_college

    if request.method not in ("GET", "POST"):
        return JsonResponse({"error": "Method not allowed."}, status=405)

    student_ids = parse_selected_student_uuids(request)
    if not student_ids:
        return JsonResponse({"error": "Please select at least one student to download a report."}, status=400)

    students_qs = (
        StudentProfile.objects
        .filter(id__in=student_ids, is_current=True)
        .select_related("user", "college", "course", "section")
        .order_by("user__first_name", "usn")
    )

    scope_label = "All Colleges"
    if request.user.role in ("college_admin", "faculty"):
        user_col = get_user_college(request.user)
        if user_col:
            students_qs = students_qs.filter(college=user_col)
            scope_label = user_col.name

    params = request.POST if request.method == "POST" else request.GET
    college_filter = (params.get("college") or "").strip()
    if college_filter and scope_label == "All Colleges":
        col_name = College.objects.filter(id=college_filter).values_list("name", flat=True).first()
        if col_name:
            students_qs = students_qs.filter(college_id=college_filter)
            scope_label = col_name

    students = list(students_qs)
    if not students:
        return JsonResponse({"error": "No matching students found for your selection."}, status=404)

    test_type = (params.get("type") or "").strip().lower()
    raw_test = (params.get("test") or "").strip()
    selected_exam = ""
    selected_practice = ""
    include_exams = True
    include_practice = True
    if test_type == "exam":
        include_practice = False
        selected_exam = raw_test.split(",")[0].strip() if raw_test and "," not in raw_test else ""
    elif test_type == "practice":
        include_exams = False
        selected_practice = raw_test.split(",")[0].strip() if raw_test and "," not in raw_test else ""
    elif test_type == "pre_assessment":
        include_practice = False

    xlsx_bytes, filename = build_selected_students_workbook(
        students,
        scope_label=scope_label,
        selected_exam=selected_exam,
        selected_practice=selected_practice,
        include_exams=include_exams,
        include_practice=include_practice,
    )
    resp = HttpResponse(
        xlsx_bytes,
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    resp["Content-Disposition"] = f'attachment; filename="{filename}"'
    return resp


@login_required
@user_passes_test(is_admin)
def admin_perf_download(request):
    """
    Download Excel report for student performance with enriched monitoring columns and custom collected student data.
    """
    from django.http import HttpResponse
    from django.test.client import RequestFactory
    from io import BytesIO
    from datetime import datetime
    import json
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.drawing.image import Image
    from openpyxl.chart import BarChart, Reference, PieChart
    from openpyxl.chart.label import DataLabelList
    from openpyxl.utils import get_column_letter
    from student.models import StudentProfile

    # Validate type
    ttype = request.GET.get("type")
    if ttype not in ("practice", "exam", "pre_assessment"):
        raise Http404("Invalid type")

    # Fetch data from admin_perf_results
    rf = RequestFactory()
    fake = rf.get("/fake", data=request.GET)
    fake.user = request.user
    res = admin_perf_results(fake)
    data = json.loads(res.content.decode("utf-8"))

    results = data.get("results", [])
    summary = data.get("summary", {})

    # Workbook setup
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Student Performance"

    # ---------- HEADER ----------
    green_fill = PatternFill(start_color="008037", end_color="008037", fill_type="solid")

    # Logo in corner
    logo_path = "static/images/atomshaalelogo.png"
    try:
        img = Image(logo_path)
        img.width, img.height = 160, 70
        ws.add_image(img, "A1")
    except Exception:
        pass

    # Title (green banner only for middle section)
    ws.merge_cells("C1:O3")
    ws["C1"] = "STUDENT PERFORMANCE"
    ws["C1"].font = Font(size=22, bold=True, color="FFFFFF", name="Calibri")
    ws["C1"].alignment = Alignment(horizontal="center", vertical="center")
    for row in ws["C1:O3"]:
        for cell in row:
            cell.fill = green_fill

    # ---------- SUMMARY ----------
    start_row = 5
    ws[f"A{start_row}"] = "Summary"
    ws[f"A{start_row}"].font = Font(size=14, bold=True)
    summary_data = [
        ["Total Students", len(results)],
        ["Passed", summary.get("pass", 0)],
        ["Failed", summary.get("fail", 0)],
        ["Not Taken", summary.get("not_taken", 0)],
        ["Not Registered", summary.get("not_registered", 0)],
        ["Average (%)", summary.get("avg", 0)],
        ["Best (%)", summary.get("best", 0)],
        ["Lowest (%)", summary.get("worst", 0)],
    ]
    for label, value in summary_data:
        start_row += 1
        ws[f"A{start_row}"] = label
        ws[f"B{start_row}"] = value

    start_row += 2

    # Discover custom collected student data columns
    custom_keys = []
    has_email = any(bool(r.get("email") and r.get("email") != "-") for r in results)
    has_phone = any(bool(r.get("phone") and r.get("phone") != "-") for r in results)

    for r in results:
        cdata = r.get("custom_data") or {}
        if isinstance(cdata, dict):
            for k in cdata.keys():
                k_clean = str(k).strip()
                if k_clean and k_clean not in custom_keys:
                    custom_keys.append(k_clean)

    # ---------- TABLE HEADER ----------
    headers = [
        "USN", "Student Name", "College", "Course", "Test Title"
    ]
    if has_email:
        headers.append("Email")
    if has_phone:
        headers.append("Phone")
    for ck in custom_keys:
        headers.append(ck)

    headers.extend([
        "Marks Obtained", "Total Marks", "Percentage", "Status",
        "Attempted", "Correct", "Wrong", "Unattempted", "Tab Switch",
        "Time Spent (Each Question)", "Submission Mode", "Section/Topic Analysis",
        "Time Taken", "Submitted At", "Device / OS", "Browser", "IP Address"
    ])
    ws.append(headers)
    table_header_row = ws.max_row

    header_font = Font(bold=True, color="FFFFFF", size=11)
    header_fill = PatternFill(start_color="008037", end_color="008037", fill_type="solid")
    center = Alignment(horizontal="center", vertical="center")
    thin_border = Border(left=Side(style='thin'), right=Side(style='thin'),
                         top=Side(style='thin'), bottom=Side(style='thin'))

    for i, header in enumerate(headers, start=1):
        c = ws.cell(row=ws.max_row, column=i)
        c.font = header_font
        c.fill = header_fill
        c.alignment = center
        c.border = thin_border

    # ---------- TABLE DATA ----------
    for r in results:
        usn = r.get("usn")
        if not usn or usn == "N/A":
            if r.get("student_id"):
                try:
                    student_profile = StudentProfile.objects.filter(id=r["student_id"]).first()
                    usn = student_profile.usn if student_profile else "N/A"
                except Exception:
                    usn = "N/A"
            elif r.get("result_id"):
                try:
                    exam_res = ExamResult.objects.filter(id=r["result_id"]).first()
                    if exam_res:
                        usn = exam_res.candidate_usn or (exam_res.student.usn if exam_res.student else "N/A")
                    else:
                        usn = "N/A"
                except Exception:
                    usn = "N/A"
            else:
                usn = "N/A"

        raw_att = r.get("attempted", 0)
        raw_unatt = r.get("unattempted", 0)
        attempted = int(raw_att) if isinstance(raw_att, (int, float)) or str(raw_att).isdigit() else (raw_att or "-")
        unattempted = int(raw_unatt) if isinstance(raw_unatt, (int, float)) or str(raw_unatt).isdigit() else (raw_unatt or "-")

        row = [
            usn,
            r["student_name"],
            r["college"],
            r["course"],
            r["title"],
        ]
        if has_email:
            row.append(r.get("email") or "-")
        if has_phone:
            row.append(r.get("phone") or "-")
        for ck in custom_keys:
            cdata = r.get("custom_data") or {}
            row.append(cdata.get(ck, "-") if isinstance(cdata, dict) else "-")

        row.extend([
            r["marks_obtained"],
            r["total_marks"],
            r["percentage"] if r["percentage"] is not None else "-",
            r["status"],
            attempted,
            r["correct"],
            r["wrong"],
            unattempted,
            r.get("tab_switch_count", "-"),
            r.get("time_spent_each_question", "-"),
            r.get("submission_mode", "-"),
            r.get("topic_analysis", "-"),
            r["time_taken"],
            r["submitted_at"],
            r.get("device_info", "-"),
            r.get("browser_name", "-"),
            r.get("ip_address", "-"),
        ])
        ws.append(row)

    # ---------- AUTO-FIT COLUMNS ----------
    for i, column_cells in enumerate(ws.columns, start=1):
        max_length = 0
        for cell in column_cells:
            try:
                if cell.value:
                    max_length = max(max_length, len(str(cell.value)))
            except Exception:
                pass
        ws.column_dimensions[get_column_letter(i)].width = min(max(max_length + 3, 12), 40)

    # ---------- ALIGNMENT ----------
    for row in ws.iter_rows(min_row=table_header_row + 1, max_row=ws.max_row):
        for cell in row:
            cell.alignment = Alignment(vertical="center", horizontal="center")
            cell.border = thin_border

    # ---------- FOOTER ----------
    footer_row = ws.max_row + 3
    ws.merge_cells(start_row=footer_row, start_column=1, end_row=footer_row, end_column=len(headers))
    footer = ws[f"A{footer_row}"]
    footer.value = "Atomshaale — Powered by ATOM"
    footer.font = Font(italic=True, color="808080", size=10)
    footer.alignment = Alignment(horizontal="center", vertical="center")

    # ---------- CHARTS SHEET ----------
    if results:
        chart_results = [r for r in results if r.get("taken", True) and r.get("percentage") is not None]
        chart_ws = wb.create_sheet("Charts")
        chart_ws.append(["Student", "Percentage"])
        for r in chart_results:
            chart_ws.append([r["student_name"], r["percentage"]])

        # Bar Chart - Student vs Percentage
        bar = BarChart()
        bar.title = "Student Performance (%)"
        data = Reference(chart_ws, min_col=2, min_row=1, max_row=max(len(chart_results), 1) + 1)
        cats = Reference(chart_ws, min_col=1, min_row=2, max_row=max(len(chart_results), 1) + 1)
        bar.add_data(data, titles_from_data=True)
        bar.set_categories(cats)
        bar.y_axis.title = "Percentage"
        bar.x_axis.title = "Students"
        bar.dataLabels = DataLabelList(showVal=True)
        chart_ws.add_chart(bar, "E2")

        # Pie Chart - Pass vs Fail
        chart_ws["H3"], chart_ws["H4"] = "Pass", "Fail"
        chart_ws["I3"], chart_ws["I4"] = summary.get("pass", 0), summary.get("fail", 0)
        pie = PieChart()
        pie.title = "Pass vs Fail"
        pie.add_data(Reference(chart_ws, min_col=9, min_row=3, max_row=4))
        pie.set_categories(Reference(chart_ws, min_col=8, min_row=3, max_row=4))
        pie.dataLabels = DataLabelList(showPercent=True)
        chart_ws.add_chart(pie, "E20")

    # ---------- EXPORT ----------
    buffer = BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    filename = f"{ttype}_student_performance_{datetime.now():%Y%m%d_%H%M%S}.xlsx"
    response = HttpResponse(
        buffer,
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    response["Content-Disposition"] = f'attachment; filename=\"{filename}\"'
    return response

    #--------------student resume ---------------#

@login_required
@user_passes_test(is_admin)
def admin_student_resume_api(request):
    filters = {}
    if request.user.is_authenticated and request.user.role != 'admin':
        from college.permissions import get_user_college
        user_college = get_user_college(request.user)
        if user_college:
            filters['college_id'] = user_college.id
        else:
            return JsonResponse([], safe=False)
    else:
        colleges = request.GET.getlist('college') or request.GET.get('college')
        if colleges:
            college_ids = []
            if isinstance(colleges, list):
                for val in colleges:
                    college_ids.extend([v.strip() for v in val.split(',') if v.strip()])
            else:
                college_ids = [v.strip() for v in colleges.split(',') if v.strip()]
            if college_ids:
                filters['college_id__in'] = college_ids

    courses = request.GET.getlist('course') or request.GET.get('course')
    if courses:
        course_ids = []
        if isinstance(courses, list):
            for val in courses:
                course_ids.extend([v.strip() for v in val.split(',') if v.strip()])
        else:
            course_ids = [v.strip() for v in courses.split(',') if v.strip()]
        if course_ids:
            filters['course_id__in'] = course_ids

    semesters = request.GET.getlist('semester') or request.GET.get('semester')
    if semesters:
        sem_list = []
        if isinstance(semesters, list):
            for val in semesters:
                sem_list.extend([v.strip() for v in val.split(',') if v.strip()])
        else:
            sem_list = [v.strip() for v in semesters.split(',') if v.strip()]
        if sem_list:
            filters['semester__in'] = sem_list

    years = request.GET.getlist('year') or request.GET.get('year')
    if years:
        year_list = []
        if isinstance(years, list):
            for val in years:
                year_list.extend([v.strip() for v in val.split(',') if v.strip()])
        else:
            year_list = [v.strip() for v in years.split(',') if v.strip()]
        if year_list:
            filters['year__in'] = year_list

    q_term = (request.GET.get('q') or '').strip()

    qs = (
        StudentProfile.objects
        .filter(**filters)
        .filter(resume__isnull=False)
        .exclude(resume='')
        .select_related('user', 'college', 'course')
    )

    if q_term:
        qs = qs.filter(
            Q(usn__icontains=q_term) |
            Q(user__first_name__icontains=q_term) |
            Q(user__last_name__icontains=q_term) |
            Q(user__username__icontains=q_term) |
            Q(user__email__icontains=q_term) |
            Q(college__name__icontains=q_term) |
            Q(course__name__icontains=q_term)
        )

    qs = qs.order_by('usn')

    data = []
    for s in qs:
        # Robust full name
        name = ''
        try:
            if hasattr(s.user, 'get_full_name'):
                name = (s.user.get_full_name() or '').strip()
            if not name:
                first = getattr(s.user, 'first_name', '') or ''
                last = getattr(s.user, 'last_name', '') or ''
                name = (f'{first} {last}').strip() or getattr(s.user, 'username', '')
        except Exception:
            name = getattr(s.user, 'username', '') or '—'

        # Safe URL
        resume_url = ''
        try:
            if s.resume and getattr(s.resume, 'url', None):
                resume_url = s.resume.url
        except Exception:
            resume_url = ''

        data.append({
            'usn': s.usn,
            'name': name,
            'email': getattr(s.user, 'email', '') or '',
            'resume_url': resume_url,
        })

    return JsonResponse(data, safe=False)


@login_required
@user_passes_test(is_admin)
def admin_college_list_api(request):
    if request.user.is_authenticated and request.user.role != 'admin':
        from college.permissions import get_user_college
        user_college = get_user_college(request.user)
        if user_college:
            return JsonResponse([{'id': str(user_college.id), 'name': user_college.name}], safe=False)
    colleges = College.objects.order_by('name').values('id', 'name')
    return JsonResponse(list(colleges), safe=False)


@login_required
@user_passes_test(is_admin)
def admin_course_list_api(request):
    if request.user.is_authenticated and request.user.role != 'admin':
        from college.permissions import get_user_college
        user_college = get_user_college(request.user)
        if user_college:
            courses = Course.objects.filter(college_courses__college=user_college).order_by('name').values('id', 'name')
            return JsonResponse(list(courses), safe=False)
    courses = Course.objects.order_by('name').values('id', 'name')
    return JsonResponse(list(courses), safe=False)


@login_required
@user_passes_test(is_admin)
def admin_student_resume_filters_api(request):
    qs = StudentProfile.objects.all()
    if request.user.is_authenticated and request.user.role != 'admin':
        from college.permissions import get_user_college
        user_college = get_user_college(request.user)
        if user_college:
            qs = qs.filter(college=user_college)
        else:
            qs = qs.none()
    semesters = (
        qs.filter(semester__isnull=False)
        .values_list('semester', flat=True)
        .distinct()
        .order_by('semester')
    )
    years = (
        qs.filter(year__isnull=False)
        .values_list('year', flat=True)
        .distinct()
        .order_by('year')
    )
    return JsonResponse({
        'semesters': list(semesters),
        'years': list(years),
    })


@login_required
@user_passes_test(is_admin)
def admin_student_resume_download_zip(request):
    import zipfile
    import os
    from io import BytesIO
    from django.http import HttpResponse

    filters = {}
    if request.user.is_authenticated and request.user.role != 'admin':
        from college.permissions import get_user_college
        user_college = get_user_college(request.user)
        if user_college:
            filters['college_id'] = user_college.id
        else:
            return HttpResponse("Unauthorized", status=403)
    else:
        colleges = request.GET.getlist('college') or request.GET.get('college')
        if colleges:
            college_ids = []
            if isinstance(colleges, list):
                for val in colleges:
                    college_ids.extend([v.strip() for v in val.split(',') if v.strip()])
            else:
                college_ids = [v.strip() for v in colleges.split(',') if v.strip()]
            if college_ids:
                filters['college_id__in'] = college_ids

    courses = request.GET.getlist('course') or request.GET.get('course')
    if courses:
        course_ids = []
        if isinstance(courses, list):
            for val in courses:
                course_ids.extend([v.strip() for v in val.split(',') if v.strip()])
        else:
            course_ids = [v.strip() for v in courses.split(',') if v.strip()]
        if course_ids:
            filters['course_id__in'] = course_ids

    semesters = request.GET.getlist('semester') or request.GET.get('semester')
    if semesters:
        sem_list = []
        if isinstance(semesters, list):
            for val in semesters:
                sem_list.extend([v.strip() for v in val.split(',') if v.strip()])
        else:
            sem_list = [v.strip() for v in semesters.split(',') if v.strip()]
        if sem_list:
            filters['semester__in'] = sem_list

    years = request.GET.getlist('year') or request.GET.get('year')
    if years:
        year_list = []
        if isinstance(years, list):
            for val in years:
                year_list.extend([v.strip() for v in val.split(',') if v.strip()])
        else:
            year_list = [v.strip() for v in years.split(',') if v.strip()]
        if year_list:
            filters['year__in'] = year_list

    q_term = (request.GET.get('q') or '').strip()
    selected_usns = request.GET.get('usns') # comma-separated list of USNs

    qs = (
        StudentProfile.objects
        .filter(**filters)
        .filter(resume__isnull=False)
        .exclude(resume='')
        .select_related('user')
    )

    if selected_usns:
        usn_list = [u.strip() for u in selected_usns.split(',') if u.strip()]
        if usn_list:
            qs = qs.filter(usn__in=usn_list)

    if q_term and not selected_usns:
        qs = qs.filter(
            Q(usn__icontains=q_term) |
            Q(user__first_name__icontains=q_term) |
            Q(user__last_name__icontains=q_term) |
            Q(user__username__icontains=q_term) |
            Q(user__email__icontains=q_term)
        )

    if not qs.exists():
        return HttpResponse("No resumes found matching the selection.", status=404)

    # Create ZIP in-memory
    zip_buffer = BytesIO()
    with zipfile.ZipFile(zip_buffer, 'w', zipfile.ZIP_DEFLATED) as zip_file:
        for s in qs:
            if s.resume:
                try:
                    file_name = os.path.basename(s.resume.name)
                    first_name = s.user.first_name or ''
                    last_name = s.user.last_name or ''
                    safe_name = f"{s.usn}_{first_name}_{last_name}_{file_name}".replace(' ', '_').replace('/', '_')
                    
                    with s.resume.open('rb') as f:
                        zip_file.writestr(safe_name, f.read())
                except Exception:
                    continue

    zip_buffer.seek(0)
    response = HttpResponse(zip_buffer.getvalue(), content_type='application/zip')
    response['Content-Disposition'] = 'attachment; filename="student_resumes.zip"'
    return response


############################## ADMIN TRAINER VIEWS ##############################

def _collect_staff_auth_meta(user_ids):
    """Gather verification email, password setup, and login telemetry per user."""
    from users.models import UserActivityLog

    info_map = defaultdict(lambda: {
        "email_sent_at": None,
        "email_status": None,
        "password_set_at": None,
        "login_count": 0,
    })
    if not user_ids:
        return info_map

    logs = (
        UserActivityLog.objects
        .filter(user_id__in=user_ids)
        .order_by("created_at")
        .values_list("user_id", "action", "created_at", "status")
    )
    for uid, action_val, created_val, status_val in logs:
        rec = info_map[uid]
        if action_val in ("verification_email_sent", "verification_email_failed"):
            rec["email_sent_at"] = created_val
            rec["email_status"] = "Sent" if status_val == "success" else "Failed"
        elif action_val == "set_password":
            rec["password_set_at"] = created_val
        elif action_val == "login":
            rec["login_count"] += 1
    return info_map


def _serialize_auth_fields(user, info):
    def _fmt(dt):
        if not dt:
            return "-"
        return localtime(dt).strftime("%d %b %Y, %I:%M %p")

    password_is_set = bool(user.is_verified or user.has_usable_password())
    login_count = info["login_count"] if info["login_count"] else (1 if user.last_login else 0)
    if info["email_status"]:
        email_status = info["email_status"]
    elif user.is_verified:
        email_status = "Verified"
    else:
        email_status = "Pending"

    can_resend = bool(not (user.is_verified and user.is_active and password_is_set))
    if password_is_set and user.is_active:
        pw_label = "Password Set (Active)"
    elif password_is_set:
        pw_label = "Password Set (Inactive)"
    else:
        pw_label = "Pending Password Setup"

    return {
        "mobile_number": str(user.mobile_number or "") or "-",
        "email_status": email_status,
        "email_sent_at": _fmt(info["email_sent_at"]),
        "password_set": password_is_set,
        "password_status_label": pw_label,
        "password_set_at": _fmt(info["password_set_at"]) if info["password_set_at"] else ("Verified" if user.is_verified else "-"),
        "is_active": bool(user.is_active),
        "is_verified": bool(user.is_verified),
        "login_count": login_count,
        "last_login": _fmt(user.last_login) if user.last_login else "Never",
        "can_resend_verification": can_resend,
    }


@login_required
@user_passes_test(is_admin)
def admin_trainer_list(request):
    q = request.GET.get("q", "").strip()
    page = int(request.GET.get("page", 1))
    per_page = int(request.GET.get("per_page", 20))

    # Order the queryset to remove UnorderedObjectListWarning
    trainers = (
        TrainerProfile.objects
        .select_related("user")
        .prefetch_related("trainer_skills__domain", "trainer_skills__subdomain")
        .order_by("user__first_name", "user__last_name", "user__email")
    )

    if request.user.is_authenticated and request.user.role != 'admin':
        from college.permissions import get_user_college
        user_college = get_user_college(request.user)
        if user_college:
            trainers = trainers.filter(Q(college=user_college) | Q(college__isnull=True))
        else:
            trainers = trainers.none()

    if q:
        trainers = trainers.filter(
            Q(user__first_name__icontains=q) |
            Q(user__last_name__icontains=q) |
            Q(user__email__icontains=q) |
            Q(skill_summary__icontains=q) |
            Q(trainer_skills__domain__domain_name__icontains=q) |
            Q(trainer_skills__subdomain__subdomain_name__icontains=q)
        ).distinct()

    paginator = Paginator(trainers, per_page)
    page_obj = paginator.get_page(page)
    auth_map = _collect_staff_auth_meta([t.user_id for t in page_obj])

    results = []
    for t in page_obj:
        # build full name safely even if last_name is blank
        first = (t.user.first_name or "").strip()
        last = (t.user.last_name or "").strip()
        full_name = f"{first} {last}".strip() or t.user.username

        # flatten unique domains/subdomains from prefetched trainer_skills
        doms = set()
        subs = set()
        for ts in t.trainer_skills.all():
            if getattr(ts.domain, "domain_name", None):
                doms.add(ts.domain.domain_name)
            if ts.subdomain and getattr(ts.subdomain, "subdomain_name", None):
                subs.add(ts.subdomain.subdomain_name)

        results.append({
            "id": str(t.user_id),  # primary key of TrainerProfile is user_id
            "role": "trainer",
            "name": full_name,
            "email": t.user.email,
            "skill_summary": t.skill_summary,
            "domains": sorted(doms),
            "subdomains": sorted(subs),
            "profile_pdf_url": (t.profile_pdf.url if t.profile_pdf else None),
            **_serialize_auth_fields(t.user, auth_map[t.user_id]),
        })

    return JsonResponse({
        "results": results,
        "page": page_obj.number,
        "num_pages": paginator.num_pages,
        "total": paginator.count,
        "has_next": page_obj.has_next(),
        "has_prev": page_obj.has_previous(),
    })


@login_required
@user_passes_test(is_admin)
@require_GET
def admin_tpo_list(request):
    """Paginated list of TPO accounts with college assignment and auth/password setup telemetry."""
    from tpo.models import TpoProfile

    q = request.GET.get("q", "").strip()
    page = int(request.GET.get("page", 1))
    per_page = int(request.GET.get("per_page", 20))

    tpos = (
        TpoProfile.objects
        .select_related("user", "college")
        .order_by("user__first_name", "user__last_name", "user__email")
    )

    if request.user.is_authenticated and request.user.role != "admin":
        from college.permissions import get_user_college
        user_college = get_user_college(request.user)
        if user_college:
            tpos = tpos.filter(college=user_college)
        else:
            tpos = tpos.none()

    if q:
        tpos = tpos.filter(
            Q(user__first_name__icontains=q) |
            Q(user__last_name__icontains=q) |
            Q(user__email__icontains=q) |
            Q(user__mobile_number__icontains=q) |
            Q(college__name__icontains=q)
        ).distinct()

    paginator = Paginator(tpos, per_page)
    page_obj = paginator.get_page(page)
    auth_map = _collect_staff_auth_meta([tp.user_id for tp in page_obj])

    results = []
    for tp in page_obj:
        first = (tp.user.first_name or "").strip()
        last = (tp.user.last_name or "").strip()
        full_name = f"{first} {last}".strip() or tp.user.username
        results.append({
            "id": str(tp.user_id),
            "role": "tpo",
            "name": full_name,
            "email": tp.user.email,
            "college_name": tp.college.name if tp.college else "Unassigned",
            "college_id": str(tp.college_id) if tp.college_id else "",
            "gender": tp.user.gender or "-",
            **_serialize_auth_fields(tp.user, auth_map[tp.user_id]),
        })

    return JsonResponse({
        "results": results,
        "page": page_obj.number,
        "num_pages": paginator.num_pages,
        "total": paginator.count,
        "has_next": page_obj.has_next(),
        "has_prev": page_obj.has_previous(),
    })


@login_required
@user_passes_test(is_admin)
@require_http_methods(["DELETE"])
def admin_tpo_delete(request, tpo_id):
    from tpo.models import TpoProfile

    tpo = get_object_or_404(TpoProfile.objects.select_related("user", "college"), pk=tpo_id)
    if request.user.role in ("college_admin", "faculty"):
        from college.permissions import get_user_college
        user_college = get_user_college(request.user)
        if not user_college or tpo.college_id != user_college.id:
            return JsonResponse({"status": "error", "message": "Permission denied for this college."}, status=403)
    tpo.user.delete()
    return JsonResponse({"success": True})


@login_required
@user_passes_test(is_admin)
@require_POST
def admin_staff_resend_verification(request):
    """Resend verification / password-setup email for a Trainer or TPO account."""
    from django.contrib.auth import get_user_model
    from tpo.models import TpoProfile
    from users.utils import send_verification_email

    try:
        payload = json.loads(request.body or "{}")
    except json.JSONDecodeError:
        return JsonResponse({"status": "error", "message": "Invalid request payload."}, status=400)

    user_id = str(payload.get("user_id") or "").strip()
    if not user_id:
        return JsonResponse({"status": "error", "message": "User ID is required."}, status=400)

    target_user = get_user_model().objects.filter(id=user_id, role__in=("trainer", "tpo")).first()
    if not target_user:
        return JsonResponse({"status": "error", "message": "Trainer or TPO account not found."}, status=404)

    if request.user.role in ("college_admin", "faculty"):
        from college.permissions import get_user_college
        user_col = get_user_college(request.user)
        if target_user.role == "tpo":
            allowed = bool(user_col and TpoProfile.objects.filter(user=target_user, college=user_col).exists())
        else:
            allowed = bool(user_col and TrainerProfile.objects.filter(user=target_user).filter(Q(college=user_col) | Q(college__isnull=True)).exists()) if hasattr(TrainerProfile, "college") else True
        if not allowed:
            return JsonResponse({"status": "error", "message": "Permission denied for this college."}, status=403)

    if target_user.is_verified and target_user.is_active and target_user.has_usable_password():
        return JsonResponse(
            {"status": "error", "message": f"{target_user.email} has already verified their email and set a password."},
            status=400,
        )

    sent = send_verification_email(request, target_user)
    if sent:
        return JsonResponse({
            "status": "success",
            "message": f"Verification & password setup email sent to {target_user.email}.",
        })
    return JsonResponse({
        "status": "error",
        "message": f"Failed to send verification email to {target_user.email}. Check SMTP settings.",
    }, status=502)
# ---------------------------
# Delete a trainer
# ---------------------------
@login_required
@user_passes_test(is_admin)
@require_http_methods(["DELETE"])
def admin_trainer_delete(request, trainer_id):
    trainer = get_object_or_404(TrainerProfile, pk=trainer_id)
    user = trainer.user
    user.delete()
    return JsonResponse({"success": True})


# ---------------------------
# Download trainer PDF
# ---------------------------
@login_required
@user_passes_test(is_admin)
def admin_trainer_download_profile(request, trainer_id):
    trainer = get_object_or_404(TrainerProfile, pk=trainer_id)
    if not trainer.profile_pdf:
        raise Http404("No profile PDF found")

    response = HttpResponse(trainer.profile_pdf, content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="{trainer.user.full_name}_profile.pdf"'
    return response







# --------------------------- # ADMIN ATTENDANCE VIEWS # --------------------------- #

@login_required
@user_passes_test(is_admin)
def admin_attendance_list(request):
    """
    Returns attendance records + per-student summary.
    Filters: college, course, year, semester, section, date range
    """
    start = request.GET.get("start")
    end = request.GET.get("end")

    qs = AttendanceRecord.objects.select_related(
        "session", "student", "student__user",
        "session__college", "session__course", "session__section"   # OK fixed lowercase
    )

    # Multi-tenant isolation: Scoping for non-superadmin users (college_admin, faculty, etc.)
    if request.user.role != 'admin':
        from college.permissions import get_user_college
        user_college = get_user_college(request.user)
        if user_college:
            from django.db.models import Q
            qs = qs.filter(Q(session__college=user_college) | Q(student__college=user_college))
        else:
            return JsonResponse({
                "records": [],
                "per_student": [],
                "summary": {"total_records": 0, "present": 0, "absent": 0, "attendance_percentage": 0.0},
            })
    else:
        # Apply filters on session/student for platform super admin
        college_raw = request.GET.getlist('college') or request.GET.get('college')
        if college_raw:
            college_ids = []
            if isinstance(college_raw, list):
                for val in college_raw:
                    college_ids.extend([v.strip() for v in val.split(',') if v.strip()])
            else:
                college_ids = [v.strip() for v in college_raw.split(',') if v.strip()]
            if college_ids:
                qs = qs.filter(session__college_id__in=college_ids)

    course_raw = request.GET.getlist('course') or request.GET.get('course')
    if course_raw:
        course_ids = []
        if isinstance(course_raw, list):
            for val in course_raw:
                course_ids.extend([v.strip() for v in val.split(',') if v.strip()])
        else:
            course_ids = [v.strip() for v in course_raw.split(',') if v.strip()]
        if course_ids:
            qs = qs.filter(session__course_id__in=course_ids)

    year_raw = request.GET.getlist('year') or request.GET.get('year')
    if year_raw:
        year_list = []
        if isinstance(year_raw, list):
            for val in year_raw:
                year_list.extend([v.strip() for v in val.split(',') if v.strip()])
        else:
            year_list = [v.strip() for v in year_raw.split(',') if v.strip()]
        if year_list:
            qs = qs.filter(student__year__in=year_list)

    semester_raw = request.GET.getlist('semester') or request.GET.get('semester')
    if semester_raw:
        sem_list = []
        if isinstance(semester_raw, list):
            for val in semester_raw:
                sem_list.extend([v.strip() for v in val.split(',') if v.strip()])
        else:
            sem_list = [v.strip() for v in semester_raw.split(',') if v.strip()]
        if sem_list:
            qs = qs.filter(session__semester__in=sem_list)

    section_raw = request.GET.getlist('section') or request.GET.get('section')
    if section_raw:
        section_ids = []
        if isinstance(section_raw, list):
            for val in section_raw:
                section_ids.extend([v.strip() for v in val.split(',') if v.strip()])
        else:
            section_ids = [v.strip() for v in section_raw.split(',') if v.strip()]
        if section_ids:
            qs = qs.filter(session__section_id__in=section_ids)

    if start:
        qs = qs.filter(session__date__gte=start)
    if end:
        qs = qs.filter(session__date__lte=end)

    records = []
    per_student = {}
    present_count = 0
    absent_count = 0

    for rec in qs:
        student = rec.student
        session = rec.session

        record = {
            "student_usn": student.usn,
            "student_name": f"{student.user.first_name} {student.user.last_name}".strip(),
            "college": session.college.name if session.college else "",
            "course": session.course.name if session.course else "",
            "year": getattr(student, "year", ""),
            "semester": session.semester,
            "section": getattr(session.section, "name", ""),  # OK fixed lowercase
            "date": session.date.strftime("%Y-%m-%d"),
            "slot": session.slot_no,
            "status": rec.status,
        }
        records.append(record)

        if rec.status == "Present":
            present_count += 1
        else:
            absent_count += 1

        sid = student.usn
        if sid not in per_student:
            per_student[sid] = {
                "student_usn": student.usn,
                "student_name": f"{student.user.first_name} {student.user.last_name}".strip(),
                "present": 0,
                "absent": 0,
            }
        if rec.status == "Present":
            per_student[sid]["present"] += 1
        else:
            per_student[sid]["absent"] += 1

    per_student_list = []
    for sid, sdata in per_student.items():
        total = sdata["present"] + sdata["absent"]
        percentage = (sdata["present"] / total * 100.0) if total > 0 else 0.0
        sdata["attendance_percentage"] = round(percentage, 2)
        per_student_list.append(sdata)

    summary = {
        "total_records": len(records),
        "present": present_count,
        "absent": absent_count,
        "attendance_percentage": round((present_count / len(records) * 100.0), 2) if records else 0.0,
    }

    return JsonResponse({
        "records": records,
        "per_student": per_student_list,
        "summary": summary,
    })


def _ordinal_label(value):
    try:
        n = int(value)
    except (TypeError, ValueError):
        return str(value)
    if 11 <= (n % 100) <= 13:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def _format_attendance_date(date_str):
    try:
        dt = datetime.strptime(date_str, "%Y-%m-%d")
        return f"{_ordinal_label(dt.day)} {dt.strftime('%B')}"
    except (TypeError, ValueError):
        return str(date_str)


def _sanitize_sheet_title(raw_title, used_titles):
    cleaned = re.sub(r'[\\/*?:\[\]]', " ", str(raw_title or "Attendance")).strip() or "Attendance"
    candidate = cleaned[:31]
    counter = 2
    while candidate in used_titles:
        suffix = f" ({counter})"
        candidate = f"{cleaned[:31 - len(suffix)]}{suffix}"
        counter += 1
    used_titles.add(candidate)
    return candidate


def _build_attendance_sheet(ws, banner_title, sheet_records, logo_path):
    from openpyxl.drawing.image import Image
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter
    from openpyxl.worksheet.datavalidation import DataValidation

    thin_side = Side(style="thin", color="000000")
    medium_side = Side(style="medium", color="000000")

    banner_green_fill = PatternFill(start_color="008037", end_color="008037", fill_type="solid")
    white_fill = PatternFill(start_color="FFFFFF", end_color="FFFFFF", fill_type="solid")
    present_fill = PatternFill(start_color="C6EFCE", end_color="C6EFCE", fill_type="solid")
    absent_fill = PatternFill(start_color="FFC7CE", end_color="FFC7CE", fill_type="solid")

    banner_font = Font(size=20, bold=True, color="FFFFFF", name="Calibri")
    header_font = Font(size=11, bold=True, color="000000", name="Calibri")
    body_font = Font(size=11, color="000000", name="Calibri")
    present_font = Font(size=11, bold=False, color="006100", name="Calibri")
    absent_font = Font(size=11, bold=False, color="9C0006", name="Calibri")

    center_align = Alignment(horizontal="center", vertical="center")
    left_align = Alignment(horizontal="left", vertical="center")

    # Group distinct (date, slot) columns chronologically
    slots_by_date = defaultdict(set)
    students_set = set()
    status_lookup = {}

    for rec in sheet_records:
        date_str = rec.get("date", "")
        slot_val = rec.get("slot")
        usn = rec.get("student_usn", "")
        name = rec.get("student_name", "")
        status_code = "P" if rec.get("status") == "Present" else "A"

        if date_str and slot_val is not None:
            try:
                slot_num = int(slot_val)
            except (TypeError, ValueError):
                slot_num = slot_val
            slots_by_date[date_str].add(slot_num)
            status_lookup[(usn, name, date_str, slot_num)] = status_code

        students_set.add((usn, name))

    sorted_dates = sorted(slots_by_date.keys())
    date_groups = []
    date_slot_cols = []
    for date_str in sorted_dates:
        slots = sorted(
            slots_by_date[date_str],
            key=lambda s: (0, int(s)) if str(s).isdigit() else (1, str(s)),
        )
        start_col = 4 + len(date_slot_cols)
        for slot_num in slots:
            date_slot_cols.append((date_str, slot_num))
        end_col = 3 + len(date_slot_cols)
        date_groups.append((date_str, slots, start_col, end_col))

    sorted_students = sorted(students_set, key=lambda item: (item[0] or "", item[1] or ""))
    last_col = (3 + len(date_slot_cols)) if date_slot_cols else 6

    # ---------- Row 1: Logo + Green Title Banner ----------
    ws.row_dimensions[1].height = 54
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=2)
    for col in (1, 2):
        cell = ws.cell(row=1, column=col)
        cell.fill = white_fill
        cell.border = Border(
            left=thin_side if col == 1 else None,
            right=thin_side if col == 2 else None,
            top=thin_side,
            bottom=thin_side,
        )

    try:
        img = Image(logo_path)
        img.width, img.height = 140, 46
        ws.add_image(img, "A1")
    except Exception:
        pass

    if last_col > 3:
        ws.merge_cells(start_row=1, start_column=3, end_row=1, end_column=last_col)
    banner_cell = ws.cell(row=1, column=3, value=banner_title)
    banner_cell.font = banner_font
    banner_cell.alignment = center_align
    for col in range(3, last_col + 1):
        c = ws.cell(row=1, column=col)
        c.fill = banner_green_fill
        c.border = Border(
            left=thin_side if col == 3 else None,
            right=thin_side if col == last_col else None,
            top=thin_side,
            bottom=thin_side,
        )

    # ---------- Row 2: Date Headers ----------
    ws.row_dimensions[2].height = 22
    for col in (1, 2, 3):
        c = ws.cell(row=2, column=col, value="")
        c.fill = white_fill
        c.border = Border(
            left=thin_side,
            right=medium_side if col == 3 else thin_side,
            top=thin_side,
            bottom=thin_side,
        )

    for date_str, slots, start_col, end_col in date_groups:
        if end_col > start_col:
            ws.merge_cells(start_row=2, start_column=start_col, end_row=2, end_column=end_col)
        date_cell = ws.cell(row=2, column=start_col, value=_format_attendance_date(date_str))
        date_cell.font = header_font
        date_cell.alignment = center_align
        for col in range(start_col, end_col + 1):
            c = ws.cell(row=2, column=col)
            c.fill = white_fill
            c.border = Border(
                left=medium_side if col == start_col else thin_side,
                right=medium_side if col == end_col else thin_side,
                top=thin_side,
                bottom=thin_side,
            )

    # ---------- Row 3: Column & Session Headers ----------
    ws.row_dimensions[3].height = 22
    fixed_headers = ["Sl.No.", "USN", "Name of the Student"]
    for col, title in enumerate(fixed_headers, start=1):
        c = ws.cell(row=3, column=col, value=title)
        c.font = header_font
        c.fill = white_fill
        c.alignment = center_align
        c.border = Border(
            left=thin_side,
            right=medium_side if col == 3 else thin_side,
            top=thin_side,
            bottom=medium_side,
        )

    group_bounds = {}
    for _, _, start_col, end_col in date_groups:
        for col in range(start_col, end_col + 1):
            group_bounds[col] = (col == start_col, col == end_col)

    for offset, (_, slot_num) in enumerate(date_slot_cols):
        col = 4 + offset
        is_first, is_last = group_bounds.get(col, (False, False))
        c = ws.cell(row=3, column=col, value=f"S{slot_num}")
        c.font = header_font
        c.fill = white_fill
        c.alignment = center_align
        c.border = Border(
            left=medium_side if is_first else thin_side,
            right=medium_side if is_last else thin_side,
            top=thin_side,
            bottom=medium_side,
        )

    # ---------- Row 4+: Student Attendance Matrix ----------
    data_start = 4
    max_usn_len = 12
    max_name_len = 22

    if sorted_students:
        for idx, (usn, name) in enumerate(sorted_students, start=1):
            row_num = data_start + idx - 1
            ws.row_dimensions[row_num].height = 20
            max_usn_len = max(max_usn_len, len(str(usn or "")))
            max_name_len = max(max_name_len, len(str(name or "")))

            c_sno = ws.cell(row=row_num, column=1, value=idx)
            c_sno.font = body_font
            c_sno.alignment = center_align
            c_sno.border = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)

            c_usn = ws.cell(row=row_num, column=2, value=usn)
            c_usn.font = body_font
            c_usn.alignment = center_align
            c_usn.border = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)

            c_name = ws.cell(row=row_num, column=3, value=name)
            c_name.font = body_font
            c_name.alignment = left_align
            c_name.border = Border(left=thin_side, right=medium_side, top=thin_side, bottom=thin_side)

            for offset, (date_str, slot_num) in enumerate(date_slot_cols):
                col = 4 + offset
                is_first, is_last = group_bounds.get(col, (False, False))
                val = status_lookup.get((usn, name, date_str, slot_num), "")
                cell = ws.cell(row=row_num, column=col, value=val)
                cell.alignment = center_align
                cell.border = Border(
                    left=medium_side if is_first else thin_side,
                    right=medium_side if is_last else thin_side,
                    top=thin_side,
                    bottom=thin_side,
                )
                if val == "P":
                    cell.fill = present_fill
                    cell.font = present_font
                elif val == "A":
                    cell.fill = absent_fill
                    cell.font = absent_font
                else:
                    cell.fill = white_fill
                    cell.font = body_font

        last_row = data_start + len(sorted_students) - 1
        if date_slot_cols:
            dv = DataValidation(type="list", formula1='"P,A"', allow_blank=True)
            ws.add_data_validation(dv)
            dv.add(f"D{data_start}:{get_column_letter(last_col)}{last_row}")

            # ---------- Summary Rows: Total, Present, Absent, Percentage ----------
            r_total = last_row + 1
            r_present = last_row + 2
            r_absent = last_row + 3
            r_pct = last_row + 4

            summary_labels = [
                (r_total, "Total"),
                (r_present, "Present"),
                (r_absent, "Absent"),
                (r_pct, "Percentage"),
            ]

            for s_row, label in summary_labels:
                ws.row_dimensions[s_row].height = 20
                top_border = medium_side if s_row == r_total else thin_side
                bottom_border = medium_side if s_row == r_pct else thin_side

                lbl_cell = ws.cell(row=s_row, column=3, value=label)
                lbl_cell.font = header_font
                lbl_cell.fill = white_fill
                lbl_cell.alignment = center_align
                lbl_cell.border = Border(
                    left=medium_side,
                    right=medium_side,
                    top=top_border,
                    bottom=bottom_border,
                )

                for offset in range(len(date_slot_cols)):
                    col = 4 + offset
                    col_letter = get_column_letter(col)
                    is_first, is_last = group_bounds.get(col, (False, False))

                    if s_row == r_total:
                        val = f"={col_letter}{r_present}+{col_letter}{r_absent}"
                    elif s_row == r_present:
                        val = f'=COUNTIF({col_letter}{data_start}:{col_letter}{last_row},"P")'
                    elif s_row == r_absent:
                        val = f'=COUNTIF({col_letter}{data_start}:{col_letter}{last_row},"A")'
                    else:
                        val = f"=IF({col_letter}{r_total}>0,{col_letter}{r_present}/{col_letter}{r_total},0)"

                    s_cell = ws.cell(row=s_row, column=col, value=val)
                    s_cell.font = body_font
                    s_cell.fill = white_fill
                    s_cell.alignment = center_align
                    s_cell.border = Border(
                        left=medium_side if is_first else thin_side,
                        right=medium_side if is_last else thin_side,
                        top=top_border,
                        bottom=bottom_border,
                    )
                    if s_row == r_pct:
                        s_cell.number_format = "0%"
    else:
        ws.row_dimensions[data_start].height = 22
        empty_cell = ws.cell(row=data_start, column=1, value="No attendance records found for the selected filters.")
        empty_cell.font = Font(italic=True, color="64748B", size=11, name="Calibri")
        empty_cell.alignment = center_align
        if last_col > 1:
            ws.merge_cells(start_row=data_start, start_column=1, end_row=data_start, end_column=last_col)

    # ---------- Column Widths ----------
    ws.column_dimensions["A"].width = 8
    ws.column_dimensions["B"].width = min(max(max_usn_len + 3, 16), 24)
    ws.column_dimensions["C"].width = min(max(max_name_len + 4, 24), 40)

    for date_str, slots, start_col, end_col in date_groups:
        date_label_len = len(_format_attendance_date(date_str)) + 2
        per_col_width = max(7, -(-date_label_len // max(len(slots), 1)))
        for col in range(start_col, end_col + 1):
            ws.column_dimensions[get_column_letter(col)].width = per_col_width

    if date_slot_cols:
        ws.freeze_panes = "D4"


def _parse_filter_ids(request, param_name):
    raw_vals = request.GET.getlist(param_name) or request.GET.get(param_name)
    if not raw_vals:
        return []
    items = raw_vals if isinstance(raw_vals, list) else [raw_vals]
    parsed = []
    for val in items:
        for part in str(val).split(","):
            part = part.strip()
            if part and part not in parsed:
                parsed.append(part)
    return parsed


@login_required
@user_passes_test(is_admin)
def admin_attendance_download(request):
    """
    Download attendance Excel file formatted as a session-wise matrix:
    - Row 1: ATOM logo (A1:B1) + Green banner 'Training Attendance - <Course> <Semester>'
    - Row 2: Merged date headers (e.g. '13th October')
    - Row 3: Sl.No., USN, Name of the Student, and S1/S2/S3 session headers
    - Row 4+: P (green) / A (red) attendance cells with dropdown validation
    - Creates a separate worksheet per course (and semester), including selected courses with no records.
    """
    import os
    from django.conf import settings

    # Fetch attendance data using the same filter & tenant-scoping rules
    response = admin_attendance_list(request)
    if response.status_code != 200:
        return response

    data = json.loads(response.content.decode("utf-8"))
    records = data.get("records", [])

    selected_course_ids = [cid for cid in _parse_filter_ids(request, "course") if cid.isdigit()]
    selected_courses = (
        list(Course.objects.filter(id__in=selected_course_ids).order_by("name"))
        if selected_course_ids
        else []
    )

    wb = openpyxl.Workbook()
    logo_path = os.path.join(settings.BASE_DIR, "static", "images", "atomshaalelogo.png")
    used_titles = set()

    if not records and not selected_courses:
        ws = wb.active
        ws.title = _sanitize_sheet_title("Attendance", used_titles)
        _build_attendance_sheet(ws, "Training Attendance", [], logo_path)
    else:
        distinct_colleges = {r.get("college", "") for r in records if r.get("college")}
        multi_college = len(distinct_colleges) > 1

        grouped = defaultdict(list)
        courses_with_records = set()
        for rec in records:
            college_name = rec.get("college", "") if multi_college else ""
            course_name = rec.get("course", "") or "Attendance"
            semester_val = rec.get("semester")
            grouped[(college_name, course_name, semester_val)].append(rec)
            courses_with_records.add(course_name)

        # Ensure every explicitly selected course gets its own sheet even if it has 0 records
        for course_obj in selected_courses:
            if course_obj.name not in courses_with_records:
                grouped[("", course_obj.name, None)] = []

        sorted_groups = sorted(
            grouped.items(),
            key=lambda item: (
                item[0][0] or "",
                item[0][1] or "",
                int(item[0][2]) if str(item[0][2]).isdigit() else 999,
            ),
        )

        for idx, ((college_name, course_name, semester_val), group_records) in enumerate(sorted_groups):
            sem_label = _ordinal_label(semester_val) if semester_val not in (None, "") else ""
            batch_label = f"{course_name} {sem_label}".strip()

            if multi_college and college_name:
                banner_title = f"Training Attendance - {college_name} - {batch_label}"
                raw_tab = f"{college_name[:10]} {batch_label}"
            else:
                banner_title = f"Training Attendance - {batch_label}"
                raw_tab = batch_label

            ws = wb.active if idx == 0 else wb.create_sheet()
            ws.title = _sanitize_sheet_title(raw_tab, used_titles)
            _build_attendance_sheet(ws, banner_title, group_records, logo_path)

    buffer = BytesIO()
    wb.save(buffer)
    buffer.seek(0)

    filename = f"attendance_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
    resp = HttpResponse(
        buffer,
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    resp["Content-Disposition"] = f'attachment; filename="{filename}"'
    return resp

# ---------------------------# Admin Feedback Views # --------------------------- #

def _feedback_queryset(request):
    feedback_qs = SessionTrainerFeedback.objects.select_related(
        "session",
        "session__college",
        "session__course",
        "session__section",
        "trainer",
        "trainer__user",
        "feedback",
        "feedback__student",
        "feedback__student__college",
        "feedback__student__course",
        "feedback__student__section",
    )

    college_ids = request.GET.get("college")
    course_ids = request.GET.get("course")
    years = request.GET.get("year")
    semesters = request.GET.get("semester")
    section_names = request.GET.get("section")
    trainer_ids = request.GET.get("trainer")
    start = parse_date(request.GET.get("start") or "")
    end = parse_date(request.GET.get("end") or "")

    def get_list(param):
        if not param or param == "all":
            return []
        return [p.strip() for p in param.split(",") if p.strip()]

    c_list = get_list(college_ids)
    if request.user.is_authenticated and request.user.role != 'admin':
        from college.permissions import get_user_college
        user_college = get_user_college(request.user)
        if user_college:
            feedback_qs = feedback_qs.filter(session__college=user_college)
        else:
            return feedback_qs.none()
    elif c_list:
        feedback_qs = feedback_qs.filter(session__college_id__in=c_list)

    co_list = get_list(course_ids)
    if co_list:
        feedback_qs = feedback_qs.filter(session__course_id__in=co_list)

    yr_list = get_list(years)
    if yr_list:
        try:
            yr_ints = [int(y) for y in yr_list]
            feedback_qs = feedback_qs.filter(session__year__in=yr_ints)
        except ValueError:
            pass

    sem_list = get_list(semesters)
    if sem_list:
        try:
            sem_ints = [int(s) for s in sem_list]
            feedback_qs = feedback_qs.filter(session__semester__in=sem_ints)
        except ValueError:
            pass

    s_list = get_list(section_names)
    if s_list:
        feedback_qs = feedback_qs.filter(session__section__name__in=s_list)

    t_list = get_list(trainer_ids)
    if t_list:
        feedback_qs = feedback_qs.filter(trainer_id__in=t_list)

    if start:
        feedback_qs = feedback_qs.filter(session__date__gte=start)
    if end:
        feedback_qs = feedback_qs.filter(session__date__lte=end)

    return feedback_qs


def _feedback_rows(feedback_qs):
    grouped = (
        feedback_qs
        .values(
            "session_id",
            "session__college_id",
            "session__college__name",
            "session__course_id",
            "session__course__name",
            "session__year",
            "session__semester",
            "session__section_id",
            "session__section__name",
            "trainer_id",
            "trainer__user__first_name",
            "trainer__user__last_name",
            "session__date",
            "session__slot_no",
        )
        .annotate(feedback_count=Count("id"))
        .order_by("-session__date", "session__slot_no")
    )

    rows = []
    for row in grouped:
        trainer_name = (
            f"{row.get('trainer__user__first_name', '')} "
            f"{row.get('trainer__user__last_name', '')}"
        ).strip()

        rows.append({
            "session_id": str(row.get("session_id") or ""),
            "college": row.get("session__college__name") or "",
            "course": row.get("session__course__name") or "",
            "year": row.get("session__year") or "",
            "semester": row.get("session__semester") or "",
            "section": row.get("session__section__name") or "",
            "trainer": trainer_name or "-",
            "date": row.get("session__date").strftime("%Y-%m-%d") if row.get("session__date") else "",
            "slot": row.get("session__slot_no") or "",
            "feedback_count": row.get("feedback_count") or 0,
            "college_id": str(row.get("session__college_id") or ""),
            "course_id": str(row.get("session__course_id") or ""),
            "section_id": str(row.get("session__section_id") or ""),
            "trainer_id": str(row.get("trainer_id") or ""),
        })

    return rows


def _feedback_summary(feedback_qs):
    return {
        "avg_content_rating": round(
            feedback_qs.aggregate(avg=Avg("feedback__content_rating"))["avg"] or 0,
            2,
        ),
        "avg_satisfaction": round(
            feedback_qs.aggregate(avg=Avg("feedback__satisfaction"))["avg"] or 0,
            2,
        ),
        "avg_trainer_knowledge": round(
            feedback_qs.aggregate(avg=Avg("knowledge_rating"))["avg"] or 0,
            2,
        ),
        "total_feedback": feedback_qs.count(),
    }

@login_required
@user_passes_test(is_admin)
def get_sections(request):
    """Return all available sections for dropdown."""
    try:
        course_id = request.GET.get("course")
        sections = Section.objects.all()
        if course_id:
            sections = sections.filter(sessionschedule__course_id=course_id).distinct()
        data = [{"id": s.name, "name": s.name} for s in sections.order_by("name")]
        if college_id:
            from student.models import StudentProfile
            has_unassigned = StudentProfile.objects.filter(college_id=college_id, section__isnull=True)
            if course_ids:
                has_unassigned = has_unassigned.filter(course_id__in=course_ids)
            if has_unassigned.exists():
                data.append({"id": "None", "name": "No Section / N/A"})
        return JsonResponse(data, safe=False)
    except Exception as e:
        return JsonResponse({"error": str(e)}, status=500)

@login_required
@user_passes_test(is_admin)
def admin_feedback_list(request):
    feedback_qs = _feedback_queryset(request)
    return JsonResponse({
        "rows": _feedback_rows(feedback_qs),
        "summary": _feedback_summary(feedback_qs),
    })


@login_required
@user_passes_test(is_admin)
def admin_feedback_session_detail(request):
    trainer = request.GET.get("trainer")
    date = request.GET.get("date")
    slot = request.GET.get("slot")
    section = request.GET.get("section")
    semester = request.GET.get("semester")
    year = request.GET.get("year")
    course = request.GET.get("course")
    college = request.GET.get("college")

    if not all([trainer, date, slot, section, semester, year, course, college]):
        raise Http404("Missing session filters")

    if request.user.is_authenticated and request.user.role != 'admin':
        from college.permissions import get_user_college
        user_col = get_user_college(request.user)
        if user_col and str(user_col.id) != str(college):
            raise Http404("Unauthorized")

    feedback_qs = (
        SessionTrainerFeedback.objects
        .select_related(
            "session",
            "session__college",
            "session__course",
            "session__section",
            "trainer",
            "trainer__user",
            "feedback",
            "feedback__student",
            "feedback__student__user",
        )
        .filter(
            trainer_id=trainer,
            session__date=parse_date(date) or date,
            session__slot_no=slot,
            session__section_id=section,
            session__semester=semester,
            session__year=year,
            session__course_id=course,
            session__college_id=college,
        )
        .order_by("feedback__student__usn")
    )

    if not feedback_qs.exists():
        raise Http404("No feedback found for this session")

    first = feedback_qs.first()
    students = []
    for fb in feedback_qs:
        student = fb.feedback.student
        students.append({
            "feedback_id": str(fb.id),
            "usn": student.usn,
            "student_name": _student_name(student),
            "student_college": student.college.name if student.college else "",
            "student_course": student.course.name if student.course else "",
            "student_year": student.year,
            "student_semester": student.semester,
            "student_section": student.section.name if student.section else "",
            "trainer_name": fb.trainer.user.get_full_name() if fb.trainer and fb.trainer.user else "-",
            "session_date": fb.session.date,
            "session_slot": fb.session.slot_no,
            "content": fb.feedback.content_rating,
            "clarity": fb.feedback.objectives_clarity,
            "structure": fb.feedback.structure_logic,
            "satisfaction": fb.feedback.satisfaction,
            "engagement": fb.feedback.session_engagement,
            "future_interest": fb.feedback.future_interest,
            "takeaways": fb.feedback.takeaways,
            "pace_rating": fb.pace_rating,
            "knowledge": fb.knowledge_rating,
            "queries": fb.queries_rating,
            "participation": fb.participation,
            "examples": fb.examples,
        })

    context = {
        "session_info": {
            "college": first.session.college.name,
            "course": first.session.course.name,
            "year": first.session.year,
            "semester": first.session.semester,
            "section": first.session.section.name,
            "trainer": first.session.trainer.user.get_full_name() if first.session.trainer and first.session.trainer.user else "-",
            "date": first.session.date,
            "slot": first.session.slot_no,
            "total_feedbacks": feedback_qs.count(),
        },
        "students": students,
        "feedbacks": students,
    }

    return render(request, "admin_feedback_session_detail.html", context)

@login_required
@user_passes_test(is_admin)
def admin_feedback_detail(request, feedback_id):

    feedback = get_object_or_404(
        SessionTrainerFeedback.objects.select_related(
            "feedback",
            "feedback__student",
            "feedback__student__user",
            "feedback__student__college",
            "feedback__student__course",
            "trainer",
            "trainer__user",
            "session"
        ),
        pk=feedback_id
    )

    if request.user.is_authenticated and request.user.role != 'admin':
        from college.permissions import get_user_college
        user_col = get_user_college(request.user)
        if user_col and feedback.session and feedback.session.college_id != user_col.id:
            raise Http404("Unauthorized")

    sf = feedback.feedback
    student = sf.student

    context = {

        "feedback": feedback,

        "student": student,

        "trainer": feedback.trainer,

        "session": feedback.session,
    }

    return render(
        request,
        "admin_feedback_detail.html",
        context
    )

@login_required
@user_passes_test(is_admin)
def admin_feedback_download(request):
    """Download feedback as CSV"""
    dt = localtime().strftime("%Y%m%d_%H%M%S")
    filename = f"feedback_{dt}.csv"

    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    writer = csv.writer(response)

    writer.writerow([
        "Trainer",
        "Student USN",
        "Student Name",
        "College",
        "Course",
        "Year",
        "Semester",
        "Section",
        "Date",
        "Slot",
        "Content Rating",
        "Objectives Clarity",
        "Structure Logic",
        "Satisfaction",
        "Engagement",
        "Future Interest",
        "Takeaways",
        "Pace Rating",
        "Knowledge Rating",
        "Queries Rating",
        "Participation",
        "Examples",
    ])

    for r in _feedback_queryset(request):
        student = r.feedback.student
        session = r.session
        writer.writerow([
            r.trainer.user.get_full_name() if getattr(r.trainer, "user", None) else str(r.trainer),
            student.usn,
            student.user.get_full_name(),
            student.college.name,
            student.course.name if student.course else "",
            student.year,
            student.semester,
            student.section.name if student.section else "",
            session.date.strftime("%Y-%m-%d") if session and session.date else "",
            session.slot_no if session else "",
            r.feedback.content_rating,
            r.feedback.objectives_clarity,
            r.feedback.structure_logic,
            r.feedback.satisfaction,
            r.feedback.session_engagement,
            r.feedback.future_interest,
            r.feedback.takeaways,
            r.pace_rating,
            r.knowledge_rating,
            r.queries_rating,
            r.participation,
            r.examples,
        ])

    return response

# --------------------------- # Admin session management   # --------------------------- #
@require_GET
@login_required
@user_passes_test(is_admin)
def get_colleges(request):
    if request.user.is_authenticated and request.user.role != 'admin':
        from college.permissions import get_user_college
        user_college = get_user_college(request.user)
        if user_college:
            return JsonResponse([{'id': str(user_college.id), 'name': user_college.name}], safe=False)
    colleges = College.objects.values("id", "name")
    return JsonResponse(list(colleges), safe=False)


@require_GET
@login_required
@user_passes_test(is_admin)
def get_courses(request):
    """
    Return available courses (scoped to user's college if tenant, or filtered by requested college).
    """
    try:
        from college.models import Course
        if request.user.role != 'admin':
            from college.permissions import get_user_college
            col = get_user_college(request.user)
            if col:
                courses = Course.objects.filter(college_courses__college=col).distinct().values("id", "name")
            else:
                courses = Course.objects.none()
        else:
            college_id = request.GET.get("college")
            if college_id:
                courses = Course.objects.filter(college_courses__college_id=college_id).distinct().values("id", "name")
            else:
                courses = Course.objects.values("id", "name")
        data = [{"id": c["id"], "name": c["name"]} for c in courses]
        return JsonResponse(data, safe=False)
    except Exception as e:
        return JsonResponse({"error": str(e)}, status=500)


@require_GET
@login_required
@user_passes_test(is_admin)
def get_semester_choices(request):
    """Fetch available semester choices directly from StudentProfile model."""
    try:
        semester_field = StudentProfile._meta.get_field("semester")
        semesters = [{"id": value, "label": label} for value, label in semester_field.choices]
        return JsonResponse(semesters, safe=False)
    except Exception as e:
        return JsonResponse({"error": str(e)}, status=500)


@require_GET
@login_required
@user_passes_test(is_admin)
def get_year_choices(request):
    """Fetch available year choices directly from StudentProfile model."""
    try:
        year_field = StudentProfile._meta.get_field("year")
        years = [{"id": value, "label": label} for value, label in year_field.choices]
        return JsonResponse(years, safe=False)
    except Exception as e:
        return JsonResponse({"error": str(e)}, status=500)


@require_GET
@login_required
@user_passes_test(is_admin)
def get_sections(request):
    """Return available sections for the selected college and course(s)."""
    try:
        college_id = request.GET.get("college")
        if request.user.role != 'admin':
            from college.permissions import get_user_college
            col = get_user_college(request.user)
            if col:
                college_id = str(col.id)
        course_raw = request.GET.get("course", "")
        course_ids = [c.strip() for c in course_raw.split(",") if c.strip()]
        
        sections = Section.objects.all()
        
        if college_id and course_ids:
            from college.models import CollegeCourseSection
            sections = sections.filter(
                college_course_sections__college_course__college_id=college_id,
                college_course_sections__college_course__course_id__in=course_ids
            ).distinct()
        elif college_id:
            from college.models import CollegeCourseSection
            sections = sections.filter(
                college_course_sections__college_course__college_id=college_id
            ).distinct()
        elif course_ids:
            from college.models import CollegeCourseSection
            sections = sections.filter(
                college_course_sections__college_course__course_id__in=course_ids
            ).distinct()
        elif course_raw:
            sections = sections.filter(sessionschedule__course_id=course_raw).distinct()
            
        data = [{"id": s.name, "name": s.name} for s in sections.order_by("name")]
        if college_id:
            from student.models import StudentProfile
            has_unassigned = StudentProfile.objects.filter(college_id=college_id, section__isnull=True)
            if course_ids:
                has_unassigned = has_unassigned.filter(course_id__in=course_ids)
            if has_unassigned.exists():
                data.append({"id": "None", "name": "No Section / N/A"})
        return JsonResponse(data, safe=False)
    except Exception as e:
        return JsonResponse({"error": str(e)}, status=500)

@require_GET
@login_required
@user_passes_test(is_admin)
def get_domains(request):
    qs = Domain.objects.all()
    if request.user.role in ('college_admin', 'faculty'):
        from college.permissions import get_user_college
        user_college = get_user_college(request.user)
        if user_college:
            qs = qs.filter(Q(college=user_college) | Q(college__isnull=True))
        else:
            qs = qs.filter(college__isnull=True)
    else:
        college_id = request.GET.get("college")
        if college_id:
            qs = qs.filter(Q(college_id=college_id) | Q(college__isnull=True))
    domains = qs.values("id", "domain_name")
    return JsonResponse(list(domains), safe=False)


@require_GET
@login_required
@user_passes_test(is_admin)
def get_subdomains(request, domain_id):
    """Return all subdomains for the selected domain."""
    try:
        qs = SubDomain.objects.filter(domain__id=domain_id)
        if request.user.role in ('college_admin', 'faculty'):
            from college.permissions import get_user_college
            user_college = get_user_college(request.user)
            if user_college:
                qs = qs.filter(Q(college=user_college) | Q(college__isnull=True))
            else:
                qs = qs.filter(college__isnull=True)
        else:
            college_id = request.GET.get("college")
            if college_id:
                qs = qs.filter(Q(college_id=college_id) | Q(college__isnull=True))
        subdomains = qs.values("id", "subdomain_name")
        return JsonResponse(list(subdomains), safe=False)
    except SubDomain.DoesNotExist:
        return JsonResponse([], safe=False)
    except Exception as e:
        return JsonResponse({"error": str(e)}, status=500)

@require_GET
@login_required
@user_passes_test(is_admin)
def get_trainers(request):
    """
    Return a list of all trainers for dropdown population.
    Uses 'user_id' as primary key since TrainerProfile has no 'id' field.
    """
    qs = TrainerProfile.objects.all()
    if request.user.is_authenticated and request.user.role != 'admin':
        from college.permissions import get_user_college
        user_college = get_user_college(request.user)
        if user_college:
            qs = qs.filter(Q(college=user_college) | Q(college__isnull=True))
        else:
            qs = qs.none()
    trainers = qs.values("user_id", "user__first_name", "user__last_name")
    data = [
        {
            "id": t["user_id"],
            "name": f"{t['user__first_name']} {t['user__last_name']}"
        }
        for t in trainers
    ]
    return JsonResponse(data, safe=False)


# ------------------- CREATE SESSION -------------------
@require_POST
@login_required
@user_passes_test(is_admin)
def create_session_schedule(request):
    """
    Create a new session schedule entry.
    Handles validation and logs clear error messages for debugging.
    """
    try:
        college_id = request.POST.get("college")
        if request.user.is_authenticated and request.user.role != 'admin':
            from college.permissions import get_user_college
            user_college = get_user_college(request.user)
            if user_college:
                college_id = str(user_college.id)

        form_data = {
            "college_id": college_id,
            "course_id": request.POST.get("course"),
            "section_id": request.POST.get("section"),
            "domain_id": request.POST.get("domain"),
            "subdomain_id": request.POST.get("subdomain"),
            "module_id": request.POST.get("module"),
            "trainer_id": request.POST.get("trainer"),
            "semester": request.POST.get("semester"),
            "year": request.POST.get("year"),
            "date": request.POST.get("date"),       # OK Correct field name
            "slot_no": request.POST.get("slot_no"), # OK Match HTML <select name="slot_no">
        }

        # Clean empty or missing values
        safe_data = {k: v for k, v in form_data.items() if v not in [None, ""]}

        # Validate required fields
        required_fields = ["date", "slot_no", "college_id", "course_id", "section_id", "semester", "year"]
        missing = [f for f in required_fields if f not in safe_data]
        if missing:
            return JsonResponse({
                "success": False,
                "message": f"WARNING Missing required fields: {', '.join(missing)}"
            }, status=400)

        # Validate slot_no 1..10
        try:
            slot_int = int(safe_data["slot_no"])
            if slot_int < 1 or slot_int > 10:
                raise ValueError
            safe_data["slot_no"] = slot_int
        except (TypeError, ValueError):
            return JsonResponse({
                "success": False,
                "message": "Slot must be an integer between 1 and 10."
            }, status=400)

        # OK Create session schedule
        schedule = SessionSchedule.objects.create(**safe_data)

        return JsonResponse({
            "success": True,
            "message": f"OK Session scheduled successfully for {schedule.date} (Slot {schedule.slot_no})."
        })

    except Exception as e:
        print("ERROR Error creating schedule:", e)
        return JsonResponse({
            "success": False,
            "message": f"Error creating schedule: {e}"
        }, status=500)

@require_GET
@login_required
@user_passes_test(is_admin)
def get_modules(request):
    """
    Return a list of modules filtered by domain and subdomain.
    """
    try:
        domain_id = request.GET.get("domain_id")
        subdomain_id = request.GET.get("subdomain_id")
        
        filters = {}
        if domain_id:
            filters["domain_id"] = domain_id
        if subdomain_id:
            filters["subdomain_id"] = subdomain_id
            
        qs = Module.objects.filter(**filters)
        if request.user.role in ('college_admin', 'faculty'):
            from college.permissions import get_user_college
            user_college = get_user_college(request.user)
            if user_college:
                qs = qs.filter(Q(college=user_college) | Q(college__isnull=True))
            else:
                qs = qs.filter(college__isnull=True)
        else:
            college_id = request.GET.get("college")
            if college_id:
                qs = qs.filter(Q(college_id=college_id) | Q(college__isnull=True))
        modules = qs.order_by("module_name")
        data = [{"id": str(m.id), "name": m.module_name} for m in modules]
        return JsonResponse(data, safe=False)
    except Exception as e:
        return JsonResponse({"error": str(e)}, status=500)

@require_POST
@login_required
@user_passes_test(is_admin)
def bulk_create_session_schedule(request):
    """
    Create multiple training session schedules at once.
    """
    try:
        data = json.loads(request.body)
        schedules_data = data.get("schedules", [])
        if not schedules_data:
            return JsonResponse({"success": False, "message": "No schedules provided."}, status=400)
        
        created_schedules = []
        errors = []
        
        with transaction.atomic():
            for index, item in enumerate(schedules_data):
                try:
                    college_id = item.get("college")
                    if request.user.is_authenticated and request.user.role != 'admin':
                        from college.permissions import get_user_college
                        user_college = get_user_college(request.user)
                        if user_college:
                            college_id = str(user_college.id)
                    course_id = item.get("course")
                    section_id = item.get("section")
                    domain_id = item.get("domain")
                    subdomain_id = item.get("subdomain") or None
                    module_id = item.get("module") or None
                    trainer_id = item.get("trainer") or None
                    semester = item.get("semester")
                    year = item.get("year")
                    date = item.get("date")
                    slot_no = item.get("slot_no")
                    
                    if not (college_id and course_id and section_id and semester and year and date and slot_no and domain_id):
                        raise ValidationError(f"Row {index+1}: Missing required fields.")
                    
                    # Convert types
                    try:
                        slot_no = int(slot_no)
                        semester = int(semester)
                        year = int(year)
                    except ValueError:
                        raise ValidationError(f"Row {index+1}: Slot, Semester, and Year must be integers.")

                    if slot_no < 1 or slot_no > 10:
                        raise ValidationError(f"Row {index+1}: Slot must be between 1 and 10.")
                    
                    # Trainer availability conflict check
                    if trainer_id:
                        trainer_conflict = SessionSchedule.objects.filter(
                            date=date, slot_no=slot_no, trainer_id=trainer_id
                        ).exists()
                        if trainer_conflict:
                            tp = TrainerProfile.objects.get(user_id=trainer_id)
                            raise ValidationError(f"Row {index+1}: Trainer {tp.user.get_full_name()} is already scheduled for Slot {slot_no} on {date}.")
                    
                    # Session schedule uniqueness conflict check
                    session_conflict = SessionSchedule.objects.filter(
                        date=date, slot_no=slot_no, section_id=section_id,
                        course_id=course_id, semester=semester, college_id=college_id
                    ).exists()
                    if session_conflict:
                        raise ValidationError(f"Row {index+1}: A session is already scheduled for Slot {slot_no} in this section on {date}.")
                    
                    schedule = SessionSchedule.objects.create(
                        college_id=college_id,
                        course_id=course_id,
                        section_id=section_id,
                        domain_id=domain_id,
                        subdomain_id=subdomain_id,
                        module_id=module_id,
                        trainer_id=trainer_id,
                        semester=semester,
                        year=year,
                        date=date,
                        slot_no=slot_no,
                    )
                    created_schedules.append(schedule)
                except ValidationError as ve:
                    errors.append(str(ve))
                except Exception as ex:
                    errors.append(f"Row {index+1} error: {ex}")
            
            if errors:
                raise ValidationError("; ".join(errors))
                
        return JsonResponse({"success": True, "message": f"OK Successfully scheduled {len(created_schedules)} sessions."})
    except ValidationError as ve:
        return JsonResponse({"success": False, "message": str(ve)}, status=400)
    except Exception as e:
        return JsonResponse({"success": False, "message": f"Server error: {e}"}, status=500)

@require_POST
@login_required
@user_passes_test(is_admin)
def bulk_upload_session_schedule_excel(request):
    """
    Parse uploaded Excel sheet and schedule training sessions.
    """
    excel_file = request.FILES.get("file")
    if not excel_file:
        return JsonResponse({"success": False, "message": "No file uploaded."}, status=400)
    
    try:
        filename = excel_file.name.lower()
        if filename.endswith('.csv'):
            try:
                csv_data = excel_file.read().decode('utf-8-sig').splitlines()
                reader = csv.reader(csv_data)
                rows = list(reader)
            except Exception as e:
                return JsonResponse({"success": False, "message": f"Failed to parse CSV file: {e}"}, status=400)
        else:
            try:
                wb = openpyxl.load_workbook(excel_file, read_only=True)
                sheet = wb.active
                rows = list(sheet.iter_rows(values_only=True))
            except Exception as e:
                return JsonResponse({"success": False, "message": f"Failed to parse Excel file: {e}. If this is a CSV file, please ensure it has a .csv extension."}, status=400)
        
        if len(rows) < 2:
            return JsonResponse({"success": False, "message": "The uploaded file has no data rows."}, status=400)
        
        headers = [str(h).strip().lower() for h in rows[0] if h is not None]
        required_cols = ["date", "slot", "college", "course", "section", "year", "semester", "domain"]
        missing = [c for c in required_cols if c not in headers]
        if missing:
            return JsonResponse({
                "success": False,
                "message": f"Missing required columns in sheet header: {', '.join(missing)}"
            }, status=400)
            
        col_map = {h: i for i, h in enumerate(headers)}
        errors = []
        created_count = 0
        
        with transaction.atomic():
            for row_idx, row in enumerate(rows[1:], start=2):
                if not any(row):  # skip empty lines
                    continue
                
                try:
                    def get_val(col_name, required=True):
                        idx = col_map.get(col_name)
                        if idx is None or idx >= len(row):
                            if required:
                                raise ValidationError(f"Column '{col_name}' is missing.")
                            return None
                        val = row[idx]
                        if val is None or str(val).strip() == "":
                            if required:
                                raise ValidationError(f"Column '{col_name}' is required.")
                            return None
                        return val
                    
                    # Parse Date
                    date_val = get_val("date")
                    import datetime as dt_module
                    if isinstance(date_val, dt_module.datetime):
                        date_parsed = date_val.date()
                    elif isinstance(date_val, dt_module.date):
                        date_parsed = date_val
                    else:
                        date_str = str(date_val).strip()
                        try:
                            date_parsed = datetime.strptime(date_str, "%Y-%m-%d").date()
                        except ValueError:
                            try:
                                date_parsed = datetime.strptime(date_str, "%d-%m-%Y").date()
                            except ValueError:
                                raise ValidationError(f"Invalid date format '{date_str}'. Use YYYY-MM-DD or DD-MM-YYYY.")
                    
                    # Parse Slot
                    slot_val = get_val("slot")
                    try:
                        slot_no = int(slot_val)
                        if slot_no < 1 or slot_no > 10:
                            raise ValueError
                    except ValueError:
                        raise ValidationError(f"Slot must be an integer between 1 and 10 (got '{slot_val}').")
                    
                    # Resolve College
                    college_name = str(get_val("college")).strip()
                    try:
                        college = College.objects.get(name__iexact=college_name)
                    except College.DoesNotExist:
                        raise ValidationError(f"College '{college_name}' not found.")
                    
                    # Resolve Course
                    course_name = str(get_val("course")).strip()
                    try:
                        course = Course.objects.get(name__iexact=course_name)
                    except Course.DoesNotExist:
                        raise ValidationError(f"Course '{course_name}' not found.")
                    
                    # Resolve Section
                    section_name = str(get_val("section")).strip()
                    try:
                        section = Section.objects.get(name__iexact=section_name)
                    except Section.DoesNotExist:
                        raise ValidationError(f"Section '{section_name}' not found.")
                    
                    # Parse Year and Semester
                    try:
                        year = int(get_val("year"))
                    except ValueError:
                        raise ValidationError(f"Year must be an integer.")
                    
                    try:
                        semester = int(get_val("semester"))
                    except ValueError:
                        raise ValidationError(f"Semester must be an integer.")
                    
                    # Resolve Domain
                    domain_name = str(get_val("domain")).strip()
                    try:
                        domain = Domain.objects.get(domain_name__iexact=domain_name)
                    except Domain.DoesNotExist:
                        raise ValidationError(f"Domain '{domain_name}' not found.")
                    
                    # Resolve Subdomain
                    subdomain_name = get_val("subdomain", required=False)
                    subdomain = None
                    if subdomain_name:
                        subdomain_name = str(subdomain_name).strip()
                        try:
                            subdomain = SubDomain.objects.get(subdomain_name__iexact=subdomain_name, domain=domain)
                        except SubDomain.DoesNotExist:
                            raise ValidationError(f"Subdomain '{subdomain_name}' not found under domain '{domain_name}'.")
                    
                    # Resolve Module
                    module_name = get_val("module", required=False)
                    module = None
                    if module_name:
                        module_name = str(module_name).strip()
                        try:
                            m_filters = {"module_name__iexact": module_name, "domain": domain}
                            if subdomain:
                                m_filters["subdomain"] = subdomain
                            module = Module.objects.get(**m_filters)
                        except Module.DoesNotExist:
                            raise ValidationError(f"Module '{module_name}' not found under domain '{domain_name}' and subdomain '{subdomain_name or 'None'}'.")
                    
                    # Resolve Trainer
                    trainer_name = get_val("trainer", required=False)
                    trainer = None
                    if trainer_name:
                        trainer_name = str(trainer_name).strip()
                        parts = trainer_name.split()
                        if len(parts) == 1:
                            t_q = Q(user__first_name__iexact=parts[0]) | Q(user__last_name__iexact=parts[0]) | Q(user__email__iexact=parts[0])
                        else:
                            t_q = Q(user__first_name__iexact=parts[0], user__last_name__iexact=parts[1]) | Q(user__first_name__iexact=trainer_name)
                        try:
                            trainer = TrainerProfile.objects.get(t_q)
                        except TrainerProfile.DoesNotExist:
                            raise ValidationError(f"Trainer '{trainer_name}' not found.")
                        except TrainerProfile.MultipleObjectsReturned:
                            raise ValidationError(f"Multiple trainers match name '{trainer_name}'. Be more specific.")
                    
                    # Unique checks
                    if trainer:
                        trainer_conflict = SessionSchedule.objects.filter(
                            date=date_parsed, slot_no=slot_no, trainer=trainer
                        ).exists()
                        if trainer_conflict:
                            raise ValidationError(f"Trainer '{trainer.user.get_full_name()}' is already scheduled for Slot {slot_no} on {date_parsed}.")
                    
                    session_conflict = SessionSchedule.objects.filter(
                        date=date_parsed, slot_no=slot_no, section=section,
                        course=course, semester=semester, college=college
                    ).exists()
                    if session_conflict:
                        raise ValidationError(f"Slot {slot_no} in section '{section_name}' is already scheduled on {date_parsed}.")
                    
                    SessionSchedule.objects.create(
                        date=date_parsed,
                        slot_no=slot_no,
                        college=college,
                        course=course,
                        section=section,
                        year=year,
                        semester=semester,
                        domain=domain,
                        subdomain=subdomain,
                        module=module,
                        trainer=trainer
                    )
                    created_count += 1
                except ValidationError as ve:
                    errors.append(f"Row {row_idx}: {ve.message}")
                except Exception as ex:
                    errors.append(f"Row {row_idx}: {ex}")
            
            if errors:
                raise ValidationError("; ".join(errors))
                
        return JsonResponse({"success": True, "message": f"OK Successfully imported {created_count} schedules."})
    except ValidationError as ve:
        return JsonResponse({"success": False, "message": str(ve)}, status=400)
    except Exception as e:
        return JsonResponse({"success": False, "message": f"Error parsing Excel: {e}"}, status=500)

@require_GET
@login_required
@user_passes_test(is_admin)
def list_session_schedules(request):
    """
    Returns all session schedules in JSON format for the admin panel.
    """
    try:
        schedules = SessionSchedule.objects.select_related(
            "college", "course", "section", "domain", "subdomain", "trainer", "module"
        ).order_by("-date", "slot_no")

        if request.user.is_authenticated and request.user.role != 'admin':
            from college.permissions import get_user_college
            user_college = get_user_college(request.user)
            if user_college:
                schedules = schedules.filter(college=user_college)
            else:
                schedules = schedules.none()

        data = []
        for s in schedules:
            data.append({
                "id": str(s.id),
                "date": s.date.strftime("%Y-%m-%d"),
                "slot_no": s.slot_no,
                "college": s.college.name if s.college else None,
                "college_id": str(s.college_id) if s.college_id else None,
                "course": s.course.name if s.course else None,
                "course_id": str(s.course_id) if s.course_id else None,
                "section": s.section.name if s.section else None,
                "section_id": s.section.name if s.section else None,
                "domain": s.domain.domain_name if s.domain else None,
                "domain_id": str(s.domain_id) if s.domain_id else None,
                "subdomain": s.subdomain.subdomain_name if s.subdomain else None,
                "subdomain_id": str(s.subdomain_id) if s.subdomain_id else None,
                "module": s.module.module_name if s.module else None,
                "module_id": str(s.module_id) if s.module_id else None,
                "trainer": s.trainer.user.get_full_name() if s.trainer else "Unassigned",
                "trainer_id": str(s.trainer_id) if s.trainer_id else None,
                "semester": s.semester,
                "year": s.year,
                "done": s.done,
                "created_at": s.created_at.strftime("%Y-%m-%d %H:%M"),
            })

        return JsonResponse({"success": True, "schedules": data})

    except Exception as e:
        print("ERROR Error fetching schedules:", e)
        return JsonResponse({
            "success": False,
            "message": f"Error fetching schedules: {e}"
        }, status=500)
    
@require_http_methods(["DELETE"])
@login_required
@user_passes_test(is_admin)
def delete_session_schedule(request, schedule_id):
    """
    Delete a specific session schedule by ID.
    """
    try:
        schedule = SessionSchedule.objects.get(id=schedule_id)
        if request.user.is_authenticated and request.user.role != 'admin':
            from college.permissions import get_user_college
            user_college = get_user_college(request.user)
            if user_college and schedule.college_id != user_college.id:
                return JsonResponse({"success": False, "message": "Unauthorized."}, status=403)
        schedule.delete()
        return JsonResponse({"success": True, "message": "OK Session deleted successfully."})
    except SessionSchedule.DoesNotExist:
        return JsonResponse({"success": False, "message": "Session not found."}, status=404)
    except Exception as e:
        print("ERROR Delete error:", e)
        return JsonResponse({"success": False, "message": str(e)}, status=500)


@require_http_methods(["POST"])
@login_required
@user_passes_test(is_admin)
def update_session_schedule(request, schedule_id):
    """
    Update specific session schedule fields.
    """
    try:
        schedule = SessionSchedule.objects.get(id=schedule_id)
        if request.user.is_authenticated and request.user.role != 'admin':
            from college.permissions import get_user_college
            user_college = get_user_college(request.user)
            if user_college and schedule.college_id != user_college.id:
                return JsonResponse({"success": False, "message": "Unauthorized."}, status=403)

        # Only update provided fields
        updatable_fields = [
            "date", "slot_no", "college_id", "course_id",
            "section_id", "domain_id", "subdomain_id", "module_id", "trainer_id",
            "semester", "year"
        ]

        for field in updatable_fields:
            if field in request.POST:
                val = request.POST[field]
                if field == "slot_no":
                    try:
                        slot_int = int(val)
                        if slot_int < 1 or slot_int > 10:
                            raise ValueError
                        val = slot_int
                    except (TypeError, ValueError):
                        return JsonResponse({"success": False, "message": "Slot must be an integer between 1 and 10."}, status=400)
                setattr(schedule, field, val if val != "" else None)

        schedule.save()

        return JsonResponse({
            "success": True,
            "message": "OK Session updated successfully.",
            "data": model_to_dict(schedule),
        })

    except SessionSchedule.DoesNotExist:
        return JsonResponse({"success": False, "message": "Session not found."}, status=404)
    except Exception as e:
        print("ERROR Update error:", e)
        return JsonResponse({"success": False, "message": str(e)}, status=500)
    

# --- API: Fetch all trainer reports ---

@login_required
@user_passes_test(is_admin)
def admin_trainer_reports_api(request):
    """Return filtered trainer session reports as JSON for admin view."""
    from_date = request.GET.get("from")
    to_date = request.GET.get("to")
    trainer_ids = request.GET.get("trainer")
    college_ids = request.GET.get("college")
    course_ids = request.GET.get("course")
    section_names = request.GET.get("section")
    domain_ids = request.GET.get("domain")
    subdomain_ids = request.GET.get("subdomain")
    years = request.GET.get("year")
    semesters = request.GET.get("semester")
    search_query = request.GET.get("search")

    reports = (
        TrainerSessionReport.objects
        .select_related(
            "trainer__user",
            "college",
            "course",
            "domain",
            "subdomain",
            "section"
        )
    )

    filters = Q()

    if from_date and to_date:
        filters &= Q(date__range=[from_date, to_date])
    elif from_date:
        filters &= Q(date__gte=from_date)
    elif to_date:
        filters &= Q(date__lte=to_date)

    def get_list(param):
        if not param or param == "all":
            return []
        return [p.strip() for p in param.split(",") if p.strip()]

    t_list = get_list(trainer_ids)
    if t_list:
        filters &= Q(trainer__user__id__in=t_list)

    c_list = get_list(college_ids)
    if request.user.is_authenticated and request.user.role != 'admin':
        from college.permissions import get_user_college
        user_college = get_user_college(request.user)
        if user_college:
            filters &= Q(college=user_college)
        else:
            filters &= Q(pk__isnull=True)
    elif c_list:
        filters &= Q(college__id__in=c_list)

    co_list = get_list(course_ids)
    if co_list:
        filters &= Q(course__id__in=co_list)

    s_list = get_list(section_names)
    if s_list:
        filters &= Q(section__name__in=s_list)

    d_list = get_list(domain_ids)
    if d_list:
        filters &= Q(domain__id__in=d_list)

    sub_list = get_list(subdomain_ids)
    if sub_list:
        filters &= Q(subdomain__id__in=sub_list)

    yr_list = get_list(years)
    if yr_list:
        try:
            yr_ints = [int(y) for y in yr_list]
            filters &= Q(year__in=yr_ints)
        except ValueError:
            pass

    sem_list = get_list(semesters)
    if sem_list:
        try:
            sem_ints = [int(s) for s in sem_list]
            filters &= Q(semester__in=sem_ints)
        except ValueError:
            pass

    if search_query:
        search_query = search_query.strip()
        filters &= (
            Q(trainer__user__first_name__icontains=search_query) |
            Q(trainer__user__last_name__icontains=search_query) |
            Q(college__name__icontains=search_query) |
            Q(course__name__icontains=search_query) |
            Q(domain__domain_name__icontains=search_query) |
            Q(subdomain__subdomain_name__icontains=search_query) |
            Q(module__icontains=search_query) |
            Q(summary__icontains=search_query) |
            Q(best_performer__icontains=search_query)
        )

    reports = reports.filter(filters).order_by("-date", "trainer__user__first_name")

    data = []
    for report in reports:
        try:
            trainer_name = report.trainer.user.get_full_name()
        except AttributeError:
            trainer_name = f"{report.trainer.user.first_name} {report.trainer.user.last_name}".strip()

        data.append({
            "id": report.id,
            "date": report.date.strftime("%Y-%m-%d"),
            "trainer": trainer_name or "Unknown Trainer",
            "college": report.college.name if report.college else "-",
            "course": report.course.name if report.course else "-",
            "year": report.year,
            "semester": report.semester,
            "section": report.section.name if report.section else "-",
            "domain": report.domain.domain_name if report.domain else "-",
            "subdomain": report.subdomain.subdomain_name if report.subdomain else "-",
            "module": report.module,
            "total_students": report.total_students,
            "present_students": report.present_students,
            "absent_students": report.absent_students,
            "exercises_solved": report.exercises_solved,
            "materials_shared": report.materials_shared,
            "assignments_given": report.assignments_given,
            "best_performer": report.best_performer or "-",
            "summary": report.summary,
            "submitted_at": report.submitted_at.strftime("%Y-%m-%d %H:%M"),
        })
    
    return JsonResponse({"reports": data})

@login_required
@user_passes_test(is_admin)
def export_trainer_reports_excel(request):
    """Export filtered or selected trainer reports to Excel."""
    from_date = request.GET.get("from")
    to_date = request.GET.get("to")
    trainer_ids = request.GET.get("trainer")
    college_ids = request.GET.get("college")
    course_ids = request.GET.get("course")
    section_names = request.GET.get("section")
    domain_ids = request.GET.get("domain")
    subdomain_ids = request.GET.get("subdomain")
    years = request.GET.get("year")
    semesters = request.GET.get("semester")
    search_query = request.GET.get("search")
    report_ids_str = request.GET.get("report_ids")

    reports = TrainerSessionReport.objects.select_related(
        "trainer__user", "college", "course", "domain", "subdomain", "section"
    )

    filters = Q()

    if report_ids_str:
        r_ids = [r.strip() for r in report_ids_str.split(",") if r.strip()]
        filters &= Q(id__in=r_ids)
    else:
        if from_date and to_date:
            filters &= Q(date__range=[from_date, to_date])
        elif from_date:
            filters &= Q(date__gte=from_date)
        elif to_date:
            filters &= Q(date__lte=to_date)

        def get_list(param):
            if not param or param == "all":
                return []
            return [p.strip() for p in param.split(",") if p.strip()]

        t_list = get_list(trainer_ids)
        if t_list:
            filters &= Q(trainer__user__id__in=t_list)

        c_list = get_list(college_ids)
        if request.user.is_authenticated and request.user.role != 'admin':
            from college.permissions import get_user_college
            user_college = get_user_college(request.user)
            if user_college:
                filters &= Q(college=user_college)
            else:
                filters &= Q(pk__isnull=True)
        elif c_list:
            filters &= Q(college__id__in=c_list)

        co_list = get_list(course_ids)
        if co_list:
            filters &= Q(course__id__in=co_list)

        s_list = get_list(section_names)
        if s_list:
            filters &= Q(section__name__in=s_list)

        d_list = get_list(domain_ids)
        if d_list:
            filters &= Q(domain__id__in=d_list)

        sub_list = get_list(subdomain_ids)
        if sub_list:
            filters &= Q(subdomain__id__in=sub_list)

        yr_list = get_list(years)
        if yr_list:
            try:
                yr_ints = [int(y) for y in yr_list]
                filters &= Q(year__in=yr_ints)
            except ValueError:
                pass

        sem_list = get_list(semesters)
        if sem_list:
            try:
                sem_ints = [int(s) for s in sem_list]
                filters &= Q(semester__in=sem_ints)
            except ValueError:
                pass

        if search_query:
            search_query = search_query.strip()
            filters &= (
                Q(trainer__user__first_name__icontains=search_query) |
                Q(trainer__user__last_name__icontains=search_query) |
                Q(college__name__icontains=search_query) |
                Q(course__name__icontains=search_query) |
                Q(domain__domain_name__icontains=search_query) |
                Q(subdomain__subdomain_name__icontains=search_query) |
                Q(module__icontains=search_query) |
                Q(summary__icontains=search_query) |
                Q(best_performer__icontains=search_query)
            )

    reports = reports.filter(filters).order_by("-date", "trainer__user__first_name")

    # ------------------ Excel setup ------------------
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Trainer Reports"

    headers = [
        "Date", "Trainer", "College", "Course", "Year", "Semester", "Section",
        "Domain", "Subdomain", "Module", "Total Students", "Present", "Absent",
        "Exercises Solved", "Notes Shared", "Assignments Given", "Best Performer",
        "Summary", "Submitted At"
    ]
    ws.append(headers)
    table_header_row = ws.max_row

    for r in reports:
        trainer_name = (
            r.trainer.user.get_full_name()
            if hasattr(r.trainer.user, "get_full_name")
            else f"{r.trainer.user.first_name} {r.trainer.user.last_name}"
        )
        ws.append([
            r.date.strftime("%Y-%m-%d"),
            trainer_name,
            r.college.name if r.college else "",
            r.course.name if r.course else "",
            r.year,
            r.semester,
            r.section.name if r.section else "",
            r.domain.domain_name if r.domain else "",
            r.subdomain.subdomain_name if r.subdomain else "",
            r.module,
            r.total_students,
            r.present_students,
            r.absent_students,
            r.exercises_solved,
            r.materials_shared,
            r.assignments_given,
            r.best_performer or "",
            r.summary,
            r.submitted_at.strftime("%Y-%m-%d %H:%M"),
        ])

    for col in ws.columns:
        max_length = max(len(str(cell.value)) if cell.value else 0 for cell in col)
        ws.column_dimensions[get_column_letter(col[0].column)].width = max_length + 2

    response = HttpResponse(
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    filename = f"trainer_reports_{from_date or 'all'}_to_{to_date or 'all'}.xlsx"
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    wb.save(response)
    return response



@login_required
@user_passes_test(is_admin)
@require_GET
def trainer_list_api(request):
    """Return all trainers for admin dropdown."""
    trainers = TrainerProfile.objects.select_related("user").all()
    data = [
        {"id": t.user.id, "name": t.user.get_full_name()}
        for t in trainers
    ]
    return JsonResponse({"trainers": data})


@login_required
@user_passes_test(is_admin)
def admin_edit_student(request, student_id):
    student_profile = get_object_or_404(StudentProfile, id=student_id)
    user = student_profile.user
    
    if request.method == 'POST':
        form = StudentEditForm(request.POST, instance=user, student_profile=student_profile)
        if form.is_valid():
            form.save()
            messages.success(request, "Student details updated successfully.")
            next_url = request.POST.get('next') or request.GET.get('next')
            if next_url:
                return redirect(next_url)
            return redirect('college_student_page', college_id=student_profile.college.id)
    else:
        form = StudentEditForm(instance=user, student_profile=student_profile)
        
    return render(request, 'admin_edit_student.html', {
        'form': form,
        'student': student_profile,
        'next_url': request.POST.get('next') or request.GET.get('next') or request.META.get('HTTP_REFERER', '')
    })


def delete_student_user_permanently(user):
    """Permanently delete a student's User record, clearing unmanaged compiler job FKs first."""
    from django.db import connection, transaction

    with transaction.atomic():
        raw_ids = list(
            StudentProfile.objects.filter(user=user).values_list("id", flat=True)
        )
        if raw_ids and "lms_compiler_compilerjob" in connection.introspection.table_names():
            if connection.vendor == "postgresql":
                params = [str(pid) for pid in raw_ids]
                placeholders = ", ".join(["%s::uuid"] * len(params))
            else:
                params = []
                for pid in raw_ids:
                    params.append(str(pid))
                    if hasattr(pid, "hex"):
                        params.append(pid.hex)
                placeholders = ", ".join(["%s"] * len(params))
            with connection.cursor() as cursor:
                cursor.execute(
                    f"DELETE FROM lms_compiler_compilerjob WHERE student_id IN ({placeholders})",
                    params,
                )
        user.delete()


@login_required
@user_passes_test(is_admin)
@require_POST
def admin_delete_student(request, student_id):
    student_profile = get_object_or_404(StudentProfile, id=student_id)
    user = student_profile.user
    name = user.get_full_name()
    delete_student_user_permanently(user)
    messages.success(request, f"Student {name} has been deleted.")
    
    next_url = request.POST.get('next') or request.GET.get('next') or request.META.get('HTTP_REFERER')
    if next_url:
        return redirect(next_url)
    return redirect('admin_college')





@login_required
@user_passes_test(is_admin)
@require_POST
def admin_resend_student_email(request, student_id):
    from users.utils import send_verification_email
    student_profile = get_object_or_404(StudentProfile.objects.select_related('user'), id=student_id)
    user = student_profile.user
    success = send_verification_email(request, user)
    if success:
        messages.success(request, f"Verification email sent successfully to {user.email}.")
    else:
        messages.error(request, f"Failed to send verification email to {user.email}. Please check SMTP configuration and server logs.")

    next_url = request.POST.get('next') or request.GET.get('next') or request.META.get('HTTP_REFERER')
    if next_url:
        return redirect(next_url)
    return redirect('admin_college')


@login_required
@user_passes_test(is_admin)
def admin_get_student_verification_link(request, student_id):
    from django.contrib.auth.tokens import default_token_generator
    from django.utils.http import urlsafe_base64_encode
    from django.utils.encoding import force_bytes

    student_profile = get_object_or_404(StudentProfile.objects.select_related('user'), id=student_id)
    user = student_profile.user

    uidb64 = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)
    verify_url = request.build_absolute_uri(
        reverse('email_verify', kwargs={'uidb64': uidb64, 'token': token})
    )

    return JsonResponse({
        'status': 'success',
        'email': user.email,
        'student_name': user.get_full_name() or user.first_name or user.email,
        'verify_url': verify_url,
        'is_verified': user.is_verified,
        'is_password_set': user.is_password_set,
    })





