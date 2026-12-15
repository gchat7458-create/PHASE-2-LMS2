import io
import json
import logging
import openpyxl

logger = logging.getLogger(__name__)
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse, HttpResponse
from django.contrib import messages
from django.views.decorators.http import require_POST, require_GET
from django.core.paginator import Paginator
from django.db.models import Q

from college.permissions import college_admin_required, get_user_college
from college.models import College, Course, Section, CollegeFeatureAccess, StudentGroupAccess, FacultyProfile
from student.models import StudentProfile
from trainer.models import TrainerProfile
from tpo.models import TpoProfile
from users.models import User
from .college_admin_forms import (
    CollegeScopedStudentForm,
    CollegeScopedBulkUploadForm,
    CollegeScopedTrainerForm,
    CollegeScopedTpoForm,
    CollegeScopedFacultyForm
)


def _coerce_bool(val):
    if isinstance(val, bool):
        return val
    if isinstance(val, str):
        return val.lower() in ('true', '1', 'on', 'yes')
    return bool(val)


@login_required
@college_admin_required
def college_admin_dashboard(request):
    """
    Dedicated Dashboard for College Administrators.
    Restricted strictly to the data of their own college.
    """
    college = get_user_college(request.user)

    # If super admin is viewing, allow them to view or select a college
    if not college and request.user.role == 'admin':
        college_id = request.GET.get('college_id')
        if college_id:
            college = get_object_or_404(College, pk=college_id)
        else:
            college = College.objects.first()

    if not college:
        messages.error(request, "No college profile is assigned to your account. Please contact support.")
        return redirect('login')

    features = CollegeFeatureAccess.get_for_college(college)

    # Initialize forms
    student_form = CollegeScopedStudentForm(college=college)
    bulk_form = CollegeScopedBulkUploadForm()
    trainer_form = CollegeScopedFacultyForm()
    faculty_form = CollegeScopedFacultyForm()
    tpo_form = CollegeScopedTpoForm()

    # Handle Form Submissions
    if request.method == 'POST':
        action = request.POST.get('action')

        if action == 'add_student':
            student_form = CollegeScopedStudentForm(request.POST, college=college)
            if student_form.is_valid():
                _, email_sent = student_form.save(request)
                if email_sent is True:
                    messages.success(request, "Student account created! Verification email has been sent.")
                else:
                    messages.success(request, "Student account successfully created!")
                return redirect('college_admin_dashboard')
            else:
<<<<<<< HEAD
                for field, errors in student_form.errors.items():
                    for error in errors:
                        if field == '__all__':
                            messages.error(request, str(error))
                        else:
                            messages.error(request, f"{field}: {error}")
=======
                messages.error(request, "Please correct the errors in the student registration form.")
>>>>>>> origin/my-lms-contribution

        elif action == 'bulk_students':
            bulk_form = CollegeScopedBulkUploadForm(request.POST, request.FILES)
            if bulk_form.is_valid():
                created, failed = bulk_form.process(request, college)
                if created:
                    messages.success(request, f"Successfully imported {len(created)} students.")
                if failed:
                    for err in failed[:5]:
                        messages.warning(request, f"Row {err['row']} ({err['email']}): {err['error']}")
                    if len(failed) > 5:
                        messages.warning(request, f"...and {len(failed) - 5} more rows had errors.")
                return redirect('college_admin_dashboard')

        elif action in ('add_faculty', 'add_trainer'):
            faculty_form = CollegeScopedFacultyForm(request.POST)
            if faculty_form.is_valid():
                faculty_form.save(college)
                messages.success(request, "Teacher / Faculty member added successfully with assigned feature permissions!")
                return redirect('college_admin_dashboard')
            else:
                messages.error(request, "Please correct the errors in the teacher registration form.")

        elif action == 'update_faculty_permissions':
            user_id = request.POST.get('user_id')
            profile_obj = get_object_or_404(FacultyProfile, user__id=user_id, college=college)
            profile_obj.can_take_attendance = _coerce_bool(request.POST.get('can_take_attendance'))
            profile_obj.can_monitor_exams = _coerce_bool(request.POST.get('can_monitor_exams'))
            profile_obj.can_view_performance = _coerce_bool(request.POST.get('can_view_performance'))
            profile_obj.can_manage_practice_tests = _coerce_bool(request.POST.get('can_manage_practice_tests'))
            profile_obj.can_access_materials = _coerce_bool(request.POST.get('can_access_materials'))
            if 'department' in request.POST:
                profile_obj.department = request.POST.get('department', '').strip()
            if 'designation' in request.POST:
                profile_obj.designation = request.POST.get('designation', '').strip()
            profile_obj.save()
            messages.success(request, f"Permissions updated for {profile_obj.user.first_name or profile_obj.user.email}!")
            return redirect('college_admin_dashboard')

        elif action == 'add_tpo':
            tpo_form = CollegeScopedTpoForm(request.POST)
            if tpo_form.is_valid():
                tpo_form.save(college)
                messages.success(request, "Training & Placement Officer (TPO) created successfully!")
                return redirect('college_admin_dashboard')
            else:
                messages.error(request, "Please correct the errors in the TPO creation form.")

    # Search & Filter Students
    student_search = request.GET.get('q', '').strip()
    selected_course = request.GET.get('course', '')
    selected_year = request.GET.get('year', '')

    student_qs = StudentProfile.objects.filter(college=college, is_current=True).select_related('user', 'course', 'section')
    if student_search:
        student_qs = student_qs.filter(
            Q(usn__icontains=student_search) |
            Q(user__first_name__icontains=student_search) |
            Q(user__email__icontains=student_search)
        )
    if selected_course:
        student_qs = student_qs.filter(course_id=selected_course)
    if selected_year:
        student_qs = student_qs.filter(year=selected_year)

    student_qs = student_qs.order_by('-created_at')
    paginator = Paginator(student_qs, 25)
    page_obj = paginator.get_page(request.GET.get('page'))

    # Faculty & TPO lists
    faculty_members = FacultyProfile.objects.filter(college=college).select_related('user').order_by('-created_at')
    trainers = faculty_members
    tpos = TpoProfile.objects.filter(college=college).select_related('user')
    college_courses = Course.objects.filter(college_courses__college=college).distinct()

    context = {
        'college': college,
        'features': features,
        'college_features': features,
        'student_form': student_form,
        'bulk_form': bulk_form,
        'trainer_form': faculty_form,
        'faculty_form': faculty_form,
        'tpo_form': tpo_form,
        'students_page': page_obj,
        'total_students': StudentProfile.objects.filter(college=college, is_current=True).count(),
        'faculty_members': faculty_members,
        'total_faculty': faculty_members.count(),
        'trainers': trainers,
        'total_trainers': faculty_members.count(),
        'tpos': tpos,
        'total_tpos': tpos.count(),
        'courses': college_courses,
        'all_courses': Course.objects.all(),
        'sections': Section.objects.all(),
        'student_search': student_search,
        'selected_course': selected_course,
        'selected_year': selected_year,
    }
    return render(request, 'college/college_admin_dashboard.html', context)


@login_required
@college_admin_required
def download_student_template(request):
    """Generates an Excel template for bulk student registration."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Student Upload Template"

<<<<<<< HEAD
    from datetime import date

    headers = ["first_name", "email", "usn", "course", "section", "semester", "year", "year_of_passing", "gender", "mobile_number"]
    ws.append(headers)

    sample_row = ["John Doe", "john.doe@example.com", "1RV21CS001", "B.TECH CSE", "A", 3, 2, date.today().year, "Male", "9876543210"]
=======
    headers = ["first_name", "email", "usn", "course", "section", "semester", "year", "gender", "mobile_number"]
    ws.append(headers)

    sample_row = ["John Doe", "john.doe@example.com", "1RV21CS001", "B.TECH CSE", "A", 3, 2, "Male", "9876543210"]
>>>>>>> origin/my-lms-contribution
    ws.append(sample_row)

    output = io.BytesIO()
    wb.save(output)
    output.seek(0)

    response = HttpResponse(
        output.getvalue(),
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    response['Content-Disposition'] = 'attachment; filename="student_registration_template.xlsx"'
    return response


@login_required
@college_admin_required
@require_POST
def api_delete_student(request, student_id):
    """Allows College Admin to delete a student belonging to their college."""
    college = get_user_college(request.user)
    if not college and request.user.role == 'admin':
        student = get_object_or_404(StudentProfile, pk=student_id)
    else:
        student = get_object_or_404(StudentProfile, pk=student_id, college=college)

<<<<<<< HEAD
    from admin_panel.views import delete_student_user_permanently

    user = student.user
    name = user.first_name or user.email
    delete_student_user_permanently(user)  # Cascades to student profile and cleans unmanaged FKs
=======
    user = student.user
    name = user.first_name or user.email
    user.delete()  # Cascades to student profile
>>>>>>> origin/my-lms-contribution
    return JsonResponse({'status': 'success', 'message': f'Student "{name}" removed successfully.'})


@login_required
@college_admin_required
@require_POST
def api_delete_faculty(request, user_id):
    """Allows College Admin to delete a teacher/faculty member belonging to their college."""
    college = get_user_college(request.user)
    if not college and request.user.role == 'admin':
        faculty_user = get_object_or_404(User, pk=user_id, role='faculty')
    else:
        faculty_user = get_object_or_404(User, pk=user_id, role='faculty', faculty_profile__college=college)

    name = faculty_user.first_name or faculty_user.email
    faculty_user.delete()
    return JsonResponse({'status': 'success', 'message': f'Teacher / Faculty "{name}" removed successfully.'})


@login_required
@college_admin_required
@require_POST
def api_update_faculty_permissions(request, user_id):
    """Allows College Admin to update feature access permissions for a specific faculty member."""
    college = get_user_college(request.user)
    if not college and request.user.role == 'admin':
        faculty_user = get_object_or_404(User, pk=user_id, role='faculty')
    else:
        faculty_user = get_object_or_404(User, pk=user_id, role='faculty', faculty_profile__college=college)

    profile_obj = faculty_user.faculty_profile

    data = {}
    if request.content_type and 'application/json' in request.content_type:
        try:
            data = json.loads(request.body.decode('utf-8') if isinstance(request.body, bytes) else request.body)
        except Exception as e:
            logger.warning(f"Could not parse JSON body in api_update_faculty_permissions: {e}")
            data = request.POST
    else:
        data = request.POST

    if 'can_take_attendance' in data:
        profile_obj.can_take_attendance = _coerce_bool(data.get('can_take_attendance'))
    if 'can_monitor_exams' in data:
        profile_obj.can_monitor_exams = _coerce_bool(data.get('can_monitor_exams'))
    if 'can_view_performance' in data:
        profile_obj.can_view_performance = _coerce_bool(data.get('can_view_performance'))
    if 'can_manage_practice_tests' in data:
        profile_obj.can_manage_practice_tests = _coerce_bool(data.get('can_manage_practice_tests'))
    if 'can_access_materials' in data:
        profile_obj.can_access_materials = _coerce_bool(data.get('can_access_materials'))
    if 'department' in data:
        profile_obj.department = str(data.get('department') or '').strip()
    if 'designation' in data:
        profile_obj.designation = str(data.get('designation') or '').strip()

    profile_obj.save()

    return JsonResponse({
        'status': 'success',
        'message': f'Permissions updated for {faculty_user.first_name or faculty_user.email}!',
        'permissions': {
            'can_take_attendance': profile_obj.can_take_attendance,
            'can_monitor_exams': profile_obj.can_monitor_exams,
            'can_view_performance': profile_obj.can_view_performance,
            'can_manage_practice_tests': profile_obj.can_manage_practice_tests,
            'can_access_materials': profile_obj.can_access_materials,
        }
    })


@login_required
@college_admin_required
@require_POST
def api_delete_trainer(request, user_id):
    """Allows College Admin to delete a trainer belonging to their college."""
    college = get_user_college(request.user)
    if not college and request.user.role == 'admin':
        trainer_user = get_object_or_404(User, pk=user_id, role='trainer')
    else:
        trainer_user = get_object_or_404(User, pk=user_id, role='trainer', trainerprofile__college=college)

    name = trainer_user.first_name or trainer_user.email
    trainer_user.delete()
    return JsonResponse({'status': 'success', 'message': f'Teacher "{name}" removed successfully.'})


@login_required
@college_admin_required
@require_POST
def api_delete_tpo(request, user_id):
    """Allows College Admin to delete a TPO belonging to their college."""
    college = get_user_college(request.user)
    if not college and request.user.role == 'admin':
        tpo_user = get_object_or_404(User, pk=user_id, role='tpo')
    else:
        tpo_user = get_object_or_404(User, pk=user_id, role='tpo', tpoprofile__college=college)

    name = tpo_user.first_name or tpo_user.email
    tpo_user.delete()
    return JsonResponse({'status': 'success', 'message': f'TPO "{name}" removed successfully.'})

