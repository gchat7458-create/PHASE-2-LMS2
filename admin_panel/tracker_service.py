from collections import defaultdict
from datetime import date, datetime, time, timedelta
from io import BytesIO

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from django.db.models import Q
from django.utils import timezone

from admin_panel.models import SessionSchedule
from college.models import College, CollegeFeatureAccess
from exam.models import Exam, ExamResult, ScheduledExam
from practicetest.models import PracticeResult, PracticeTest, ScheduledPracticeTest
from pre_assessment.models import PreAssessmentExam
from student.models import SessionTrainerFeedback, StudentFeedback, StudentProfile
from trainer.models import AttendanceRecord, TrainerSessionReport
from users.models import User, UserActivityLog


PERIOD_OPTIONS = [
    ('day', 'Each Day (Today)'),
    ('week', 'Week (Last 7 Days)'),
    ('month', 'Month (Last 30 Days)'),
    ('3months', '3 Months (Last 90 Days)'),
    ('6months', '6 Months (Last 180 Days)'),
    ('1year', '1 Year (Last 365 Days)'),
    ('custom', 'Custom Date Range'),
]

ACTION_LABELS = {
    'registered': 'Student Registered',
    'verification_email_sent': 'Verification Email Sent',
    'verification_email_failed': 'Verification Email Failed',
    'password_reset_email_sent': 'Password Reset Email Sent',
    'password_reset_email_failed': 'Password Reset Email Failed',
    'set_password': 'Password Set / Verified',
    'login': 'User Login',
}


def _parse_iso_date(raw_value):
    if not raw_value:
        return None
    try:
        return datetime.strptime(str(raw_value).strip(), '%Y-%m-%d').date()
    except ValueError:
        return None


def _aware_range(start_date_obj, end_date_obj):
    tz = timezone.get_current_timezone()
    start_naive = datetime.combine(start_date_obj, time.min)
    end_naive = datetime.combine(end_date_obj, time.max)
    return timezone.make_aware(start_naive, tz), timezone.make_aware(end_naive, tz)


def resolve_tracker_range(period='month', start_date_str=None, end_date_str=None):
    """Resolve preset or custom date boundaries using local timezone dates."""
    today = timezone.localdate()
    period_key = (period or 'month').strip().lower()

    if period_key == 'day':
        start_d = today
        end_d = today
        label = f"Today ({today.strftime('%d %b %Y')})"
    elif period_key == 'week':
        start_d = today - timedelta(days=6)
        end_d = today
        label = 'Last 7 Days'
    elif period_key == '3months':
        start_d = today - timedelta(days=89)
        end_d = today
        label = 'Last 3 Months'
    elif period_key == '6months':
        start_d = today - timedelta(days=179)
        end_d = today
        label = 'Last 6 Months'
    elif period_key == '1year':
        start_d = today - timedelta(days=364)
        end_d = today
        label = 'Last 1 Year'
    elif period_key == 'custom':
        parsed_start = _parse_iso_date(start_date_str) or today
        parsed_end = _parse_iso_date(end_date_str) or parsed_start
        if parsed_start > parsed_end:
            parsed_start, parsed_end = parsed_end, parsed_start
        start_d = parsed_start
        end_d = parsed_end
        label = f"{start_d.strftime('%d %b %Y')} to {end_d.strftime('%d %b %Y')}"
    else:
        period_key = 'month'
        start_d = today - timedelta(days=29)
        end_d = today
        label = 'Last 30 Days'

    start_dt, end_dt = _aware_range(start_d, end_d)
    return {
        'period': period_key,
        'label': label,
        'start_date': start_d,
        'end_date': end_d,
        'start_dt': start_dt,
        'end_dt': end_dt,
    }


def _local_date(dt):
    if not dt:
        return None
    if timezone.is_aware(dt):
        return timezone.localtime(dt).date()
    return dt.date()


def _fmt_dt(dt):
    if not dt:
        return ''
    if timezone.is_aware(dt):
        dt = timezone.localtime(dt)
    return dt.strftime('%d %b %Y, %I:%M %p')


def _college_user_q(college, user_prefix=''):
    """Return a Q matching Users associated with `college` across all profile models."""
    p = f"{user_prefix}__" if user_prefix else ""
    return (
        Q(**{f"{p}studentprofile__college": college})
        | Q(**{f"{p}college_admin_profile__college": college})
        | Q(**{f"{p}faculty_profile__college": college})
        | Q(**{f"{p}trainerprofile__college": college})
        | Q(**{f"{p}tpoprofile__college": college})
    )


def _scoped_querysets(start_dt, end_dt, college=None):
    """Build college-scoped querysets filtered inside [start_dt, end_dt]."""
    exams_qs = Exam.objects.filter(created_at__range=(start_dt, end_dt)).select_related('domain', 'created_by')
    sched_exams_qs = ScheduledExam.objects.filter(created_at__range=(start_dt, end_dt)).select_related(
        'exam', 'exam__domain', 'college', 'course'
    )
    pre_qs = PreAssessmentExam.objects.filter(created_at__range=(start_dt, end_dt)).select_related(
        'exam', 'exam__domain', 'created_by'
    )
    practice_qs = PracticeTest.objects.filter(created_at__range=(start_dt, end_dt)).select_related('domain')
    sched_practice_qs = ScheduledPracticeTest.objects.filter(created_at__range=(start_dt, end_dt)).select_related(
        'practice_test', 'practice_test__domain', 'college', 'course'
    )
    exam_results_qs = ExamResult.objects.filter(submitted_at__range=(start_dt, end_dt)).select_related(
        'student', 'student__user', 'student__college', 'student__course',
        'exam', 'scheduled_exam', 'scheduled_exam__college', 'pre_assessment'
    )
    practice_results_qs = PracticeResult.objects.filter(submitted_at__range=(start_dt, end_dt)).select_related(
        'student', 'student__user', 'student__college', 'student__course', 'practice_test'
    )
    students_qs = StudentProfile.objects.filter(created_at__range=(start_dt, end_dt)).select_related(
        'user', 'college', 'course', 'section'
    )
    logs_qs = UserActivityLog.objects.filter(created_at__range=(start_dt, end_dt)).select_related('user')

    start_d = _local_date(start_dt)
    end_d = _local_date(end_dt)
    sessions_qs = SessionSchedule.objects.filter(date__range=(start_d, end_d)).select_related(
        'college', 'course', 'section', 'domain', 'module', 'trainer', 'trainer__user'
    )
    attendance_qs = AttendanceRecord.objects.filter(session__date__range=(start_d, end_d)).select_related(
        'session', 'session__college'
    )
    reports_qs = TrainerSessionReport.objects.filter(date__range=(start_d, end_d)).select_related(
        'college', 'course', 'domain', 'trainer', 'trainer__user'
    )
    feedback_qs = StudentFeedback.objects.filter(date__range=(start_d, end_d)).select_related(
        'student', 'student__college'
    )

    if college is not None:
        col_name = college.name
        exams_qs = exams_qs.filter(
            Q(created_by__college_admin_profile__college=college)
            | Q(created_by__faculty_profile__college=college)
            | Q(schedules__college=college)
        ).distinct()
        sched_exams_qs = sched_exams_qs.filter(college=college)
        pre_qs = pre_qs.filter(
            Q(created_by__college_admin_profile__college=college)
            | Q(created_by__faculty_profile__college=college)
            | Q(results__student__college=college)
            | Q(results__candidate_college__iexact=col_name)
        ).distinct()
        sched_practice_qs = sched_practice_qs.filter(college=college)
        practice_qs = practice_qs.filter(schedules__college=college).distinct()
        exam_results_qs = exam_results_qs.filter(
            Q(student__college=college)
            | Q(scheduled_exam__college=college)
            | Q(candidate_college__iexact=col_name)
        )
        practice_results_qs = practice_results_qs.filter(student__college=college)
        students_qs = students_qs.filter(college=college)
        logs_qs = logs_qs.filter(
            Q(college_id=college.id) | _college_user_q(college, user_prefix='user')
        ).distinct()
        sessions_qs = sessions_qs.filter(college=college)
        attendance_qs = attendance_qs.filter(session__college=college)
        reports_qs = reports_qs.filter(college=college)
        feedback_qs = feedback_qs.filter(student__college=college)

    return {
        'exams': exams_qs,
        'scheduled_exams': sched_exams_qs,
        'pre_assessments': pre_qs,
        'practice_tests': practice_qs,
        'scheduled_practice_tests': sched_practice_qs,
        'exam_results': exam_results_qs,
        'practice_results': practice_results_qs,
        'students': students_qs,
        'logs': logs_qs,
        'sessions': sessions_qs,
        'attendance': attendance_qs,
        'trainer_reports': reports_qs,
        'student_feedback': feedback_qs,
    }


def _collect_window_metrics(start_dt, end_dt, college=None):
    """Compute standardized tracker counters for any datetime window."""
    qs = _scoped_querysets(start_dt, end_dt, college=college)

    regular_exams_created = qs['exams'].count()
    practice_created = qs['practice_tests'].count()
    exams_created = regular_exams_created + practice_created

    regular_scheduled = qs['scheduled_exams'].count()
    practice_scheduled = qs['scheduled_practice_tests'].count()
    pre_scheduled = qs['pre_assessments'].count()
    exams_scheduled = regular_scheduled + practice_scheduled + pre_scheduled

    exam_results = list(qs['exam_results'])
    practice_results = list(qs['practice_results'])

    taken_test_keys = set()
    taken_student_keys = set()
    for res in exam_results:
        if res.scheduled_exam_id:
            taken_test_keys.add(f"sched:{res.scheduled_exam_id}")
        elif res.pre_assessment_id:
            taken_test_keys.add(f"pre:{res.pre_assessment_id}")
        elif res.exam_id:
            taken_test_keys.add(f"exam:{res.exam_id}")
        else:
            taken_test_keys.add(f"title:{res.exam_title}")

        if res.student_id:
            taken_student_keys.add(f"stu:{res.student_id}")
        elif res.candidate_email:
            taken_student_keys.add(f"email:{res.candidate_email.strip().lower()}")
        else:
            taken_student_keys.add(f"anon:{res.pk}")

    for pr in practice_results:
        taken_test_keys.add(f"prac:{pr.practice_test_id or pr.practice_title}")
        taken_student_keys.add(f"stu:{pr.student_id}")

    students_registered = qs['students'].count()

    logs = list(qs['logs'])
    emails_sent = sum(
        1 for lg in logs if lg.action in ('verification_email_sent', 'password_reset_email_sent')
    )
    emails_failed = sum(
        1 for lg in logs if lg.action in ('verification_email_failed', 'password_reset_email_failed')
    )

    logged_pw_users = set()
    for lg in logs:
        if lg.action == 'set_password':
            logged_pw_users.add(lg.user_id or lg.email.lower())

    logged_login_count = 0
    logged_login_users = set()
    for lg in logs:
        if lg.action == 'login':
            logged_login_count += 1
            logged_login_users.add(lg.user_id or lg.email.lower())

    # Historical fallback for users verified/logged in before UserActivityLog was introduced
    users_qs = User.objects.all()
    if college is not None:
        users_qs = users_qs.filter(_college_user_q(college)).distinct()

    hist_verified_users = users_qs.filter(
        is_verified=True,
        date_joined__range=(start_dt, end_dt),
    ).values_list('id', flat=True)
    for uid in hist_verified_users:
        logged_pw_users.add(uid)

    hist_login_users = users_qs.filter(
        last_login__range=(start_dt, end_dt),
    ).values_list('id', flat=True)
    extra_hist_logins = 0
    for uid in hist_login_users:
        if uid not in logged_login_users:
            logged_login_users.add(uid)
            extra_hist_logins += 1

    sessions_scheduled = qs['sessions'].count()
    sessions_completed = qs['sessions'].filter(done=True).count()
    attendance_present = qs['attendance'].filter(status='Present').count()
    attendance_absent = qs['attendance'].filter(status='Absent').count()
    attendance_total = attendance_present + attendance_absent
    attendance_rate_pct = round((attendance_present / attendance_total) * 100, 1) if attendance_total else 0.0
    trainer_reports_submitted = qs['trainer_reports'].count()
    student_feedback_submitted = qs['student_feedback'].count()

    return {
        'exams_created': exams_created,
        'regular_exams_created': regular_exams_created,
        'practice_tests_created': practice_created,
        'exams_scheduled': exams_scheduled,
        'regular_scheduled': regular_scheduled,
        'practice_scheduled': practice_scheduled,
        'pre_assessments_scheduled': pre_scheduled,
        'exams_taken': len(taken_test_keys),
        'exam_submissions': len(exam_results) + len(practice_results),
        'students_taken': len(taken_student_keys),
        'students_registered': students_registered,
        'emails_sent': emails_sent,
        'emails_failed': emails_failed,
        'passwords_set': len(logged_pw_users),
        'logins': logged_login_count + extra_hist_logins,
        'unique_logins': len(logged_login_users),
        'sessions_scheduled': sessions_scheduled,
        'sessions_completed': sessions_completed,
        'attendance_present': attendance_present,
        'attendance_absent': attendance_absent,
        'attendance_rate_pct': attendance_rate_pct,
        'trainer_reports_submitted': trainer_reports_submitted,
        'student_feedback_submitted': student_feedback_submitted,
    }


def _result_type_label(res):
    if res.pre_assessment_id:
        return 'One-Time Assessment'
    if res.scheduled_exam_id:
        return 'Scheduled Exam'
    return 'Exam'


def build_admin_tracker_data(user, period='month', start_date=None, end_date=None, college_id=None):
    """Aggregate complete dashboard & Excel tracker payload for the requested window."""
    from college.permissions import get_user_college

    scoped_college = None
    if user and user.is_authenticated and user.role in ('college_admin', 'faculty'):
        scoped_college = get_user_college(user)
    elif college_id and str(college_id).strip().lower() not in ('', 'all'):
        scoped_college = College.objects.filter(id=college_id).first()

    rng = resolve_tracker_range(period=period, start_date_str=start_date, end_date_str=end_date)
    start_dt, end_dt = rng['start_dt'], rng['end_dt']
    qs = _scoped_querysets(start_dt, end_dt, college=scoped_college)

    summary = _collect_window_metrics(start_dt, end_dt, college=scoped_college)

    # All-time / comparison matrix across standard windows
    period_comparison = []
    for key, label in (
        ('day', 'Today (Day)'),
        ('week', 'Week (7 Days)'),
        ('month', 'Month (30 Days)'),
        ('3months', '3 Months (90 Days)'),
        ('6months', '6 Months (180 Days)'),
        ('1year', '1 Year (365 Days)'),
    ):
        p_rng = resolve_tracker_range(period=key)
        metrics = _collect_window_metrics(p_rng['start_dt'], p_rng['end_dt'], college=scoped_college)
        period_comparison.append({
            'period': key,
            'label': label,
            'start_date': p_rng['start_date'].isoformat(),
            'end_date': p_rng['end_date'].isoformat(),
            **metrics,
        })

    if rng['period'] == 'custom':
        period_comparison.append({
            'period': 'custom',
            'label': f"Custom ({rng['label']})",
            'start_date': rng['start_date'].isoformat(),
            'end_date': rng['end_date'].isoformat(),
            **summary,
        })

    # Daily breakdown buckets across selected window
    daily_buckets = defaultdict(lambda: {
        'exams_created': 0,
        'exams_scheduled': 0,
        'taken_tests': set(),
        'exam_submissions': 0,
        'students_taken_set': set(),
        'students_registered': 0,
        'emails_sent': 0,
        'passwords_set_users': set(),
        'logins': 0,
        'login_users_seen': set(),
        'sessions_scheduled': 0,
        'sessions_completed': 0,
        'attendance_present': 0,
        'attendance_absent': 0,
        'feedback_submitted': 0,
    })

    exams_list = list(qs['exams'])
    practice_tests_list = list(qs['practice_tests'])
    sched_exams_list = list(qs['scheduled_exams'])
    sched_practice_list = list(qs['scheduled_practice_tests'])
    pre_list = list(qs['pre_assessments'])
    exam_results_list = list(qs['exam_results'])
    practice_results_list = list(qs['practice_results'])
    students_list = list(qs['students'])
    logs_list = list(qs['logs'])
    sessions_list = list(qs['sessions'])
    attendance_list = list(qs['attendance'])
    reports_list = list(qs['trainer_reports'])
    feedback_list = list(qs['student_feedback'])

    for obj in exams_list:
        d = _local_date(obj.created_at)
        if d:
            daily_buckets[d]['exams_created'] += 1
    for obj in practice_tests_list:
        d = _local_date(obj.created_at)
        if d:
            daily_buckets[d]['exams_created'] += 1

    for obj in sched_exams_list:
        d = _local_date(obj.created_at)
        if d:
            daily_buckets[d]['exams_scheduled'] += 1
    for obj in sched_practice_list:
        d = _local_date(obj.created_at)
        if d:
            daily_buckets[d]['exams_scheduled'] += 1
    for obj in pre_list:
        d = _local_date(obj.created_at)
        if d:
            daily_buckets[d]['exams_scheduled'] += 1

    # Attempt counts per exam/schedule for Exams table
    sched_submission_counts = defaultdict(int)
    sched_unique_students = defaultdict(set)
    pre_submission_counts = defaultdict(int)
    pre_unique_students = defaultdict(set)
    exam_submission_counts = defaultdict(int)
    exam_unique_students = defaultdict(set)
    prac_submission_counts = defaultdict(int)
    prac_unique_students = defaultdict(set)

    students_taken_rows = []
    student_exam_counts = defaultdict(int)

    for res in exam_results_list:
        d = _local_date(res.submitted_at)
        stu_key = f"stu:{res.student_id}" if res.student_id else (
            f"email:{res.candidate_email.strip().lower()}" if res.candidate_email else f"anon:{res.pk}"
        )
        if res.student_id:
            student_exam_counts[res.student_id] += 1
        if d:
            daily_buckets[d]['exam_submissions'] += 1
            daily_buckets[d]['students_taken_set'].add(stu_key)
            if res.scheduled_exam_id:
                daily_buckets[d]['taken_tests'].add(f"sched:{res.scheduled_exam_id}")
            elif res.pre_assessment_id:
                daily_buckets[d]['taken_tests'].add(f"pre:{res.pre_assessment_id}")
            else:
                daily_buckets[d]['taken_tests'].add(f"exam:{res.exam_id or res.exam_title}")

        if res.scheduled_exam_id:
            sched_submission_counts[res.scheduled_exam_id] += 1
            sched_unique_students[res.scheduled_exam_id].add(stu_key)
        if res.pre_assessment_id:
            pre_submission_counts[res.pre_assessment_id] += 1
            pre_unique_students[res.pre_assessment_id].add(stu_key)
        if res.exam_id:
            exam_submission_counts[res.exam_id] += 1
            exam_unique_students[res.exam_id].add(stu_key)

        stu_prof = res.student
        stu_name = (
            (stu_prof.user.get_full_name() or stu_prof.user.first_name)
            if stu_prof and stu_prof.user else (res.candidate_name or 'Guest Candidate')
        )
        stu_email = (
            stu_prof.user.email if stu_prof and stu_prof.user else (res.candidate_email or '')
        )
        stu_usn = stu_prof.usn if stu_prof else (res.candidate_usn or '')
        stu_college = (
            stu_prof.college.name if stu_prof and stu_prof.college
            else (res.scheduled_exam.college.name if res.scheduled_exam and res.scheduled_exam.college else (res.candidate_college or ''))
        )
        stu_course = (
            stu_prof.course.name if stu_prof and stu_prof.course else (res.candidate_course or '')
        )
        stu_year = stu_prof.year if stu_prof else res.candidate_year
        stu_sem = stu_prof.semester if stu_prof else res.candidate_sem
        pct = round((res.marks_obtained / res.total_marks) * 100, 1) if res.total_marks else 0.0

        students_taken_rows.append({
            'submitted_at': _fmt_dt(res.submitted_at),
            'exam_title': res.exam_title,
            'assessment_type': _result_type_label(res),
            'student_name': stu_name,
            'usn': stu_usn,
            'email': stu_email,
            'college': stu_college,
            'course': stu_course,
            'year_sem': f"Y{stu_year} / S{stu_sem}" if (stu_year or stu_sem) else '',
            'score': f"{res.marks_obtained:g} / {res.total_marks:g}",
            'percentage': pct,
            'status': res.submission_status,
        })

    for pr in practice_results_list:
        d = _local_date(pr.submitted_at)
        stu_key = f"stu:{pr.student_id}"
        student_exam_counts[pr.student_id] += 1
        if d:
            daily_buckets[d]['exam_submissions'] += 1
            daily_buckets[d]['students_taken_set'].add(stu_key)
            daily_buckets[d]['taken_tests'].add(f"prac:{pr.practice_test_id or pr.practice_title}")
        if pr.practice_test_id:
            prac_submission_counts[pr.practice_test_id] += 1
            prac_unique_students[pr.practice_test_id].add(stu_key)

        stu_prof = pr.student
        pct = round((pr.marks_obtained / pr.total_marks) * 100, 1) if pr.total_marks else 0.0
        students_taken_rows.append({
            'submitted_at': _fmt_dt(pr.submitted_at),
            'exam_title': pr.practice_title,
            'assessment_type': 'Practice Test',
            'student_name': stu_prof.user.get_full_name() or stu_prof.user.first_name,
            'usn': stu_prof.usn,
            'email': stu_prof.user.email,
            'college': stu_prof.college.name if stu_prof.college else '',
            'course': stu_prof.course.name if stu_prof.course else '',
            'year_sem': f"Y{stu_prof.year} / S{stu_prof.semester}",
            'score': f"{pr.marks_obtained:g} / {pr.total_marks:g}",
            'percentage': pct,
            'status': 'submitted',
        })

    for st in students_list:
        d = _local_date(st.created_at)
        if d:
            daily_buckets[d]['students_registered'] += 1

    # Auth activity aggregation (range logs + per-user lookup for registered students table)
    logs_rows = []
    seen_hist_login_uids = set()
    for lg in logs_list:
        d = _local_date(lg.created_at)
        if d:
            if lg.action in ('verification_email_sent', 'password_reset_email_sent'):
                daily_buckets[d]['emails_sent'] += 1
            elif lg.action == 'set_password':
                daily_buckets[d]['passwords_set_users'].add(lg.user_id or lg.email.lower())
            elif lg.action == 'login':
                daily_buckets[d]['logins'] += 1
                if lg.user_id:
                    seen_hist_login_uids.add(lg.user_id)
                daily_buckets[d]['login_users_seen'].add(lg.user_id or lg.email.lower())

        logs_rows.append({
            'timestamp': _fmt_dt(lg.created_at),
            'action': lg.action,
            'action_label': ACTION_LABELS.get(lg.action, lg.action),
            'email': lg.email,
            'full_name': lg.full_name or (lg.user.first_name if lg.user else ''),
            'role': lg.role,
            'college': lg.college_name,
            'status': lg.status,
            'details': lg.details,
            'ip_address': lg.ip_address or '',
        })

    # Include historical user verification / last_login events inside range if not already logged
    users_qs = User.objects.all()
    if scoped_college is not None:
        users_qs = users_qs.filter(_college_user_q(scoped_college)).distinct()

    for uid, email_val, first_name, role_val, joined_dt, last_login_dt, is_ver in users_qs.values_list(
        'id', 'email', 'first_name', 'role', 'date_joined', 'last_login', 'is_verified'
    ):
        if is_ver and joined_dt and start_dt <= joined_dt <= end_dt:
            d_join = _local_date(joined_dt)
            if d_join:
                daily_buckets[d_join]['passwords_set_users'].add(uid)
        if last_login_dt and start_dt <= last_login_dt <= end_dt and uid not in seen_hist_login_uids:
            d_login = _local_date(last_login_dt)
            if d_login:
                daily_buckets[d_login]['logins'] += 1
                daily_buckets[d_login]['login_users_seen'].add(uid)
            logs_rows.append({
                'timestamp': _fmt_dt(last_login_dt),
                'action': 'login',
                'action_label': 'User Login (Last Recorded)',
                'email': email_val,
                'full_name': first_name,
                'role': role_val,
                'college': scoped_college.name if scoped_college else '',
                'status': 'success',
                'details': 'Recorded via User.last_login',
                'ip_address': '',
            })

    # Training sessions, attendance & feedback daily aggregation
    session_att_counts = defaultdict(lambda: {'present': 0, 'absent': 0})
    for att in attendance_list:
        d_att = att.session.date if att.session else None
        if att.status == 'Present':
            session_att_counts[att.session_id]['present'] += 1
            if d_att:
                daily_buckets[d_att]['attendance_present'] += 1
        else:
            session_att_counts[att.session_id]['absent'] += 1
            if d_att:
                daily_buckets[d_att]['attendance_absent'] += 1

    report_keys = {
        (rp.date, rp.college_id, rp.course_id, rp.semester, rp.year, rp.trainer_id)
        for rp in reports_list
    }
    session_feedback_counts = defaultdict(int)
    if sessions_list:
        for sid in SessionTrainerFeedback.objects.filter(
            session_id__in=[s.id for s in sessions_list]
        ).values_list('session_id', flat=True):
            session_feedback_counts[sid] += 1

    for s in sessions_list:
        daily_buckets[s.date]['sessions_scheduled'] += 1
        if s.done:
            daily_buckets[s.date]['sessions_completed'] += 1

    for fb in feedback_list:
        daily_buckets[fb.date]['feedback_submitted'] += 1

    sessions_rows = []
    for s in sessions_list:
        ac = session_att_counts[s.id]
        tot_att = ac['present'] + ac['absent']
        att_pct = round((ac['present'] / tot_att) * 100, 1) if tot_att else 0.0
        has_report = (s.date, s.college_id, s.course_id, s.semester, s.year, s.trainer_id) in report_keys
        trainer_name = (
            (s.trainer.user.get_full_name() or s.trainer.user.first_name)
            if s.trainer and s.trainer.user else 'Unassigned'
        )
        sessions_rows.append({
            'date': s.date.strftime('%d %b %Y'),
            'slot': f"Slot {s.slot_no}",
            'college': s.college.name if s.college else '',
            'class_label': f"{s.course.name if s.course else ''} Y{s.year}S{s.semester} ({s.section.name if s.section else ''})",
            'domain_module': f"{s.domain.domain_name if s.domain else ''}" + (f" / {s.module.module_name}" if s.module else ''),
            'trainer': trainer_name,
            'session_status': 'Completed' if s.done else 'Pending',
            'present': ac['present'],
            'absent': ac['absent'],
            'attendance_pct': att_pct,
            'report_status': 'Submitted' if has_report else 'Pending',
            'feedback_count': session_feedback_counts.get(s.id, 0),
        })

    # Daily breakdown sorted chronologically
    all_dates = []
    cur_d = rng['start_date']
    while cur_d <= rng['end_date']:
        b = daily_buckets[cur_d]
        all_dates.append({
            'date': cur_d.isoformat(),
            'date_label': cur_d.strftime('%d %b %Y'),
            'exams_created': b['exams_created'],
            'exams_scheduled': b['exams_scheduled'],
            'exams_taken': len(b['taken_tests']),
            'exam_submissions': b['exam_submissions'],
            'students_taken': len(b['students_taken_set']),
            'students_registered': b['students_registered'],
            'emails_sent': b['emails_sent'],
            'passwords_set': len(b['passwords_set_users']),
            'logins': b['logins'],
            'sessions_scheduled': b['sessions_scheduled'],
            'sessions_completed': b['sessions_completed'],
            'attendance_present': b['attendance_present'],
            'attendance_absent': b['attendance_absent'],
            'feedback_submitted': b['feedback_submitted'],
        })
        cur_d += timedelta(days=1)

    # Exams Created & Scheduled rows
    exams_rows = []
    for ex in exams_list:
        exams_rows.append({
            'category': 'Exam Created',
            'title': ex.title,
            'domain': ex.domain.domain_name if ex.domain else '',
            'college': scoped_college.name if scoped_college else 'All / Creator Scope',
            'course_target': f"{ex.duration_minutes} min | {ex.max_marks:g} Marks",
            'timestamp': _fmt_dt(ex.created_at),
            'schedule_window': '-',
            'status': 'Created',
            'students_taken': len(exam_unique_students.get(ex.id, set())),
            'submissions': exam_submission_counts.get(ex.id, 0),
        })
    for se in sched_exams_list:
        exams_rows.append({
            'category': 'Exam Scheduled',
            'title': se.exam.title if se.exam else 'Exam',
            'domain': se.exam.domain.domain_name if se.exam and se.exam.domain else '',
            'college': se.college.name if se.college else '',
            'course_target': f"{se.course.name if se.course else ''} Y{se.year}S{se.semester}" + (
                f" ({se.section})" if se.section else ''
            ),
            'timestamp': _fmt_dt(se.created_at),
            'schedule_window': f"{_fmt_dt(se.start_datetime)} -> {_fmt_dt(se.end_datetime)}",
            'status': se.status,
            'students_taken': len(sched_unique_students.get(se.id, set())),
            'submissions': sched_submission_counts.get(se.id, 0),
        })
    for pre in pre_list:
        exams_rows.append({
            'category': 'One-Time Assessment',
            'title': f"{pre.exam.title} ({pre.code})" if pre.exam else pre.code,
            'domain': pre.exam.domain.domain_name if pre.exam and pre.exam.domain else '',
            'college': scoped_college.name if scoped_college else 'Open / Link Code',
            'course_target': 'Registration Assessment',
            'timestamp': _fmt_dt(pre.created_at),
            'schedule_window': (
                f"{_fmt_dt(pre.start_datetime)} -> {_fmt_dt(pre.end_datetime)}"
                if (pre.start_datetime or pre.end_datetime) else 'Always Active'
            ),
            'status': 'Active' if pre.is_active else 'Inactive',
            'students_taken': len(pre_unique_students.get(pre.id, set())),
            'submissions': pre_submission_counts.get(pre.id, 0),
        })
    for pt in practice_tests_list:
        exams_rows.append({
            'category': 'Practice Test Created',
            'title': pt.title,
            'domain': pt.domain.domain_name if pt.domain else '',
            'college': scoped_college.name if scoped_college else 'All',
            'course_target': f"{pt.duration_minutes} min | {pt.max_marks:g} Marks",
            'timestamp': _fmt_dt(pt.created_at),
            'schedule_window': '-',
            'status': 'Created',
            'students_taken': len(prac_unique_students.get(pt.id, set())),
            'submissions': prac_submission_counts.get(pt.id, 0),
        })
    for sp in sched_practice_list:
        exams_rows.append({
            'category': 'Practice Test Scheduled',
            'title': sp.practice_test.title if sp.practice_test else 'Practice Test',
            'domain': sp.practice_test.domain.domain_name if sp.practice_test and sp.practice_test.domain else '',
            'college': sp.college.name if sp.college else '',
            'course_target': f"{sp.course.name if sp.course else ''} Y{sp.year}S{sp.semester}",
            'timestamp': _fmt_dt(sp.created_at),
            'schedule_window': f"{_fmt_dt(sp.start_datetime)} -> {_fmt_dt(sp.end_datetime)}",
            'status': 'Scheduled',
            'students_taken': len(prac_unique_students.get(sp.practice_test_id, set())),
            'submissions': prac_submission_counts.get(sp.practice_test_id, 0),
        })

    # Helper to compute auth/onboarding row consistently for range students & pending follow-up
    def _build_auth_student_rows(target_profiles):
        uids = [st.user_id for st in target_profiles if st.user_id]
        log_map = defaultdict(lambda: {
            'email_sent_at': None,
            'email_status': 'Not Logged',
            'password_set_at': None,
            'login_count': 0,
        })
        if uids:
            for uid, action_val, created_val, status_val in UserActivityLog.objects.filter(
                user_id__in=uids
            ).order_by('created_at').values_list('user_id', 'action', 'created_at', 'status'):
                info = log_map[uid]
                if action_val in ('verification_email_sent', 'verification_email_failed'):
                    info['email_sent_at'] = created_val
                    info['email_status'] = 'Sent' if status_val == 'success' else 'Failed'
                elif action_val == 'set_password':
                    info['password_set_at'] = created_val
                elif action_val == 'login':
                    info['login_count'] += 1

        exam_cnt_map = defaultdict(int)
        if target_profiles:
            s_ids = [st.id for st in target_profiles]
            for sid in ExamResult.objects.filter(student_id__in=s_ids).values_list('student_id', flat=True):
                exam_cnt_map[sid] += 1
            for sid in PracticeResult.objects.filter(student_id__in=s_ids).values_list('student_id', flat=True):
                exam_cnt_map[sid] += 1

        rows_out = []
        for st in target_profiles:
            u = st.user
            info = log_map[u.id]
            password_is_set = bool(u.is_verified or u.has_usable_password())
            login_cnt = info['login_count'] if info['login_count'] else (1 if u.last_login else 0)
            email_status = info['email_status'] if info['email_sent_at'] else ('Verified' if u.is_verified else 'Pending')

            if info['email_status'] == 'Failed' and not u.is_verified:
                auth_bucket = 'email_failed'
                onboarding_status = 'Email Failed'
            elif not u.is_verified or not password_is_set:
                auth_bucket = 'pending_verification'
                onboarding_status = 'Pending Verification'
            elif not u.is_active:
                auth_bucket = 'inactive'
                onboarding_status = 'Inactive'
            elif login_cnt == 0 and not u.last_login:
                auth_bucket = 'never_logged_in'
                onboarding_status = 'Never Logged In'
            else:
                auth_bucket = 'verified_active'
                onboarding_status = 'Verified & Logged In'

            rows_out.append({
                'user_id': str(u.id),
                'student_name': u.get_full_name() or u.first_name,
                'usn': st.usn,
                'email': u.email,
                'mobile': str(u.mobile_number or ''),
                'college': st.college.name if st.college else '',
                'course': st.course.name if st.course else '',
                'year_sem_sec': f"Y{st.year} / S{st.semester}" + (f" / {st.section.name}" if st.section else ''),
                'batch_year': st.batch_year,
                'registered_at': _fmt_dt(st.created_at),
                'email_status': email_status,
                'email_sent_at': _fmt_dt(info['email_sent_at']),
                'password_set': 'Yes' if password_is_set else 'No',
                'password_set_at': _fmt_dt(info['password_set_at']) or ('Verified (Historical)' if u.is_verified else ''),
                'is_active': 'Yes' if u.is_active else 'No',
                'login_count': login_cnt,
                'last_login': _fmt_dt(u.last_login),
                'exams_taken': exam_cnt_map.get(st.id, 0),
                'auth_bucket': auth_bucket,
                'onboarding_status': onboarding_status,
                'can_resend_verification': (not u.is_verified and not u.is_active),
            })
        return rows_out

    registered_students_rows = _build_auth_student_rows(students_list)

    # All-time scoped students needing onboarding/auth follow-up
    followup_qs = StudentProfile.objects.filter(is_current=True).select_related(
        'user', 'college', 'course', 'section'
    ).order_by('-created_at')
    if scoped_college is not None:
        followup_qs = followup_qs.filter(college=scoped_college)
    all_auth_students_rows = _build_auth_student_rows(list(followup_qs))
    pending_auth_rows = [
        r for r in all_auth_students_rows
        if r['auth_bucket'] in ('pending_verification', 'email_failed', 'never_logged_in', 'inactive')
    ]
    auth_summary = {
        'pending_verification': sum(1 for r in all_auth_students_rows if r['auth_bucket'] == 'pending_verification'),
        'email_failed': sum(1 for r in all_auth_students_rows if r['auth_bucket'] == 'email_failed'),
        'never_logged_in': sum(1 for r in all_auth_students_rows if r['auth_bucket'] == 'never_logged_in'),
        'verified_active': sum(1 for r in all_auth_students_rows if r['auth_bucket'] == 'verified_active'),
        'total_followup': len(pending_auth_rows),
    }

    colleges_list = []
    if not (user and user.is_authenticated and user.role in ('college_admin', 'faculty')):
        colleges_list = [{'id': str(c.id), 'name': c.name} for c in College.objects.order_by('name')]

    # Enrichment rates inside summary
    avg_score_pct = (
        round(sum(r['percentage'] for r in students_taken_rows) / len(students_taken_rows), 1)
        if students_taken_rows else 0.0
    )
    total_students_all_time = (
        StudentProfile.objects.filter(college=scoped_college).count()
        if scoped_college is not None else StudentProfile.objects.count()
    )
    reg_denom = summary['students_registered'] or total_students_all_time or 0
    summary['avg_score_pct'] = avg_score_pct
    summary['total_students_all_time'] = total_students_all_time
    summary['verification_rate_pct'] = round(
        min((summary['passwords_set'] / reg_denom) * 100, 100.0), 1
    ) if reg_denom else 0.0
    summary['login_rate_pct'] = round(
        min((summary['unique_logins'] / reg_denom) * 100, 100.0), 1
    ) if reg_denom else 0.0

    # Per-college breakdown for the selected period
    target_colleges = [scoped_college] if scoped_college is not None else list(College.objects.order_by('name'))
    col_buckets = {
        c.name: {
            'college_id': str(c.id),
            'college_name': c.name,
            'total_students_all_time': 0,
            'students_registered': 0,
            'emails_sent': 0,
            'passwords_set': set(),
            'logins': 0,
            'exams_scheduled': 0,
            'taken_tests': set(),
            'students_taken_set': set(),
            'submissions': 0,
            'score_sum': 0.0,
        }
        for c in target_colleges
    }
    all_col_counts = defaultdict(int)
    for cname in StudentProfile.objects.filter(
        college__in=target_colleges, is_current=True
    ).values_list('college__name', flat=True):
        all_col_counts[cname] += 1
    for cname, b in col_buckets.items():
        b['total_students_all_time'] = all_col_counts.get(cname, 0)

    feature_fields = (
        'enable_exams', 'enable_practice_tests', 'enable_pre_assessment',
        'enable_materials', 'enable_compiler', 'enable_company_prep',
        'enable_resumes', 'enable_tpo', 'enable_trainer_sessions', 'enable_attendance',
    )
    college_licensing = {}
    for c in target_colleges:
        fa = CollegeFeatureAccess.get_for_college(c)
        end_d = fa._get_end_date()
        max_seats = fa.max_students
        used_seats = all_col_counts.get(c.name, 0)
        seat_usage_pct = round(min((used_seats / max_seats) * 100, 100.0), 1) if max_seats else 0.0
        enabled_modules = sum(1 for fld in feature_fields if getattr(fa, fld, False))
        college_licensing[c.name] = {
            'subscription_status': fa.subscription_status.title(),
            'subscription_valid': 'Valid' if fa.is_subscription_valid() else 'Blocked',
            'subscription_end': end_d.strftime('%d %b %Y') if end_d else 'Perpetual',
            'days_remaining': fa.days_remaining if fa.days_remaining is not None else 'Unlimited',
            'max_students': max_seats,
            'seat_usage': f"{used_seats} / {max_seats}" if max_seats else f"{used_seats} / Unlimited",
            'seat_usage_pct': seat_usage_pct,
            'enabled_modules': f"{enabled_modules} / {len(feature_fields)}",
        }

    for st in students_list:
        cname = st.college.name if st.college else ''
        if cname in col_buckets:
            col_buckets[cname]['students_registered'] += 1

    for se in sched_exams_list:
        cname = se.college.name if se.college else ''
        if cname in col_buckets:
            col_buckets[cname]['exams_scheduled'] += 1
    for sp in sched_practice_list:
        cname = sp.college.name if sp.college else ''
        if cname in col_buckets:
            col_buckets[cname]['exams_scheduled'] += 1

    for r in students_taken_rows:
        cname = r['college']
        if cname in col_buckets:
            b = col_buckets[cname]
            b['submissions'] += 1
            b['score_sum'] += float(r['percentage'] or 0)
            b['taken_tests'].add(f"{r['assessment_type']}:{r['exam_title']}")
            b['students_taken_set'].add(r['email'] or r['usn'] or r['student_name'])

    for r in logs_rows:
        cname = r['college']
        if cname in col_buckets:
            b = col_buckets[cname]
            if r['action'] in ('verification_email_sent', 'password_reset_email_sent'):
                b['emails_sent'] += 1
            elif r['action'] == 'set_password':
                b['passwords_set'].add(r['email'].lower())
            elif r['action'] == 'login':
                b['logins'] += 1

    college_sessions_counts = defaultdict(lambda: {'scheduled': 0, 'completed': 0})
    for s in sessions_list:
        if s.college:
            college_sessions_counts[s.college.name]['scheduled'] += 1
            if s.done:
                college_sessions_counts[s.college.name]['completed'] += 1

    college_breakdown = []
    for cname, b in col_buckets.items():
        subs = b['submissions']
        lic = college_licensing.get(cname, {})
        csess = college_sessions_counts[cname]
        college_breakdown.append({
            'college_id': b['college_id'],
            'college_name': cname,
            'subscription_status': lic.get('subscription_status', 'Active'),
            'subscription_end': lic.get('subscription_end', 'Perpetual'),
            'seat_usage': lic.get('seat_usage', f"{b['total_students_all_time']} / Unlimited"),
            'seat_usage_pct': lic.get('seat_usage_pct', 0.0),
            'enabled_modules': lic.get('enabled_modules', '10 / 10'),
            'total_students_all_time': b['total_students_all_time'],
            'students_registered': b['students_registered'],
            'emails_sent': b['emails_sent'],
            'passwords_set': len(b['passwords_set']),
            'logins': b['logins'],
            'exams_scheduled': b['exams_scheduled'],
            'exams_taken': len(b['taken_tests']),
            'students_taken': len(b['students_taken_set']),
            'submissions': subs,
            'avg_score_pct': round(b['score_sum'] / subs, 1) if subs else 0.0,
            'sessions_scheduled': csess['scheduled'],
            'sessions_completed': csess['completed'],
        })

    return {
        'period': rng['period'],
        'period_label': rng['label'],
        'start_date': rng['start_date'].isoformat(),
        'end_date': rng['end_date'].isoformat(),
        'college_name': scoped_college.name if scoped_college else 'All Colleges',
        'college_id': str(scoped_college.id) if scoped_college else 'all',
        'colleges': colleges_list,
        'summary': summary,
        'auth_summary': auth_summary,
        'period_comparison': period_comparison,
        'daily_breakdown': all_dates,
        'college_breakdown': college_breakdown,
        'sessions_list': sessions_rows,
        'exams_list': exams_rows,
        'students_taken_list': students_taken_rows,
        'registered_students_list': registered_students_rows,
        'pending_auth_list': pending_auth_rows,
        'auth_logs_list': logs_rows,
    }


def _auto_fit_columns(ws, min_width=12, max_width=44):
    for col_idx, column_cells in enumerate(ws.columns, start=1):
        max_len = 0
        for cell in column_cells:
            val = '' if cell.value is None else str(cell.value)
            if val.startswith('='):
                val = '00000'
            max_len = max(max_len, len(val))
        ws.column_dimensions[get_column_letter(col_idx)].width = min(max(max_len + 3, min_width), max_width)


def _write_table_sheet(wb, title, subtitle, headers, rows, sum_cols=None, status_cols=None, sheet_title=None):
    ws = wb.create_sheet(title=(sheet_title or title)[:31])
    header_fill = PatternFill(start_color='008037', end_color='008037', fill_type='solid')
    header_font = Font(name='Calibri', size=11, bold=True, color='FFFFFF')
    title_font = Font(name='Calibri', size=14, bold=True, color='008037')
    sub_font = Font(name='Calibri', size=10, italic=True, color='475569')
    zebra_fill = PatternFill(start_color='F8FAFC', end_color='F8FAFC', fill_type='solid')
    total_fill = PatternFill(start_color='ECFDF5', end_color='ECFDF5', fill_type='solid')
    ok_fill = PatternFill(start_color='DCFCE7', end_color='DCFCE7', fill_type='solid')
    ok_font = Font(name='Calibri', size=10, bold=True, color='008037')
    warn_fill = PatternFill(start_color='FEE2E2', end_color='FEE2E2', fill_type='solid')
    warn_font = Font(name='Calibri', size=10, bold=True, color='B91C1C')
    bold_font = Font(name='Calibri', size=10.5, bold=True, color='0F172A')
    body_font = Font(name='Calibri', size=10, color='0F172A')
    thin_border = Border(
        left=Side(style='thin', color='CBD5E1'),
        right=Side(style='thin', color='CBD5E1'),
        top=Side(style='thin', color='CBD5E1'),
        bottom=Side(style='thin', color='CBD5E1'),
    )

    last_col = get_column_letter(max(len(headers), 1))
    ws.merge_cells(f'A1:{last_col}1')
    ws['A1'] = title
    ws['A1'].font = title_font
    ws['A1'].alignment = Alignment(horizontal='left', vertical='center')
    ws.row_dimensions[1].height = 24

    ws.merge_cells(f'A2:{last_col}2')
    ws['A2'] = subtitle
    ws['A2'].font = sub_font
    ws['A2'].alignment = Alignment(horizontal='left', vertical='center')
    ws.row_dimensions[2].height = 18

    header_row = 4
    for c_idx, h in enumerate(headers, start=1):
        cell = ws.cell(row=header_row, column=c_idx, value=h)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
        cell.border = thin_border
    ws.row_dimensions[header_row].height = 24
    ws.freeze_panes = f'A{header_row + 1}'

    ok_tokens = {
        'yes', 'sent', 'verified', 'submitted', 'success', 'completed',
        'active', 'started', 'created', 'scheduled', 'valid', 'verified & logged in',
        'pass', 'improved',
    }
    warn_tokens = {
        'no', 'failed', 'accidental_submit', 'inactive', 'suspicious',
        'expired', 'paused', 'blocked', 'email failed', 'pending verification', 'never logged in',
        'fail', 'declined', 'not taken', 'not registered',
    }

    r_idx = header_row + 1
    for row_num, row_vals in enumerate(rows):
        for c_idx, raw_val in enumerate(row_vals, start=1):
            val = (
                raw_val
                if raw_val is None or isinstance(raw_val, (str, int, float, bool, date, datetime, time, timedelta))
                else str(raw_val)
            )
            cell = ws.cell(row=r_idx, column=c_idx, value=val)
            cell.font = body_font
            cell.border = thin_border
            cell.alignment = Alignment(
                horizontal='center' if isinstance(val, (int, float)) or (status_cols and c_idx in status_cols) else 'left',
                vertical='center',
                wrap_text=True,
            )
            if row_num % 2 == 1:
                cell.fill = zebra_fill
            if status_cols and c_idx in status_cols:
                tok = str(val or '').strip().lower()
                if tok in ok_tokens:
                    cell.fill = ok_fill
                    cell.font = ok_font
                elif tok in warn_tokens:
                    cell.fill = warn_fill
                    cell.font = warn_font
        r_idx += 1

    if sum_cols and rows:
        ws.cell(row=r_idx, column=1, value='TOTAL').font = bold_font
        ws.cell(row=r_idx, column=1).fill = total_fill
        ws.cell(row=r_idx, column=1).border = thin_border
        for c_idx in range(2, len(headers) + 1):
            cell = ws.cell(row=r_idx, column=c_idx)
            cell.fill = total_fill
            cell.border = thin_border
            cell.font = bold_font
            if c_idx in sum_cols:
                col_let = get_column_letter(c_idx)
                cell.value = f'=SUM({col_let}{header_row + 1}:{col_let}{r_idx - 1})'
                cell.alignment = Alignment(horizontal='center', vertical='center')

    ws.page_setup.orientation = ws.ORIENTATION_LANDSCAPE
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    _auto_fit_columns(ws)
    return ws


def build_admin_tracker_workbook(tracker_data):
    """Build multi-sheet Excel (.xlsx) workbook from build_admin_tracker_data()."""
    wb = openpyxl.Workbook()
    default_ws = wb.active

    subtitle = (
        f"Scope: {tracker_data['college_name']}  |  Period: {tracker_data['period_label']}  "
        f"({tracker_data['start_date']} to {tracker_data['end_date']})  |  "
        f"Generated: {_fmt_dt(timezone.now())}"
    )

    # 1. Summary & Multi-Period Comparison (Day / Week / Month / 3M / 6M / 1Y / Custom)
    comp = tracker_data['period_comparison']
    metric_specs = [
        ('Exams Created (Total)', 'exams_created'),
        ('  - Regular / Pre-Assessment Exams Created', 'regular_exams_created'),
        ('  - Practice Tests Created', 'practice_tests_created'),
        ('Exams Scheduled (Total)', 'exams_scheduled'),
        ('  - Regular Exams Scheduled', 'regular_scheduled'),
        ('  - Practice Tests Scheduled', 'practice_scheduled'),
        ('  - One-Time Assessments Created', 'pre_assessments_scheduled'),
        ('Exams Taken (Unique Tests Attempted)', 'exams_taken'),
        ('Total Exam Submissions', 'exam_submissions'),
        ('Unique Students Taken Exam', 'students_taken'),
        ('Students Registered', 'students_registered'),
        ('Emails Sent (Verification & Reset)', 'emails_sent'),
        ('Emails Failed', 'emails_failed'),
        ('Passwords Set / Accounts Verified', 'passwords_set'),
        ('User Logins (Events)', 'logins'),
        ('Unique Users Logged In', 'unique_logins'),
        ('Training Sessions Scheduled', 'sessions_scheduled'),
        ('Training Sessions Completed', 'sessions_completed'),
        ('Attendance Marked Present', 'attendance_present'),
        ('Attendance Marked Absent', 'attendance_absent'),
        ('Trainer Daily Reports Submitted', 'trainer_reports_submitted'),
        ('Student Feedback Entries', 'student_feedback_submitted'),
    ]
    comp_headers = ['Metric'] + [p['label'] for p in comp]
    comp_rows = [[m_label] + [p.get(m_key, 0) for p in comp] for m_label, m_key in metric_specs]
    summary_ws = _write_table_sheet(wb, 'Tracker Summary', subtitle, comp_headers, comp_rows)
    s_data = tracker_data.get('summary', {})
    a_data = tracker_data.get('auth_summary', {})
    rate_row = summary_ws.max_row + 2
    summary_ws.cell(row=rate_row, column=1, value='KEY PERFORMANCE INDICATORS & AUTH FOLLOW-UP').font = Font(
        name='Calibri', size=11, bold=True, color='008037'
    )
    for offset, (k_lbl, k_val) in enumerate((
        ('Total Registered Students (All-Time)', s_data.get('total_students_all_time', 0)),
        ('Average Exam Score (%)', f"{s_data.get('avg_score_pct', 0)}%"),
        ('Training Attendance Rate (%)', f"{s_data.get('attendance_rate_pct', 0)}%"),
        ('Password Set / Verification Rate (%)', f"{s_data.get('verification_rate_pct', 0)}%"),
        ('User Login Rate (%)', f"{s_data.get('login_rate_pct', 0)}%"),
        ('Pending Verification (All-Time Follow-Up)', a_data.get('pending_verification', 0)),
        ('Failed Verification Emails (Follow-Up)', a_data.get('email_failed', 0)),
        ('Verified But Never Logged In (Follow-Up)', a_data.get('never_logged_in', 0)),
    ), start=1):
        summary_ws.cell(row=rate_row + offset, column=1, value=k_lbl).font = Font(name='Calibri', size=10, bold=True)
        summary_ws.cell(row=rate_row + offset, column=2, value=k_val).font = Font(name='Calibri', size=10)
    _auto_fit_columns(summary_ws)

    # 2. Date-Wise Breakdown (each day in selected range)
    daily_headers = [
        'Date', 'Exams Created', 'Exams Scheduled', 'Exams Taken (Unique)',
        'Exam Submissions', 'Students Taken Exam', 'Students Registered',
        'Emails Sent', 'Passwords Set / Verified', 'Logins',
        'Sessions Sched', 'Sessions Done', 'Present', 'Absent', 'Feedback',
    ]
    daily_rows = [
        [
            d['date_label'], d['exams_created'], d['exams_scheduled'], d['exams_taken'],
            d['exam_submissions'], d['students_taken'], d['students_registered'],
            d['emails_sent'], d['passwords_set'], d['logins'],
            d.get('sessions_scheduled', 0), d.get('sessions_completed', 0),
            d.get('attendance_present', 0), d.get('attendance_absent', 0),
            d.get('feedback_submitted', 0),
        ]
        for d in tracker_data['daily_breakdown']
    ]
    _write_table_sheet(
        wb, 'Date-Wise Breakdown', subtitle, daily_headers, daily_rows,
        sum_cols={2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15},
    )

    # 3. College-Wise Breakdown (with Subscription & Seat Usage Overview)
    col_headers = [
        'College Name', 'Plan Status', 'Valid Till', 'Seat Usage', 'Modules Active',
        'Registered (Period)', 'Emails Sent', 'Passwords Set', 'Logins',
        'Exams Scheduled', 'Exams Taken', 'Students Taken', 'Submissions', 'Avg Score (%)',
        'Sessions Sched', 'Sessions Done',
    ]
    col_rows = [
        [
            r['college_name'], r.get('subscription_status', 'Active'), r.get('subscription_end', 'Perpetual'),
            r.get('seat_usage', str(r.get('total_students_all_time', 0))), r.get('enabled_modules', '10 / 10'),
            r['students_registered'], r['emails_sent'], r['passwords_set'], r['logins'],
            r['exams_scheduled'], r['exams_taken'], r['students_taken'], r['submissions'], r['avg_score_pct'],
            r.get('sessions_scheduled', 0), r.get('sessions_completed', 0),
        ]
        for r in tracker_data.get('college_breakdown', [])
    ]
    _write_table_sheet(
        wb, 'College-Wise Breakdown', subtitle, col_headers, col_rows,
        sum_cols={6, 7, 8, 9, 10, 11, 12, 13, 15, 16},
        status_cols={2},
    )

    # 4. Training Sessions, Attendance & Feedback
    sess_headers = [
        'Date', 'Slot', 'College', 'Class', 'Domain / Module', 'Trainer',
        'Session Status', 'Present', 'Absent', 'Attendance (%)', 'Trainer Report', 'Feedback Entries',
    ]
    sess_rows = [
        [
            r['date'], r['slot'], r['college'], r['class_label'], r['domain_module'], r['trainer'],
            r['session_status'], r['present'], r['absent'], r['attendance_pct'],
            r['report_status'], r['feedback_count'],
        ]
        for r in tracker_data.get('sessions_list', [])
    ]
    _write_table_sheet(
        wb, 'Sessions & Attendance', subtitle, sess_headers, sess_rows,
        sum_cols={8, 9, 12}, status_cols={7, 11},
    )

    # 5. Exams Created & Scheduled
    exams_headers = [
        'Category', 'Exam / Test Title', 'Domain', 'College', 'Target / Specs',
        'Created / Scheduled At', 'Exam Window', 'Status', 'Students Taken', 'Total Submissions',
    ]
    exams_rows = [
        [
            r['category'], r['title'], r['domain'], r['college'], r['course_target'],
            r['timestamp'], r['schedule_window'], r['status'], r['students_taken'], r['submissions'],
        ]
        for r in tracker_data['exams_list']
    ]
    _write_table_sheet(
        wb, 'Exams Created & Scheduled', subtitle, exams_headers, exams_rows,
        sum_cols={9, 10}, status_cols={8},
    )

    # 6. Students Who Took Exam
    taken_headers = [
        'Submitted At', 'Exam Title', 'Type', 'Student Name', 'USN', 'Email',
        'College', 'Course', 'Year / Sem', 'Score', 'Percentage (%)', 'Status',
    ]
    taken_rows = [
        [
            r['submitted_at'], r['exam_title'], r['assessment_type'], r['student_name'],
            r['usn'], r['email'], r['college'], r['course'], r['year_sem'],
            r['score'], r['percentage'], r['status'],
        ]
        for r in tracker_data['students_taken_list']
    ]
    _write_table_sheet(wb, 'Students Taken Exam', subtitle, taken_headers, taken_rows, status_cols={12})

    # 7 & 8. Registered Students & Pending Auth Follow-Up
    reg_headers = [
        'Student Name', 'USN', 'Email', 'Mobile Number', 'College', 'Course',
        'Year / Sem / Section', 'Batch Year', 'Registered At',
        'Verification Email Status', 'Email Sent At', 'Password Set',
        'Password Set At', 'Account Active', 'Login Count', 'Last Login At',
        'Exams Taken', 'Onboarding Status',
    ]

    def _map_reg_rows(items):
        return [
            [
                r['student_name'], r['usn'], r['email'], r['mobile'], r['college'], r['course'],
                r['year_sem_sec'], r['batch_year'], r['registered_at'],
                r['email_status'], r['email_sent_at'], r['password_set'],
                r['password_set_at'], r['is_active'], r['login_count'], r['last_login'],
                r['exams_taken'], r.get('onboarding_status', ''),
            ]
            for r in items
        ]

    _write_table_sheet(
        wb, 'Registered & Auth Status', subtitle, reg_headers,
        _map_reg_rows(tracker_data['registered_students_list']),
        status_cols={10, 12, 14, 18},
    )
    _write_table_sheet(
        wb, 'Pending Auth Follow-Up', subtitle, reg_headers,
        _map_reg_rows(tracker_data.get('pending_auth_list', [])),
        status_cols={10, 12, 14, 18},
    )

    # 9. Email, Login & Password Audit Logs
    log_headers = [
        'Timestamp', 'Activity', 'Email', 'Name', 'Role', 'College', 'Status', 'Details', 'IP Address',
    ]
    log_rows = [
        [
            r['timestamp'], r['action_label'], r['email'], r['full_name'],
            r['role'], r['college'], r['status'], r['details'], r['ip_address'],
        ]
        for r in tracker_data['auth_logs_list']
    ]
    _write_table_sheet(wb, 'Email Login Password Logs', subtitle, log_headers, log_rows, status_cols={7})

    wb.remove(default_ws)
    out = BytesIO()
    wb.save(out)
    out.seek(0)
    return out.getvalue()
