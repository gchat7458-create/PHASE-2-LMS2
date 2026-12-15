from datetime import timedelta
from uuid import uuid4

from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.contrib.auth.decorators import user_passes_test
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Avg, Count, F, Prefetch, Q
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render as django_render, reverse
from django.utils import timezone
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from college.models import College
from student.models import StudentProfile

from .models import (
    Exam,
    ExamAnswer,
    ExamAttempt,
    InterviewAssignment,
    InterviewAlert,
    InterviewMessage,
    InterviewSession,
)
from .services import (
    AIServiceError,
    SKIPPED_ANSWER,
    _interview_hr_question_count,
    format_interview_feedback,
    get_assigned_interview_reply,
    generate_interview_feedback,
    get_interview_reply,
    start_interview_question,
)
from .forms import ExamAssignmentForm, ExamQuestionFormSet, InterviewAssignmentForm
from .livekit import assignment_room_name, create_livekit_token


def _is_admin_user(user):
    return user.is_authenticated and (
        user.is_superuser or getattr(user, "role", None) == "admin"
    )


def _college_admin_college(user):
    profile = getattr(user, "college_admin_profile", None)
    return profile.college if profile else None


def _is_staff_user(user):
    return _is_admin_user(user) or (
        user.is_authenticated
        and user.role == "college_admin"
        and _college_admin_college(user) is not None
    )


def _is_student_user(user):
    return user.is_authenticated and getattr(user, "role", None) == "student"


def _pre_assessment_candidate_attempt(request, pre_assessment):
    candidate = request.session.get("pre_assessment_candidate")
    if not isinstance(candidate, dict) or candidate.get("code") != pre_assessment.code:
        return None

    email = (candidate.get("email") or "").strip().lower()
    usn = (candidate.get("usn") or "").strip()
    if not email and not usn:
        return None

    from exam.models import ExamResult

    attempts = ExamResult.objects.filter(pre_assessment=pre_assessment)
    if email and usn:
        attempts = attempts.filter(
            Q(candidate_email__iexact=email) | Q(candidate_usn__iexact=usn)
        )
    elif usn:
        attempts = attempts.filter(candidate_usn__iexact=usn)
    else:
        attempts = attempts.filter(candidate_email__iexact=email)
    return (
        attempts.filter(
            submission_status__in={"not_started", "active", "in_progress", "suspicious"}
        )
        .order_by("-submitted_at", "-pk")
        .first()
    )


def _pre_assessment_candidate_owns_interview(request, session):
    if not session.pre_assessment_id:
        return False
    attempt = _pre_assessment_candidate_attempt(request, session.pre_assessment)
    if not attempt:
        return False
    if session.pre_assessment_result_id:
        return attempt.pk == session.pre_assessment_result_id
    if (
        _is_admin_user(request.user)
        and session.user_id == request.user.pk
        and not session.scheduled_exam_id
        and not session.is_completed
    ):
        session.user = None
        session.pre_assessment_result = attempt
        session.save(update_fields=["user", "pre_assessment_result"])
        return True
    return False


def _student_college_id(user):
    return (
        StudentProfile.objects.filter(user=user, is_current=True)
        .values_list("college_id", flat=True)
        .first()
    )


def _staff_assignments(user):
    assignments = InterviewAssignment.objects.all()
    if _is_admin_user(user):
        return assignments
    college = _college_admin_college(user)
    return assignments.filter(college=college) if college else assignments.none()


def _staff_exams(user):
    exams = Exam.objects.all()
    if _is_admin_user(user):
        return exams
    college = _college_admin_college(user)
    return exams.filter(college=college) if college else exams.none()


def _staff_assignment(user, assignment_id):
    return get_object_or_404(_staff_assignments(user), pk=assignment_id)


def _staff_exam(user, exam_id):
    return get_object_or_404(_staff_exams(user), pk=exam_id)


def _staff_sessions(user):
    sessions = InterviewSession.objects.filter(
        Q(assignment__isnull=False) | Q(assignment_title_snapshot__gt="")
    )
    if _is_admin_user(user):
        return sessions
    college = _college_admin_college(user)
    if not college:
        return sessions.none()
    return sessions.filter(Q(college=college) | Q(assignment__college=college))


def _dashboard_scope(request):
    if not _is_admin_user(request.user):
        college = _college_admin_college(request.user)
        if not college:
            raise PermissionDenied
        return college, False, str(college.pk)

    college_filter = request.GET.get("college", "").strip()
    if college_filter == "unassigned":
        return None, True, "unassigned"
    if college_filter:
        college = get_object_or_404(College, pk=college_filter, is_active=True)
        return college, False, str(college.pk)
    return None, False, ""


def _form_selected_college(form):
    college_id = form["college"].value()
    if not college_id:
        return None
    return form.fields["college"].queryset.filter(pk=college_id).first()


def _staff_dashboard_context(request):
    college, unassigned_only, selected_college_id = _dashboard_scope(request)
    assignments = _staff_assignments(request.user)
    sessions = _staff_sessions(request.user)

    if unassigned_only:
        assignments = assignments.filter(college__isnull=True)
        sessions = sessions.filter(
            college__isnull=True,
            assignment__college__isnull=True,
        )
    elif college:
        assignments = assignments.filter(college=college)
        sessions = sessions.filter(
            Q(college=college) | Q(assignment__college=college)
        )

    student_profiles = StudentProfile.objects.filter(
        is_current=True,
        user__is_active=True,
    )
    if unassigned_only:
        student_count = 0
    elif college:
        student_count = student_profiles.filter(college=college).values(
            "user_id"
        ).distinct().count()
    elif _is_admin_user(request.user):
        student_count = student_profiles.values("user_id").distinct().count()
    else:
        student_count = student_profiles.filter(
            college=_college_admin_college(request.user)
        ).values("user_id").distinct().count()

    average_score = sessions.aggregate(score=Avg("evaluation_score"))["score"]
    recent_sessions = (
        sessions.select_related("user", "assignment", "college")
        .order_by("-started_at")[:10]
    )
    assignments = assignments.annotate(
        student_count=Count("students", distinct=True),
        interview_count=Count("sessions", distinct=True),
        completed_count=Count(
            "sessions",
            filter=Q(sessions__completed_at__isnull=False),
            distinct=True,
        ),
    ).order_by("-created_at", "title")
    return {
        "assignments": assignments,
        "recent_sessions": recent_sessions,
        "college": college,
        "colleges": (
            College.objects.filter(is_active=True).order_by("name")
            if _is_admin_user(request.user)
            else ()
        ),
        "selected_college_id": selected_college_id,
        "show_college_filter": _is_admin_user(request.user),
        "is_global_admin": _is_admin_user(request.user),
        "assignment_count": assignments.count(),
        "active_assignment_count": assignments.filter(is_active=True).count(),
        "student_count": student_count,
        "session_count": sessions.count(),
        "completed_session_count": sessions.filter(
            completed_at__isnull=False
        ).count(),
        "average_score": average_score,
    }


def render(request, template_name, context=None):
    template_context = dict(context or {})
    template_context["base_template"] = (
        "admin_base.html" if _is_staff_user(request.user) else "student_base.html"
    )
    return django_render(request, template_name, template_context)


@login_required
def home(request):
    if _is_staff_user(request.user):
        return render(
            request,
            "assessments/staff_dashboard.html",
            _staff_dashboard_context(request),
        )
    if request.user.role == "college_admin":
        raise PermissionDenied
    if not _is_student_user(request.user):
        return redirect("student_home_page")

    student_college_id = _student_college_id(request.user)
    assigned_interviews = []
    if student_college_id:
        for assignment in InterviewAssignment.objects.filter(
            students=request.user,
            college_id=student_college_id,
        ).prefetch_related("sessions"):
            assigned_interviews.append(
                {
                    "assignment": assignment,
                    "session": next(
                        (
                            session
                            for session in assignment.sessions.all()
                            if session.user_id == request.user.pk
                        ),
                        None,
                    ),
                }
            )
    return render(
        request,
        "assessments/home.html",
        {
            "interviews": request.user.interviews.all()[:5],
            "assigned_interviews": assigned_interviews,
            "student_college_id": student_college_id,
        },
    )


@login_required
@user_passes_test(_is_staff_user)
def interview_console(request):
    return render(
        request,
        "assessments/interview_console.html",
        _staff_dashboard_context(request),
    )


@login_required
@user_passes_test(_is_staff_user)
def interview_assignment_edit(request, assignment_id=None):
    assignment = (
        _staff_assignment(request.user, assignment_id)
        if assignment_id is not None
        else None
    )
    college_id = (
        request.POST.get("college")
        or request.GET.get("college")
        or (assignment.college_id if assignment else None)
    )
    if request.method == "GET" and request.GET.get("college"):
        get_object_or_404(
            College.objects.filter(is_active=True),
            pk=request.GET["college"],
        )
    form = InterviewAssignmentForm(
        request.POST or None,
        instance=assignment,
        user=request.user,
        college_id=college_id,
    )
    if request.method == "POST" and form.is_valid():
        saved_assignment = form.save()
        messages.success(
            request,
            f'"{saved_assignment.title}" was saved. '
            f"{saved_assignment.students.count()} student(s) assigned.",
        )
        return redirect(
            f"{reverse('assessments:interview_console')}?college={saved_assignment.college_id}"
        )
    return render(
        request,
        "assessments/interview_assignment_form.html",
        {
            "form": form,
            "assignment": assignment,
            "selected_college": _form_selected_college(form),
            "colleges": (
                College.objects.filter(is_active=True).order_by("name")
                if _is_admin_user(request.user)
                else ()
            ),
            "is_global_admin": _is_admin_user(request.user),
        },
    )


@login_required
@user_passes_test(_is_staff_user)
def interview_live_monitor(request, assignment_id):
    assignment = _staff_assignment(request.user, assignment_id)
    return render(
        request,
        "assessments/interview_live_monitor.html",
        {
            "assignment": assignment,
            "livekit_configured": settings.LIVEKIT_CONFIGURED,
        },
    )


@login_required
@require_GET
def interview_monitor_livekit_token(request, assignment_id):
    if not _is_staff_user(request.user):
        return JsonResponse({"error": "Staff access required."}, status=403)
    assignment = _staff_assignment(request.user, assignment_id)
    if not settings.LIVEKIT_CONFIGURED:
        return JsonResponse(
            {"error": "Live camera monitoring is not configured."},
            status=503,
        )
    token = create_livekit_token(
        identity=f"monitor-{uuid4().hex}",
        room=assignment_room_name(assignment.pk),
        can_publish=False,
        can_subscribe=True,
    )
    response = JsonResponse({"url": settings.LIVEKIT_URL, "token": token})
    response["Cache-Control"] = "no-store"
    return response


@login_required
@require_GET
def interview_live_monitor_data(request, assignment_id):
    if not _is_staff_user(request.user):
        return JsonResponse({"error": "Staff access required."}, status=403)
    assignment = _staff_assignment(request.user, assignment_id)
    session_rows = (
        InterviewSession.objects.filter(assignment=assignment)
        .select_related("user")
        .annotate(
            interviewer_count=Count(
                "messages",
                filter=Q(messages__speaker=InterviewMessage.Speaker.INTERVIEWER),
                distinct=True,
            ),
            answer_count=Count(
                "messages",
                filter=Q(messages__speaker=InterviewMessage.Speaker.CANDIDATE),
                distinct=True,
            ),
        )
        .prefetch_related(
            Prefetch(
                "messages",
                queryset=InterviewMessage.objects.order_by("-created_at", "-pk")[:20],
                to_attr="latest_messages",
            ),
            Prefetch(
                "monitor_alerts",
                queryset=InterviewAlert.objects.order_by("-created_at")[:10],
                to_attr="latest_monitor_alerts",
            ),
        )
    )
    sessions = {
        session.user_id: session
        for session in session_rows
    }
    active_cutoff = timezone.now() - timedelta(seconds=75)
    participants = []

    for student in assignment.students.all().order_by(
        "first_name", "last_name", "email"
    ):
        session = sessions.get(student.pk)
        if session is None:
            participants.append(
                {
                    "student": student.get_full_name() or student.email,
                    "email": student.email,
                    "status": "not_started",
                    "questions_asked": 0,
                    "question_limit": assignment.question_limit,
                    "answers_submitted": 0,
                    "last_seen_at": None,
                    "tab_switch_count": 0,
                    "fullscreen_exit_count": 0,
                    "face_violation_count": 0,
                    "face_status": "",
                    "is_fullscreen": False,
                    "participant_identity": None,
                    "camera_sharing_consented": False,
                    "messages": [],
                    "alerts": [],
                }
            )
            continue

        messages_for_session = session.latest_messages
        latest_message = messages_for_session[0] if messages_for_session else None
        if session.is_completed:
            status = "completed"
        elif (
            latest_message
            and latest_message.speaker == InterviewMessage.Speaker.CANDIDATE
        ):
            status = "ai_pending"
        elif session.last_seen_at < active_cutoff:
            status = "inactive"
        elif session.is_tab_hidden:
            status = "away"
        else:
            status = "in_progress"

        participants.append(
            {
                "student": session.user.get_full_name() or session.user.email,
                "email": session.user.email,
                "status": status,
                "questions_asked": session.interviewer_count,
                "question_limit": session.question_limit,
                "answers_submitted": session.answer_count,
                "last_seen_at": session.last_seen_at.isoformat(),
                "tab_switch_count": session.tab_switch_count,
                "fullscreen_exit_count": session.fullscreen_exit_count,
                "face_violation_count": session.face_violation_count,
                "face_status": session.face_status,
                "is_fullscreen": session.is_fullscreen,
                "participant_identity": f"candidate-{session.pk}",
                "camera_sharing_consented": bool(
                    session.camera_sharing_consented_at
                ),
                "review_url": reverse(
                    "assessments:interview_admin_review",
                    args=[session.pk],
                ),
                "message_count": session.interviewer_count + session.answer_count,
                "messages": [
                    {
                        "speaker": message.speaker,
                        "content": message.content,
                        "created_at": message.created_at.isoformat(),
                    }
                    for message in reversed(messages_for_session)
                ],
                "alerts": [
                    {
                        "category": alert.category,
                        "label": alert.get_category_display(),
                        "message": alert.message,
                        "created_at": alert.created_at.isoformat(),
                    }
                    for alert in session.latest_monitor_alerts
                ],
            }
        )

    response = JsonResponse(
        {
            "assignment": assignment.title,
            "updated_at": timezone.now().isoformat(),
            "participants": participants,
        }
    )
    response["Cache-Control"] = "no-store"
    return response


@login_required
@require_POST
def interview_session_livekit_token(request, session_id):
    if not _is_student_user(request.user):
        return JsonResponse({"error": "Student access required."}, status=403)
    session = get_object_or_404(
        InterviewSession.objects.select_related("assignment"),
        pk=session_id,
        user=request.user,
        assignment__isnull=False,
        assignment__students=request.user,
        completed_at__isnull=True,
    )
    if request.POST.get("consent") != "share_camera":
        return JsonResponse(
            {"error": "Explicit camera-sharing consent is required."},
            status=400,
        )
    if not settings.LIVEKIT_CONFIGURED:
        return JsonResponse(
            {"error": "Live camera monitoring is not configured."},
            status=503,
        )
    token = create_livekit_token(
        identity=f"candidate-{session.pk}",
        room=assignment_room_name(session.assignment_id),
        can_publish=True,
        can_subscribe=False,
    )
    session.camera_sharing_consented_at = timezone.now()
    session.save(update_fields=["camera_sharing_consented_at"])
    response = JsonResponse({"url": settings.LIVEKIT_URL, "token": token})
    response["Cache-Control"] = "no-store"
    return response


@login_required
@require_POST
def interview_session_activity(request, session_id):
    if not _is_student_user(request.user):
        return JsonResponse({"error": "Student access required."}, status=403)

    session = get_object_or_404(InterviewSession, pk=session_id, user=request.user)
    event = request.POST.get("event")
    if event not in {
        "heartbeat",
        "tab_hidden",
        "tab_visible",
        "fullscreen_enter",
        "fullscreen_exit",
        "multi_face",
        "face_status",
    }:
        return JsonResponse({"error": "Unsupported activity event."}, status=400)

    updates = {"last_seen_at": timezone.now()}
    if event == "heartbeat":
        updates["is_tab_hidden"] = False
    elif event == "tab_hidden":
        updates["is_tab_hidden"] = True
        updates["tab_switch_count"] = F("tab_switch_count") + 1
    elif event == "tab_visible":
        updates["is_tab_hidden"] = False
    elif event == "fullscreen_enter":
        updates["is_fullscreen"] = True
    elif event == "fullscreen_exit":
        updates["is_fullscreen"] = False
        updates["fullscreen_exit_count"] = F("fullscreen_exit_count") + 1
    elif event == "multi_face":
        updates["face_violation_count"] = F("face_violation_count") + 1
        updates["face_status"] = "multiple_faces"
    else:
        updates["face_status"] = request.POST.get("status", "")[:32]

    updated = InterviewSession.objects.filter(
        pk=session.pk,
        completed_at__isnull=True,
    ).update(**updates)
    if not updated:
        return JsonResponse({"error": "Interview is already complete."}, status=409)
    return JsonResponse({"ok": True})


@login_required
@user_passes_test(_is_staff_user)
@require_http_methods(["GET", "POST"])
def interview_assignment_delete(request, assignment_id):
    assignment = _staff_assignment(request.user, assignment_id)
    session_count = assignment.sessions.count()
    if request.method == "POST":
        if (
            request.POST.get("confirm") != "delete"
            or request.POST.get("confirm_understood") != "yes"
        ):
            messages.error(
                request,
                "Confirm that you want to delete this interview assignment.",
            )
            return redirect(
                "assessments:interview_assignment_delete",
                assignment_id=assignment.pk,
            )
        with transaction.atomic():
            assignment.sessions.update(assignment_title_snapshot=assignment.title)
            assignment.delete()
        messages.success(
            request,
            f'"{assignment.title}" was deleted. '
            f"{session_count} interview session(s) were kept as history.",
        )
        return redirect("assessments:interview_console")
    return render(
        request,
        "assessments/interview_assignment_delete_confirm.html",
        {"assignment": assignment, "session_count": session_count},
    )


@login_required
@user_passes_test(_is_staff_user)
def exam_assignment_edit(request, exam_id=None):
    exam = (
        _staff_exam(request.user, exam_id)
        if exam_id is not None
        else None
    )
    college_id = (
        request.POST.get("college")
        or request.GET.get("college")
        or (exam.college_id if exam else None)
    )
    if request.method == "GET" and request.GET.get("college"):
        get_object_or_404(
            College.objects.filter(is_active=True),
            pk=request.GET["college"],
        )
    form = ExamAssignmentForm(
        request.POST or None,
        instance=exam,
        user=request.user,
        college_id=college_id,
    )
    if request.method == "POST" and form.is_valid():
        saved_exam = form.save()
        messages.success(request, f'"{saved_exam.title}" was saved.')
        return redirect(
            f"{reverse('assessments:interview_console')}?college={saved_exam.college_id}"
        )
    return render(
        request,
        "assessments/exam_assignment_form.html",
        {
            "form": form,
            "exam": exam,
            "selected_college": _form_selected_college(form),
            "colleges": (
                College.objects.filter(is_active=True).order_by("name")
                if _is_admin_user(request.user)
                else ()
            ),
            "is_global_admin": _is_admin_user(request.user),
        },
    )


@login_required
@user_passes_test(_is_staff_user)
def exam_questions_edit(request, exam_id):
    exam = _staff_exam(request.user, exam_id)
    formset = ExamQuestionFormSet(request.POST or None, instance=exam)
    if request.method == "POST" and formset.is_valid():
        with transaction.atomic():
            formset.save()
        messages.success(request, f'Questions for "{exam.title}" were saved.')
        return redirect("assessments:exam_questions_edit", exam_id=exam.pk)
    return render(
        request,
        "assessments/exam_questions_form.html",
        {"exam": exam, "formset": formset},
    )


@login_required
@user_passes_test(_is_staff_user)
def interview_admin_review(request, session_id):
    session = get_object_or_404(
        _staff_sessions(request.user)
        .select_related("user", "assignment")
        .prefetch_related("messages"),
        pk=session_id,
    )
    return render(
        request,
        "assessments/interview_admin_review.html",
        {
            "session": session,
            "evaluation": session.evaluation,
            "is_global_admin": _is_admin_user(request.user),
        },
    )


def _extract_resume_text(upload):
    if not upload:
        return ""
    name = (getattr(upload, "name", "") or "").lower()
    upload.seek(0)
    if name.endswith(".txt"):
        try:
            return upload.read().decode("utf-8", errors="replace").strip()
        except Exception:
            return ""
    if name.endswith(".pdf"):
        try:
            from pypdf import PdfReader

            reader = PdfReader(upload)
            return "\n".join(
                page.extract_text() or ""
                for page in reader.pages
            ).strip()
        except Exception:
            return ""
    if name.endswith(".docx"):
        try:
            from docx import Document

            document = Document(upload)
            return "\n".join(
                paragraph.text
                for paragraph in document.paragraphs
                if paragraph.text.strip()
            ).strip()
        except Exception:
            return ""
    return ""


def _student_resume_text(user):
    profile = StudentProfile.objects.filter(
        user=user,
        is_current=True,
    ).select_related("user").first()
    if not profile or not profile.resume:
        return ""
    try:
        with profile.resume.open("rb") as resume_file:
            name = profile.resume.name
            if name.lower().endswith(".txt"):
                return resume_file.read().decode("utf-8", errors="replace").strip()
            if name.lower().endswith(".pdf"):
                from pypdf import PdfReader

                return "\n".join(
                    page.extract_text() or ""
                    for page in PdfReader(resume_file).pages
                ).strip()
            if name.lower().endswith(".docx"):
                from docx import Document

                document = Document(resume_file)
                return "\n".join(
                    paragraph.text
                    for paragraph in document.paragraphs
                    if paragraph.text.strip()
                ).strip()
    except Exception:
        return ""
    return ""


def _create_interview(
    request,
    *,
    assignment=None,
    exam_question=None,
    scheduled_exam=None,
):
    role = (
        assignment.role
        if assignment
        else request.POST.get("role", "").strip()
    )
    experience = request.POST.get("experience", "").strip()
    job_description = (
        assignment.job_description
        if assignment
        else request.POST.get("job_description", "").strip()
    )
    resume_text = request.POST.get("resume_text", "").strip()
    resume_upload = request.FILES.get("resume_file")
    if resume_upload:
        extracted_resume = _extract_resume_text(resume_upload)
        if not extracted_resume:
            messages.error(
                request,
                "Could not read this resume. Upload a PDF, DOCX, or TXT file, or paste the resume text.",
            )
            return None
        resume_text = extracted_resume
        profile = StudentProfile.objects.filter(
            user=request.user,
            is_current=True,
        ).first()
        if profile:
            resume_upload.seek(0)
            profile.resume.save(resume_upload.name, resume_upload, save=True)
    raw_question_limit = (
        str(assignment.question_limit)
        if assignment
        else request.POST.get("question_limit", "5").strip()
    )

    if not role or len(role) > 160:
        messages.error(request, "Enter a role title of 1–160 characters.")
    elif assignment and request.POST.get("camera_consent") != "yes":
        messages.error(
            request,
            "Consent to live camera sharing is required before starting this assigned interview.",
        )
    elif len(experience) > 500:
        messages.error(request, "Keep the experience summary under 500 characters.")
    elif not job_description or len(job_description) > 12000:
        messages.error(request, "Add a job description of 1–12,000 characters.")
    elif not resume_text or len(resume_text) > 12000:
        messages.error(request, "Add resume text of 1–12,000 characters.")
    else:
        try:
            question_limit = int(raw_question_limit)
        except ValueError:
            question_limit = 0
        max_questions = (
            settings.MOCK_INTERVIEW_QUESTION_LIMIT
            if assignment is None
            else 20
        )
        if not 1 <= question_limit <= max_questions:
            messages.error(
                request,
                f"Choose between 1 and {max_questions} interviewer questions.",
            )
        else:
            try:
                opening_question = start_interview_question(
                    role, experience, job_description, resume_text
                )
            except AIServiceError as exc:
                messages.error(request, str(exc))
            else:
                session = InterviewSession.objects.create(
                    user=request.user,
                    assignment=assignment,
                    college_id=(
                        assignment.college_id
                        if assignment
                        else _student_college_id(request.user)
                    ),
                    assignment_title_snapshot=(
                        assignment.title if assignment else ""
                    ),
                    role=role,
                    experience=experience,
                    job_description=job_description,
                    resume_text=resume_text,
                    question_limit=question_limit,
                    camera_sharing_consented_at=(
                        timezone.now() if assignment else None
                    ),
                    exam_question=exam_question,
                    scheduled_exam=scheduled_exam,
                )
                InterviewMessage.objects.create(
                    session=session,
                    speaker=InterviewMessage.Speaker.INTERVIEWER,
                    content=opening_question,
                )
                return redirect("assessments:interview_detail", session_id=session.pk)
    return None


@login_required
def interview_start(request):
    if not _is_student_user(request.user):
        messages.info(request, "Admin accounts cannot take student interviews.")
        return redirect("assessments:home")
    if request.method == "POST":
        response = _create_interview(request)
        if response:
            return response
    return render(
        request,
        "assessments/interview_start.html",
        {
            "question_limit_options": range(
                1, settings.MOCK_INTERVIEW_QUESTION_LIMIT + 1
            ),
            "resume_text": _student_resume_text(request.user),
        },
    )


@login_required
def assigned_interview_start(request, assignment_id):
    if not _is_student_user(request.user):
        messages.info(request, "Admin accounts cannot take student interviews.")
        return redirect("assessments:home")
    student_college_id = _student_college_id(request.user)
    if student_college_id is None:
        raise PermissionDenied
    assignment = get_object_or_404(
        InterviewAssignment.objects.filter(
            students=request.user,
            college_id=student_college_id,
        ).prefetch_related("sessions"),
        pk=assignment_id,
    )
    existing_session = assignment.sessions.filter(user=request.user).first()
    if existing_session:
        return redirect("assessments:interview_detail", session_id=existing_session.pk)
    if not assignment.is_active:
        messages.info(request, "This interview is currently paused by the administrator.")
        return redirect("assessments:home")
    if request.method == "POST":
        response = _create_interview(request, assignment=assignment)
        if response:
            return response
    return render(
        request,
        "assessments/interview_start.html",
        {
            "assignment": assignment,
            "interview_question_limit": assignment.question_limit,
            "interview_hr_question_count": _interview_hr_question_count(
                assignment.question_limit
            ),
            "interview_role_question_count": (
                assignment.question_limit
                - _interview_hr_question_count(assignment.question_limit)
            ),
            "resume_text": _student_resume_text(request.user),
        },
    )


@require_http_methods(["GET", "POST"])
def exam_ai_interview_start(request, scheduled_exam_id, question_id):
    from exam.models import ExamQuestion, ExamResult, ScheduledExam
    from pre_assessment.models import PreAssessmentExam

    student_user = _is_student_user(request.user)
    admin_user = _is_admin_user(request.user)
    admin_preview = False
    student_profile = None
    scheduled_exam = None
    pre_assessment = None
    pre_assessment_result = None

    pre_assessment = PreAssessmentExam.objects.filter(id=scheduled_exam_id).first()
    if pre_assessment:
        pre_assessment_result = _pre_assessment_candidate_attempt(
            request,
            pre_assessment,
        )
    pre_assessment_candidate = pre_assessment_result is not None

    if pre_assessment_candidate:
        request.allow_pre_assessment_interview_embed = True
    elif admin_user:
        admin_preview = True
        scheduled_exam = ScheduledExam.objects.filter(id=scheduled_exam_id).first()
        if not scheduled_exam:
            pre_assessment = get_object_or_404(
                PreAssessmentExam,
                id=scheduled_exam_id,
            )
    elif student_user:
        student_profile = get_object_or_404(
            StudentProfile,
            user=request.user,
            is_current=True,
        )
        scheduled_exam = get_object_or_404(
            ScheduledExam,
            id=scheduled_exam_id,
            college=student_profile.college,
            course_id=student_profile.course_id,
            semester=student_profile.semester,
            year=student_profile.year,
        )
        scheduled_sections = [
            section.strip()
            for section in (scheduled_exam.section or "").split(",")
            if section.strip()
        ]
        student_section = getattr(student_profile.section, "name", "").strip()
        if scheduled_sections and student_section not in scheduled_sections:
            messages.error(request, "This exam is not assigned to your section.")
            return redirect("student_exam_page")
    elif not request.user.is_authenticated and pre_assessment:
        return redirect("pre_assessment_register", code=pre_assessment.code)
    elif not request.user.is_authenticated:
        return redirect(settings.LOGIN_URL)
    else:
        messages.info(request, "Only students or global admins can open exam interviews.")
        return redirect("assessments:home")

    question = get_object_or_404(
        ExamQuestion,
        id=question_id,
        exam=(
            scheduled_exam.exam
            if scheduled_exam
            else pre_assessment.exam
        ),
        type="AI_INTERVIEW",
    )
    interview_question_limit = question.ai_interview_question_limit or 6
    interview_hr_question_count = _interview_hr_question_count(interview_question_limit)

    existing_session = InterviewSession.objects.filter(
        user=None if pre_assessment_candidate else request.user,
        scheduled_exam=scheduled_exam,
        pre_assessment=pre_assessment,
        pre_assessment_result=(
            pre_assessment_result if pre_assessment_candidate else None
        ),
        exam_question=question,
    ).first()
    if not existing_session and pre_assessment_candidate and admin_user:
        existing_session = InterviewSession.objects.filter(
            user=request.user,
            scheduled_exam__isnull=True,
            pre_assessment=pre_assessment,
            pre_assessment_result__isnull=True,
            exam_question=question,
            completed_at__isnull=True,
        ).first()
        if existing_session:
            existing_session.user = None
            existing_session.pre_assessment_result = pre_assessment_result
            existing_session.save(
                update_fields=["user", "pre_assessment_result"]
            )
    if existing_session:
        return _exam_interview_detail_redirect(request, existing_session)

    if student_user and not pre_assessment_candidate:
        active_attempt = ExamResult.objects.filter(
            student=student_profile,
            scheduled_exam=scheduled_exam,
            submission_status__in={"not_started", "active", "in_progress", "suspicious"},
        ).first()
        if not active_attempt or question.pk not in (active_attempt.selected_question_ids or []):
            messages.error(
                request,
                "This AI interview question is not part of your selected exam questions.",
            )
            return redirect("student_exam_page")

    if request.method == "POST":
        saved_session = _create_exam_ai_interview(
            request,
            scheduled_exam=scheduled_exam,
            pre_assessment=pre_assessment,
            pre_assessment_result=pre_assessment_result,
            question=question,
        )
        if saved_session:
            return _exam_interview_detail_redirect(request, saved_session)

    embedded_exam_interview = request.GET.get("embed") == "1"
    return render(
        request,
        "assessments/interview_start.html",
        {
            "interview_base_template": (
                "assessments/embed_base.html"
                if embedded_exam_interview
                else "assessments/base.html"
            ),
            "embedded_exam_interview": embedded_exam_interview,
            "exam_ai_interview": True,
            "exam_scheduled": scheduled_exam,
            "pre_assessment": pre_assessment,
            "exam_question": question,
            "interview_question_limit": interview_question_limit,
            "interview_hr_question_count": interview_hr_question_count,
            "interview_role_question_count": (
                interview_question_limit - interview_hr_question_count
            ),
            "exam_assignment_role": question.ai_interview_role,
            "exam_assignment_job_description": question.ai_interview_job_description,
            "resume_text": (
                _student_resume_text(request.user)
                if request.user.is_authenticated
                else ""
            ),
            "admin_preview": admin_preview,
        },
    )


def _exam_interview_detail_redirect(request, session):
    detail_url = reverse("assessments:interview_detail", args=[session.pk])
    if (
        request.GET.get("embed") == "1"
        and (session.scheduled_exam_id or session.pre_assessment_id)
    ):
        detail_url = f"{detail_url}?embed=1"
    return redirect(detail_url)


def _create_exam_ai_interview(
    request,
    *,
    scheduled_exam=None,
    pre_assessment=None,
    pre_assessment_result=None,
    question,
):
    resume_text = request.POST.get("resume_text", "").strip()
    experience = request.POST.get("experience", "").strip()
    resume_upload = request.FILES.get("resume_file")
    if resume_upload:
        extracted = _extract_resume_text(resume_upload)
        if not extracted:
            messages.error(
                request,
                "Could not read this resume. Upload PDF, DOCX, or TXT, or paste resume text.",
            )
            return None
        resume_text = extracted
    if not resume_text and not pre_assessment:
        messages.error(request, "Add resume text for this scheduled exam interview.")
        return None
    if len(resume_text) > 12000:
        messages.error(request, "Add resume text of 1–12,000 characters.")
        return None
    if len(experience) > 500:
        messages.error(request, "Keep the experience summary under 500 characters.")
        return None
    if not question.ai_interview_role or not question.ai_interview_job_description:
        messages.error(request, "This AI interview question is incomplete.")
        return None
    try:
        opening_question = start_interview_question(
            question.ai_interview_role,
            experience,
            question.ai_interview_job_description,
            resume_text,
            interview_focus=question.question_text,
        )
    except AIServiceError as exc:
        messages.error(request, str(exc))
        return None

    session = InterviewSession.objects.create(
        user=request.user if request.user.is_authenticated else None,
        college=scheduled_exam.college if scheduled_exam else None,
        scheduled_exam=scheduled_exam,
        pre_assessment=pre_assessment,
        pre_assessment_result=pre_assessment_result,
        exam_question=question,
        role=question.ai_interview_role,
        interview_focus=question.question_text,
        experience=experience,
        job_description=question.ai_interview_job_description,
        resume_text=resume_text,
        question_limit=question.ai_interview_question_limit or 6,
    )
    InterviewMessage.objects.create(
        session=session,
        speaker=InterviewMessage.Speaker.INTERVIEWER,
        content=opening_question,
    )
    return session


def _finish_interview(session):
    has_candidate_answer = session.messages.filter(
        speaker=InterviewMessage.Speaker.CANDIDATE,
    ).exclude(content=SKIPPED_ANSWER).exists()
    if has_candidate_answer:
        evaluation = generate_interview_feedback(session)
    else:
        evaluation = {
            "summary": "No interview answers were recorded, so no skills could be evaluated.",
            "criteria": [],
            "strengths": [],
            "improvements": ["Complete the interview questions to receive feedback."],
            "next_step": "Restart the interview when you are ready to answer.",
            "score_rationale": "No candidate answer evidence was provided.",
            "role_requirements": [],
            "monitor_alert": None,
            "overall_score": 0,
        }
    session.evaluation = evaluation
    session.evaluation_score = evaluation["overall_score"]
    session.feedback = format_interview_feedback(evaluation)
    session.completed_at = timezone.now()
    session.save(
        update_fields=[
            "evaluation",
            "evaluation_score",
            "feedback",
            "completed_at",
        ]
    )
    monitor_alert = evaluation.get("monitor_alert")
    if session.assignment_id and monitor_alert:
        candidate_message = (
            session.messages.filter(speaker=InterviewMessage.Speaker.CANDIDATE)
            .order_by("-created_at", "-pk")
            .first()
        )
        if candidate_message:
            _save_monitor_alert(session, candidate_message, monitor_alert)


def _save_monitor_alert(session, candidate_message, monitor_alert):
    InterviewAlert.objects.update_or_create(
        candidate_message=candidate_message,
        defaults={
            "session": session,
            "category": monitor_alert["category"],
            "message": monitor_alert["message"],
        },
    )


def interview_detail(request, session_id):
    admin_user = _is_admin_user(request.user)
    student_user = _is_student_user(request.user)
    session = get_object_or_404(InterviewSession, pk=session_id)
    pre_assessment_candidate_owner = _pre_assessment_candidate_owns_interview(
        request,
        session,
    )
    user_owner = (
        request.user.is_authenticated
        and session.user_id is not None
        and session.user_id == request.user.pk
    )
    admin_preview = admin_user and user_owner and (
        session.scheduled_exam_id is not None
        or session.pre_assessment_id is not None
    )
    if admin_user and user_owner and not admin_preview:
        messages.info(request, "Admin accounts can only open exam interview previews.")
        return redirect("assessments:home")
    if pre_assessment_candidate_owner:
        request.allow_pre_assessment_interview_embed = True
    elif not (admin_preview or (student_user and user_owner)):
        if not request.user.is_authenticated:
            return redirect(settings.LOGIN_URL)
        if not student_user and not admin_user:
            messages.info(request, "Only students or global admins can open this interview.")
            return redirect("assessments:home")
        raise Http404
    retry_after_seconds = 0
    if request.method == "POST" and not session.is_completed:
        action = request.POST.get("action")
        if action == "finish":
            try:
                _finish_interview(session)
            except AIServiceError as exc:
                messages.error(request, str(exc))
                retry_after_seconds = exc.retry_after_seconds
            else:
                return _exam_interview_detail_redirect(request, session)
        elif action in {"answer", "retry", "skip"}:
            if action == "retry":
                last_message = session.messages.order_by("-created_at", "-pk").first()
                if not last_message or last_message.speaker != InterviewMessage.Speaker.CANDIDATE:
                    messages.error(request, "There is no unanswered response to retry.")
                    return _exam_interview_detail_redirect(request, session)
            elif action == "skip":
                last_message = session.messages.order_by("-created_at", "-pk").first()
                if not last_message or last_message.speaker != InterviewMessage.Speaker.INTERVIEWER:
                    messages.error(request, "There is no current question to skip.")
                    return _exam_interview_detail_redirect(request, session)
                InterviewMessage.objects.create(
                    session=session,
                    speaker=InterviewMessage.Speaker.CANDIDATE,
                    content=SKIPPED_ANSWER,
                )
            else:
                answer = request.POST.get("answer", "").strip()
                if not answer:
                    messages.error(request, "Write an answer before sending it.")
                    return _exam_interview_detail_redirect(request, session)
                if len(answer) > 10000:
                    messages.error(request, "Keep each answer under 10,000 characters.")
                    return _exam_interview_detail_redirect(request, session)
                InterviewMessage.objects.create(
                    session=session,
                    speaker=InterviewMessage.Speaker.CANDIDATE,
                    content=answer,
                )
            try:
                if session.questions_asked >= session.question_limit:
                    _finish_interview(session)
                else:
                    if session.assignment_id:
                        reply, monitor_alert = get_assigned_interview_reply(session)
                    else:
                        reply = get_interview_reply(session)
                        monitor_alert = None
                    with transaction.atomic():
                        InterviewMessage.objects.create(
                            session=session,
                            speaker=InterviewMessage.Speaker.INTERVIEWER,
                            content=reply,
                        )
                        if monitor_alert:
                            candidate_message = (
                                session.messages.filter(
                                    speaker=InterviewMessage.Speaker.CANDIDATE
                                )
                                .order_by("-created_at", "-pk")
                                .first()
                            )
                            if candidate_message:
                                _save_monitor_alert(
                                    session,
                                    candidate_message,
                                    monitor_alert,
                                )
            except AIServiceError as exc:
                messages.error(request, str(exc))
                retry_after_seconds = exc.retry_after_seconds
            else:
                return _exam_interview_detail_redirect(request, session)
    awaiting_ai_reply = (
        session.messages.order_by("-created_at", "-pk")
        .values_list("speaker", flat=True)
        .first()
        == InterviewMessage.Speaker.CANDIDATE
    )
    retrying_evaluation = (
        awaiting_ai_reply and session.questions_asked >= session.question_limit
    )
    embedded_exam_interview = (
        request.GET.get("embed") == "1"
        and (session.scheduled_exam_id is not None or session.pre_assessment_id is not None)
    )
    return render(
        request,
        "assessments/interview_detail.html",
        {
            "interview_base_template": (
                "assessments/embed_base.html"
                if embedded_exam_interview
                else "assessments/base.html"
            ),
            "embedded_exam_interview": embedded_exam_interview,
            "embedded_interview_console": embedded_exam_interview,
            "session": session,
            "question_numbers": range(1, session.question_limit + 1),
            "awaiting_ai_reply": awaiting_ai_reply,
            "retrying_evaluation": retrying_evaluation,
            "retry_after_seconds": retry_after_seconds,
            "last_interviewer_message": session.messages.filter(
                speaker=InterviewMessage.Speaker.INTERVIEWER
            ).last(),
            "evaluation": session.evaluation,
            "livekit_configured": settings.LIVEKIT_CONFIGURED,
            "admin_preview": admin_preview,
        },
    )


@login_required
def exam_detail(request, exam_id):
    if not _is_student_user(request.user):
        messages.info(request, "Admin accounts cannot take student exams.")
        return redirect("assessments:home")
    student_college_id = _student_college_id(request.user)
    available_exams = (
        Exam.objects.filter(college_id=student_college_id)
        if student_college_id
        else Exam.objects.none()
    )
    exam = get_object_or_404(
        available_exams.filter(
            Q(access_mode=Exam.AccessMode.ALL_STUDENTS)
            | Q(
                access_mode=Exam.AccessMode.SELECTED_STUDENTS,
                assigned_students=request.user,
            )
        ).distinct().prefetch_related("questions"),
        pk=exam_id,
        is_active=True,
    )
    if request.method == "POST":
        if not exam.questions.exists():
            messages.error(request, "This exam does not have any questions yet.")
        else:
            attempt = ExamAttempt.objects.create(
                user=request.user,
                exam=exam,
                total_questions=exam.questions.count(),
            )
            return redirect("assessments:exam_attempt", attempt_id=attempt.pk)
    return render(request, "assessments/exam_detail.html", {"exam": exam})


@login_required
def exam_attempt(request, attempt_id):
    if not _is_student_user(request.user):
        messages.info(request, "Admin accounts cannot take student exams.")
        return redirect("assessments:home")
    attempt = get_object_or_404(
        ExamAttempt.objects.select_related("exam").prefetch_related(
            "exam__questions", "answers__question"
        ),
        pk=attempt_id,
        user=request.user,
    )
    questions = list(attempt.exam.questions.all())
    if request.method == "POST" and not attempt.is_completed:
        answers = []
        score = 0
        for question in questions:
            selected = request.POST.get(f"question_{question.pk}", "")
            if selected not in question.Option.values:
                continue
            is_correct = selected == question.correct_option
            score += int(is_correct)
            answers.append(
                ExamAnswer(
                    attempt=attempt,
                    question=question,
                    selected_option=selected,
                    is_correct=is_correct,
                )
            )
        with transaction.atomic():
            ExamAnswer.objects.bulk_create(answers)
            attempt.score = score
            attempt.total_questions = len(questions)
            attempt.completed_at = timezone.now()
            attempt.save(update_fields=["score", "total_questions", "completed_at"])
        return redirect("assessments:exam_attempt", attempt_id=attempt.pk)
    return render(
        request,
        "assessments/exam_attempt.html",
        {
            "attempt": attempt,
            "questions": questions,
            "answers_by_question": {
                answer.question_id: answer for answer in attempt.answers.all()
            },
        },
    )
