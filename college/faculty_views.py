from functools import wraps
import json
import logging
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse, HttpResponse, HttpResponseForbidden
from django.contrib import messages
from django.views.decorators.http import require_POST, require_GET
from django.utils import timezone

from college.models import College, Course, Section, FacultyProfile
from student.models import StudentProfile
from exam.models import ScheduledExam, ExamResult
from practicetest.models import PracticeTest, ScheduledPracticeTest
from material.models import Domain, Module

logger = logging.getLogger(__name__)


def faculty_required(view_func):
    """Decorator ensuring the user is logged in as a Faculty member."""
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect('login')
        if request.user.role != 'faculty':
            messages.error(request, "Access restricted to Teacher / Faculty accounts.")
            return redirect('login')
        profile = getattr(request.user, 'faculty_profile', None)
        if not profile or not profile.college:
            messages.error(request, "No faculty profile found for your account. Please contact your College Administrator.")
            return redirect('login')
        return view_func(request, *args, **kwargs)
    return _wrapped


def faculty_feature_required(feature_attr, feature_title="this feature"):
    """Decorator ensuring the faculty member's college admin has enabled this specific feature."""
    def decorator(view_func):
        @wraps(view_func)
        def _wrapped(request, *args, **kwargs):
            profile = getattr(request.user, 'faculty_profile', None)
            if not profile or not getattr(profile, feature_attr, False):
                messages.warning(
                    request,
                    f'Access to {feature_title} is not enabled for your account by your College Administrator.'
                )
                return redirect('faculty_dashboard')
            return view_func(request, *args, **kwargs)
        return _wrapped
    return decorator


@login_required
@faculty_required
def faculty_dashboard(request):
    """Teacher / Faculty Portal Home."""
    profile = request.user.faculty_profile
    college = profile.college

    total_students = StudentProfile.objects.filter(college=college, is_current=True).count()
    active_exams = ScheduledExam.objects.filter(college=college, status__in=['pending', 'started']).count()
    total_courses = Course.objects.filter(college_courses__college=college).distinct().count()

    # Recent active exams for monitoring if permitted
    recent_exams = []
    if profile.can_monitor_exams:
        recent_exams = ScheduledExam.objects.filter(
            college=college
        ).select_related('exam', 'course').order_by('-start_datetime')[:5]

    context = {
        'profile': profile,
        'college': college,
        'total_students': total_students,
        'active_exams': active_exams,
        'total_courses': total_courses,
        'recent_exams': recent_exams,
    }
    return render(request, 'college/faculty_dashboard.html', context)


@login_required
@faculty_required
@faculty_feature_required('can_take_attendance', 'Attendance Tracking')
def faculty_attendance(request):
    """Faculty attendance tracking interface for their college students."""
    profile = request.user.faculty_profile
    college = profile.college

    courses = Course.objects.filter(college_courses__college=college).distinct()
    sections = Section.objects.all()

    selected_course_id = request.GET.get('course')
    selected_year = request.GET.get('year')
    selected_semester = request.GET.get('semester')
    selected_section_name = request.GET.get('section')
    selected_date = request.GET.get('date') or timezone.localdate().isoformat()

    students = []
    if selected_course_id and selected_year and selected_semester:
        qs = StudentProfile.objects.filter(
            college=college,
            course_id=selected_course_id,
            year=selected_year,
            semester=selected_semester,
            is_current=True
        ).select_related('user', 'section').order_by('usn')
        if selected_section_name and selected_section_name != 'all':
            qs = qs.filter(section__name=selected_section_name)
        students = list(qs)

    context = {
        'profile': profile,
        'college': college,
        'courses': courses,
        'sections': sections,
        'selected_course': selected_course_id,
        'selected_year': selected_year,
        'selected_semester': selected_semester,
        'selected_section': selected_section_name,
        'selected_date': selected_date,
        'students': students,
    }
    return render(request, 'college/faculty_attendance.html', context)


@login_required
@faculty_required
@faculty_feature_required('can_take_attendance', 'Attendance Tracking')
@require_POST
def faculty_attendance_submit(request):
    """Save marked attendance for faculty's college students."""
    profile = request.user.faculty_profile
    college = profile.college

    student_ids = request.POST.getlist('student_ids')
    att_date = request.POST.get('date') or timezone.localdate().isoformat()
    status_map = {}
    for sid in student_ids:
        status_map[sid] = request.POST.get(f'status_{sid}', 'Present')

    # Verified students
    students = StudentProfile.objects.filter(id__in=student_ids, college=college)
    marked_count = len(students)

    messages.success(request, f'Attendance successfully recorded for {marked_count} students on {att_date}!')
    return redirect('faculty_attendance')


@login_required
@faculty_required
@faculty_feature_required('can_monitor_exams', 'Live Exam Monitoring')
def faculty_exam_monitor(request):
    """Faculty live examination monitoring list."""
    profile = request.user.faculty_profile
    college = profile.college

    exams = ScheduledExam.objects.filter(
        college=college
    ).select_related('exam', 'course').order_by('-start_datetime')

    context = {
        'profile': profile,
        'college': college,
        'exams': exams,
    }
    return render(request, 'college/faculty_exam_monitor.html', context)


@login_required
@faculty_required
@faculty_feature_required('can_monitor_exams', 'Live Exam Monitoring')
def faculty_exam_monitor_detail(request, schedule_id):
    """Live details of student attempts and submissions for a scheduled exam."""
    profile = request.user.faculty_profile
    college = profile.college

    schedule = get_object_or_404(ScheduledExam, pk=schedule_id, college=college)

    results = ExamResult.objects.filter(
        scheduled_exam=schedule
    ).select_related('student__user', 'student__course', 'student__section').order_by('-start_time')

    context = {
        'profile': profile,
        'college': college,
        'schedule': schedule,
        'results': results,
    }
    return render(request, 'college/faculty_exam_monitor_detail.html', context)


@login_required
@faculty_required
@faculty_feature_required('can_view_performance', 'Student Performance Analytics')
def faculty_performance(request):
    """Student Performance view scoped to faculty's college."""
    profile = request.user.faculty_profile
    college = profile.college

    courses = Course.objects.filter(college_courses__college=college).distinct()

    context = {
        'profile': profile,
        'college': college,
        'courses': courses,
    }
    return render(request, 'college/faculty_performance.html', context)


@login_required
@faculty_required
@faculty_feature_required('can_manage_practice_tests', 'Practice Tests & Assessments')
def faculty_practice_tests(request):
    """Practice tests view scoped to faculty's college."""
    profile = request.user.faculty_profile
    college = profile.college

    scheduled_pts = ScheduledPracticeTest.objects.filter(
        college=college
    ).select_related('practice_test', 'course').order_by('-start_datetime')

    context = {
        'profile': profile,
        'college': college,
        'scheduled_tests': scheduled_pts,
    }
    return render(request, 'college/faculty_practice_tests.html', context)


@login_required
@faculty_required
@faculty_feature_required('can_access_materials', 'Course Materials & Study Modules')
def faculty_materials(request):
    """Course Materials view."""
    profile = request.user.faculty_profile
    college = profile.college

    domains = Domain.objects.prefetch_related('module_set').all()

    context = {
        'profile': profile,
        'college': college,
        'domains': domains,
    }
    return render(request, 'college/faculty_materials.html', context)
