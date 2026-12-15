from collections import defaultdict
from io import BytesIO
import re
from statistics import median

import openpyxl
from django.db.models import Q
from django.utils import timezone

from admin_panel.tracker_service import _auto_fit_columns, _write_table_sheet
from college.models import College, Course, Section
from exam.models import Exam, ExamQuestion, ExamResult, ScheduledExam
from practicetest.models import PracticeQuestion, PracticeResult, PracticeTest, ScheduledPracticeTest
from pre_assessment.models import PreAssessmentExam
from student.models import StudentProfile


FINAL_SUBMISSION_STATUSES = (
    'submitted',
    'accidental_submit',
    'suspicious',
    'retaken',
    'retake_allowed',
)


def parse_compare_items(raw_items):
    """
    Parse comparison specs from JSON list or comma-separated `<type>:<id>` tokens.
    Preserves selection order while deduplicating `(type, test_id)` pairs.
    """
    import json

    items_out = []
    seen = set()

    if isinstance(raw_items, str):
        raw_str = raw_items.strip()
        if raw_str.startswith('['):
            try:
                parsed = json.loads(raw_str)
            except json.JSONDecodeError:
                parsed = []
        else:
            parsed = [part.strip() for part in raw_str.split(',') if part.strip()]
    elif isinstance(raw_items, list):
        parsed = raw_items
    else:
        parsed = []

    for entry in parsed:
        if isinstance(entry, dict):
            ttype = str(entry.get('type') or '').strip().lower()
            tid = str(entry.get('id') or '').strip()
        else:
            s = str(entry or '').strip()
            if ':' not in s:
                continue
            ttype, tid = [p.strip() for p in s.split(':', 1)]
            ttype = ttype.lower()

        if ttype in ('exam', 'practice', 'pre_assessment') and tid:
            key = (ttype, tid)
            if key not in seen:
                seen.add(key)
                items_out.append({'type': ttype, 'id': tid})

    return items_out


def _parse_csv_list(raw):
    if not raw:
        return []
    return [part.strip() for part in str(raw).split(',') if part.strip()]


def _filter_section_queryset(qs, college_id, course_ids, section_names, student_prefix='student'):
    if not section_names:
        return qs
    include_none = any(
        s.lower() in ('none', 'n/a', 'null', 'unassigned', 'no section')
        for s in section_names
    )
    named_sections = [
        s for s in section_names
        if s.lower() not in ('none', 'n/a', 'null', 'unassigned', 'no section')
    ]
    all_college_sections = set(
        Section.objects.filter(
            college_course_sections__college_course__college_id=college_id,
            college_course_sections__college_course__course_id__in=course_ids,
        ).values_list('name', flat=True)
    ) if (college_id and course_ids) else set()

    is_all_sections = bool(all_college_sections and set(named_sections).issuperset(all_college_sections))
    sec_name_field = f'{student_prefix}__section__name__in'
    sec_null_field = f'{student_prefix}__section__isnull'
    course_field = f'{student_prefix}__course_id__in'

    if is_all_sections or include_none:
        return qs.filter(Q(**{sec_name_field: named_sections}) | Q(**{sec_null_field: True}))
    if named_sections and course_ids and college_id:
        courses_without_sections = Course.objects.filter(id__in=course_ids).exclude(
            college_courses__college_course_sections__isnull=False,
            college_courses__college_id=college_id,
        ).values_list('id', flat=True)
        return qs.filter(
            Q(**{sec_name_field: named_sections})
            | Q(**{course_field: courses_without_sections, sec_null_field: True})
        )
    if named_sections:
        return qs.filter(**{sec_name_field: named_sections})
    return qs


def _dedupe_exam_results(results_qs):
    grouped = defaultdict(list)
    for r in results_qs:
        ident = r.student_id or (r.candidate_email or '').strip().lower() or r.pk
        grouped[ident].append(r)
    deduped = []
    for attempts in grouped.values():
        finals = [a for a in attempts if a.submission_status in FINAL_SUBMISSION_STATUSES]
        deduped.append(finals[0] if finals else attempts[0])
    return deduped


def _dedupe_practice_results(results_qs):
    grouped = defaultdict(list)
    for r in results_qs:
        grouped[r.student_id].append(r)
    return [attempts[0] for attempts in grouped.values()]


def _student_identity_key(student_profile=None, candidate_email='', candidate_usn=''):
    if student_profile is not None:
        return f"stu:{student_profile.id}"
    email_norm = str(candidate_email or '').strip().lower()
    if email_norm:
        return f"email:{email_norm}"
    usn_norm = str(candidate_usn or '').strip().upper()
    if usn_norm:
        return f"usn:{usn_norm}"
    return None


def _format_avg_duration(seconds_list):
    if not seconds_list:
        return '00:00'
    avg_secs = sum(seconds_list) / len(seconds_list)
    return f"{int(avg_secs // 60):02d}:{int(avg_secs % 60):02d}"


def student_matches_schedule_section(student, schedule_section_str):
    """Return True if student's section is targeted by a ScheduledExam.section comma-list."""
    raw = str(schedule_section_str or '').strip()
    if not raw:
        return True
    tokens = [tok.strip().lower() for tok in raw.split(',') if tok.strip()]
    if not tokens or 'all' in tokens or 'all sections' in tokens:
        return True
    st_sec = (student.section.name.strip().lower() if getattr(student, 'section', None) else '')
    if not st_sec:
        return any(tok in ('none', 'n/a', 'null', 'unassigned', 'no section') for tok in tokens)
    return st_sec in tokens


def unattempted_status_for_student(student):
    """Return 'Not Taken' if student set a usable password, otherwise 'Not Registered'."""
    user = getattr(student, 'user', None)
    return 'Not Taken' if (user and user.has_usable_password()) else 'Not Registered'


def get_scheduled_unattempted_students(
    ttype,
    obj_id,
    attempted_student_ids,
    college_id=None,
    course_ids=None,
    year_ids=None,
    semester_ids=None,
    section_names=None,
    submitted_date_from=None,
    submitted_date_to=None,
):
    """Find enrolled students targeted by a ScheduledExam / ScheduledPracticeTest who have not attempted it."""
    if ttype not in ('exam', 'practice') or not obj_id:
        return []

    if ttype == 'exam':
        sched_qs = ScheduledExam.objects.filter(exam_id=obj_id)
    else:
        sched_qs = ScheduledPracticeTest.objects.filter(practice_test_id=obj_id)

    if college_id:
        sched_qs = sched_qs.filter(college_id=college_id)
    if course_ids:
        sched_qs = sched_qs.filter(course_id__in=course_ids)
    if year_ids:
        sched_qs = sched_qs.filter(year__in=year_ids)
    if semester_ids:
        sched_qs = sched_qs.filter(semester__in=semester_ids)
    if submitted_date_from:
        sched_qs = sched_qs.filter(end_datetime__date__gte=submitted_date_from)
    if submitted_date_to:
        sched_qs = sched_qs.filter(start_datetime__date__lte=submitted_date_to)

    schedules = list(sched_qs)
    if not schedules:
        return []

    cohort_q = Q()
    for sc in schedules:
        cohort_q |= Q(
            college_id=sc.college_id,
            course_id=sc.course_id,
            year=sc.year,
            semester=sc.semester,
        )

    st_qs = (
        StudentProfile.objects
        .filter(is_current=True)
        .filter(cohort_q)
        .select_related('user', 'college', 'course', 'section')
        .order_by('usn', 'user__first_name')
    )
    if attempted_student_ids:
        st_qs = st_qs.exclude(id__in=attempted_student_ids)
    if section_names:
        include_none = any(s.lower() in ('none', 'n/a', 'null', 'unassigned', 'no section') for s in section_names)
        named_sections = [s for s in section_names if s.lower() not in ('none', 'n/a', 'null', 'unassigned', 'no section')]
        if include_none and named_sections:
            st_qs = st_qs.filter(Q(section__name__in=named_sections) | Q(section__isnull=True))
        elif include_none:
            st_qs = st_qs.filter(section__isnull=True)
        elif named_sections:
            st_qs = st_qs.filter(section__name__in=named_sections)

    unattempted = []
    seen_ids = set()
    for st in st_qs:
        if st.id in seen_ids:
            continue
        if ttype == 'exam':
            matches = any(
                sc.college_id == st.college_id
                and sc.course_id == st.course_id
                and sc.year == st.year
                and sc.semester == st.semester
                and student_matches_schedule_section(st, sc.section)
                for sc in schedules
            )
            if not matches:
                continue
        seen_ids.add(st.id)
        unattempted.append(st)
    return unattempted


def build_exam_comparison_data(
    user,
    items,
    college_id=None,
    course_raw='',
    year_raw='',
    semester_raw='',
    section_raw='',
    submitted_date_from=None,
    submitted_date_to=None,
):
    """
    Build side-by-side multi-exam comparison metrics, student comparison matrix,
    and detailed course/exam attempt breakdown for selected exams/practice tests/pre-assessments.
    """
    from college.permissions import get_user_college
    from admin_panel.views import (
        _format_question_time_map,
        _submission_mode_for_exam,
        _topic_analysis_for_exam_result,
    )

    if user and user.is_authenticated and user.role in ('college_admin', 'faculty'):
        user_col = get_user_college(user)
        if user_col:
            college_id = str(user_col.id)
    elif user and user.is_authenticated and user.role == 'tpo':
        from tpo.models import TpoProfile
        tpo_prof = TpoProfile.objects.filter(user=user).select_related('college').first()
        if tpo_prof and tpo_prof.college_id:
            college_id = str(tpo_prof.college_id)

    course_ids = _parse_csv_list(course_raw)
    year_ids = [int(y) for y in _parse_csv_list(year_raw) if y.isdigit()]
    semester_ids = [int(s) for s in _parse_csv_list(semester_raw) if s.isdigit()]
    section_names = _parse_csv_list(section_raw)

    college_name = (
        College.objects.filter(id=college_id).values_list('name', flat=True).first()
        if college_id else 'All Colleges'
    ) or 'All Colleges'
    course_names = list(Course.objects.filter(id__in=course_ids).values_list('name', flat=True)) if course_ids else []

    exam_metrics = []
    # Map canonical student identity -> student metadata & per-exam score dict
    student_records = {}
    # Allow cross-matching pre-assessment email/USN back to a registered StudentProfile row
    email_to_key = {}
    usn_to_key = {}
    topic_matrix = defaultdict(dict)  # topic_name -> {exam_key: {'earned': float, 'possible': float}}
    detailed_reports = defaultdict(list)  # exam_key -> list of detailed attempt dicts

    type_labels = {
        'exam': 'Exam',
        'practice': 'Practice Test',
        'pre_assessment': 'One-Time Assessment',
    }

    for slot_idx, item in enumerate(items):
        ttype = item['type']
        tid = item['id']
        exam_key = f"{ttype}:{tid}"
        attempts_rows = []
        exam_title = ''
        domain_name = 'General'
        max_marks = 0.0
        passing_marks = 0.0
        question_count = 0

        if ttype == 'exam':
            exam_obj = Exam.objects.filter(id=tid).select_related('domain').first()
            if not exam_obj:
                continue
            exam_title = exam_obj.title
            domain_name = getattr(exam_obj.domain, 'domain_name', 'General') or 'General'
            max_marks = float(exam_obj.max_marks or 0)
            passing_marks = float(exam_obj.passing_marks or 0)

            q_meta = {
                str(q['id']): {
                    'topic': (q.get('section_tag') or 'General').strip() or 'General',
                    'marks': float(q.get('marks') or 0),
                }
                for q in ExamQuestion.objects.filter(exam_id=exam_obj.id).values('id', 'section_tag', 'marks')
            }
            question_count = len(q_meta)

            qs = ExamResult.objects.filter(exam_id=exam_obj.id, pre_assessment__isnull=True)
            if college_id:
                qs = qs.filter(student__college_id=college_id)
            if course_ids:
                qs = qs.filter(student__course_id__in=course_ids)
            if year_ids:
                qs = qs.filter(student__year__in=year_ids)
            if semester_ids:
                qs = qs.filter(student__semester__in=semester_ids)
            if submitted_date_from:
                qs = qs.filter(submitted_at__date__gte=submitted_date_from)
            if submitted_date_to:
                qs = qs.filter(submitted_at__date__lte=submitted_date_to)
            qs = _filter_section_queryset(qs, college_id, course_ids, section_names)
            qs = qs.select_related('student', 'student__user', 'student__college', 'student__course', 'student__section', 'scheduled_exam').order_by('-submitted_at')
            deduped = _dedupe_exam_results(qs)

            for r in deduped:
                st = r.student
                pct = round((r.marks_obtained / r.total_marks) * 100.0, 2) if r.total_marks else 0.0
                status = 'Pass' if r.marks_obtained >= passing_marks else 'Fail'
                for q_item in (r.question_wise_breakdown or []):
                    if not isinstance(q_item, dict):
                        continue
                    qid = str(q_item.get('question_id') or '')
                    meta = q_meta.get(qid, {})
                    tname = (q_item.get('section_tag') or meta.get('topic') or domain_name).strip() or domain_name
                    poss = float(meta.get('marks') or q_item.get('max_marks') or 1.0)
                    earn = float(q_item.get('marks_awarded') or 0.0)
                    t_entry = topic_matrix[tname].setdefault(exam_key, {'earned': 0.0, 'possible': 0.0})
                    t_entry['earned'] += earn
                    t_entry['possible'] += poss
                attempted = int(getattr(r, 'attempted_questions', 0) or 0)
                detail_meta = {
                    'attempted': attempted,
                    'correct': int(getattr(r, 'correct_answers', 0) or 0),
                    'wrong': int(getattr(r, 'wrong_answers', 0) or 0),
                    'unattempted': max(question_count - attempted, 0),
                    'tab_switch_count': int(getattr(r, 'tab_switch_count', 0) or 0),
                    'time_spent_each_question': _format_question_time_map(getattr(r, 'question_time_map', {}) or {}),
                    'submission_mode': _submission_mode_for_exam(r),
                    'topic_analysis': _topic_analysis_for_exam_result(r, q_meta).get('text', '-'),
                }
                attempts_rows.append((r, st, pct, status, detail_meta))

        elif ttype == 'practice':
            prac_obj = PracticeTest.objects.filter(id=tid).select_related('domain').first()
            if not prac_obj:
                continue
            exam_title = prac_obj.title
            domain_name = getattr(prac_obj.domain, 'domain_name', 'General') or 'General'
            max_marks = float(prac_obj.max_marks or 0)
            passing_marks = float(prac_obj.passing_marks or 0)
            question_count = PracticeQuestion.objects.filter(practice_test_id=prac_obj.id).count()

            qs = PracticeResult.objects.filter(practice_test_id=prac_obj.id)
            if college_id:
                qs = qs.filter(student__college_id=college_id)
            if course_ids:
                qs = qs.filter(student__course_id__in=course_ids)
            if year_ids:
                qs = qs.filter(student__year__in=year_ids)
            if semester_ids:
                qs = qs.filter(student__semester__in=semester_ids)
            if submitted_date_from:
                qs = qs.filter(submitted_at__date__gte=submitted_date_from)
            if submitted_date_to:
                qs = qs.filter(submitted_at__date__lte=submitted_date_to)
            qs = _filter_section_queryset(qs, college_id, course_ids, section_names)
            qs = qs.select_related('student', 'student__user', 'student__college', 'student__course', 'student__section').order_by('-submitted_at')
            deduped = _dedupe_practice_results(qs)

            for r in deduped:
                st = r.student
                pct = round((r.marks_obtained / r.total_marks) * 100.0, 2) if r.total_marks else 0.0
                status = 'Pass' if r.marks_obtained >= passing_marks else 'Fail'
                t_entry = topic_matrix[domain_name].setdefault(exam_key, {'earned': 0.0, 'possible': 0.0})
                t_entry['earned'] += float(r.marks_obtained or 0)
                t_entry['possible'] += float(r.total_marks or 0)
                attempted = int(getattr(r, 'attempted_questions', 0) or 0)
                detail_meta = {
                    'attempted': attempted,
                    'correct': int(getattr(r, 'correct_answers', 0) or 0),
                    'wrong': int(getattr(r, 'wrong_answers', 0) or 0),
                    'unattempted': max(question_count - attempted, 0),
                    'tab_switch_count': '-',
                    'time_spent_each_question': '-',
                    'submission_mode': 'Self Submitted',
                    'topic_analysis': domain_name,
                }
                attempts_rows.append((r, st, pct, status, detail_meta))

        elif ttype == 'pre_assessment':
            pre_obj = PreAssessmentExam.objects.filter(id=tid).select_related('exam', 'exam__domain').first()
            if not pre_obj:
                continue
            exam_obj = pre_obj.exam
            exam_title = f"{exam_obj.title} ({pre_obj.code})"
            domain_name = getattr(exam_obj.domain, 'domain_name', 'General') or 'General'
            max_marks = float(exam_obj.max_marks or 0)
            passing_marks = float(exam_obj.passing_marks or 0)

            q_meta = {
                str(q['id']): {
                    'topic': (q.get('section_tag') or 'General').strip() or 'General',
                    'marks': float(q.get('marks') or 0),
                }
                for q in ExamQuestion.objects.filter(exam_id=exam_obj.id).values('id', 'section_tag', 'marks')
            }
            question_count = len(q_meta)

            qs = ExamResult.objects.filter(pre_assessment_id=pre_obj.id)
            if college_id and college_name != 'All Colleges':
                qs = qs.filter(Q(student__college_id=college_id) | Q(candidate_college__iexact=college_name))
            if course_ids:
                qs = qs.filter(Q(student__course_id__in=course_ids) | Q(candidate_course__in=course_names))
            if year_ids:
                qs = qs.filter(Q(student__year__in=year_ids) | Q(candidate_year__in=year_ids))
            if semester_ids:
                qs = qs.filter(Q(student__semester__in=semester_ids) | Q(candidate_sem__in=semester_ids))
            if submitted_date_from:
                qs = qs.filter(submitted_at__date__gte=submitted_date_from)
            if submitted_date_to:
                qs = qs.filter(submitted_at__date__lte=submitted_date_to)
            qs = qs.select_related('student', 'student__user', 'student__college', 'student__course', 'student__section', 'scheduled_exam').order_by('-submitted_at')
            deduped = _dedupe_exam_results(qs)

            for r in deduped:
                st = r.student
                pct = round((r.marks_obtained / r.total_marks) * 100.0, 2) if r.total_marks else 0.0
                status = 'Pass' if r.marks_obtained >= passing_marks else 'Fail'
                for q_item in (r.question_wise_breakdown or []):
                    if not isinstance(q_item, dict):
                        continue
                    qid = str(q_item.get('question_id') or '')
                    meta = q_meta.get(qid, {})
                    tname = (q_item.get('section_tag') or meta.get('topic') or domain_name).strip() or domain_name
                    poss = float(meta.get('marks') or q_item.get('max_marks') or 1.0)
                    earn = float(q_item.get('marks_awarded') or 0.0)
                    t_entry = topic_matrix[tname].setdefault(exam_key, {'earned': 0.0, 'possible': 0.0})
                    t_entry['earned'] += earn
                    t_entry['possible'] += poss
                attempted = int(getattr(r, 'attempted_questions', 0) or 0)
                detail_meta = {
                    'attempted': attempted,
                    'correct': int(getattr(r, 'correct_answers', 0) or 0),
                    'wrong': int(getattr(r, 'wrong_answers', 0) or 0),
                    'unattempted': max(question_count - attempted, 0),
                    'tab_switch_count': int(getattr(r, 'tab_switch_count', 0) or 0),
                    'time_spent_each_question': _format_question_time_map(getattr(r, 'question_time_map', {}) or {}),
                    'submission_mode': _submission_mode_for_exam(r),
                    'topic_analysis': _topic_analysis_for_exam_result(r, q_meta).get('text', '-'),
                }
                attempts_rows.append((r, st, pct, status, detail_meta))

        pcts = [row[2] for row in attempts_rows]
        secs = [
            row[0].time_taken.total_seconds()
            for row in attempts_rows
            if getattr(row[0], 'time_taken', None) and hasattr(row[0].time_taken, 'total_seconds')
        ]
        passed_cnt = sum(1 for row in attempts_rows if row[3] == 'Pass')
        failed_cnt = len(attempts_rows) - passed_cnt

        exam_metrics.append({
            'slot_index': len(exam_metrics),
            'key': exam_key,
            'type': ttype,
            'type_label': type_labels.get(ttype, ttype),
            'id': tid,
            'title': exam_title,
            'domain': domain_name,
            'total_students': len(attempts_rows),
            'passed': passed_cnt,
            'failed': failed_cnt,
            'pass_rate_pct': round((passed_cnt / len(attempts_rows)) * 100.0, 1) if attempts_rows else 0.0,
            'avg_pct': round(sum(pcts) / len(pcts), 2) if pcts else 0.0,
            'median_pct': round(float(median(pcts)), 2) if pcts else 0.0,
            'highest_pct': round(max(pcts), 2) if pcts else 0.0,
            'lowest_pct': round(min(pcts), 2) if pcts else 0.0,
            'avg_time_formatted': _format_avg_duration(secs),
            'question_count': question_count,
            'max_marks': max_marks,
            'passing_marks': passing_marks,
        })

        cur_slot = len(exam_metrics) - 1
        for r, st, pct, status, detail_meta in attempts_rows:
            email_val = (st.user.email if st and st.user else getattr(r, 'candidate_email', '') or '').strip()
            usn_val = (st.usn if st else getattr(r, 'candidate_usn', '') or '').strip()
            name_val = (
                (st.user.get_full_name() or st.user.first_name)
                if st and st.user else (getattr(r, 'candidate_name', '') or 'Student')
            ).strip()
            course_val = (
                st.course.name if st and st.course else (getattr(r, 'candidate_course', '') or '-')
            )
            year_val = st.year if st else getattr(r, 'candidate_year', None)
            sem_val = st.semester if st else getattr(r, 'candidate_sem', None)
            raw_phone = (
                (getattr(st.user, 'mobile_number', None) if st and st.user else None)
                or getattr(r, 'candidate_phone', None)
            )
            phone_val = str(raw_phone).strip() if raw_phone else '-'
            college_val = (
                (st.college.name if st and st.college else '')
                or (getattr(r, 'candidate_college', '') or '')
                or college_name
            )
            section_val = (
                (st.section.name if st and st.section else '')
                or '-'
            )
            submitted_str = timezone.localtime(r.submitted_at).strftime('%Y-%m-%d %H:%M') if getattr(r, 'submitted_at', None) else '-'
            dev_info = getattr(r, 'device_info', '') or getattr(r, 'os_name', '') or '-'
            detailed_reports[exam_key].append({
                'usn': usn_val or 'N/A',
                'student_name': name_val,
                'email': email_val or '-',
                'phone': phone_val,
                'college': college_val,
                'course': course_val,
                'year_sem': f"Y{year_val}/S{sem_val}" if (year_val or sem_val) else '-',
                'section': section_val,
                'marks_obtained': float(r.marks_obtained or 0),
                'total_marks': float(r.total_marks or 0),
                'percentage': pct,
                'status': status,
                'attempted': detail_meta['attempted'],
                'correct': detail_meta['correct'],
                'wrong': detail_meta['wrong'],
                'unattempted': detail_meta['unattempted'],
                'tab_switch_count': detail_meta['tab_switch_count'],
                'time_spent_each_question': detail_meta['time_spent_each_question'],
                'submission_mode': detail_meta['submission_mode'],
                'topic_analysis': detail_meta['topic_analysis'],
                'time_taken': str(r.time_taken) if getattr(r, 'time_taken', None) else '-',
                'submitted_at': submitted_str,
                'device_info': dev_info,
                'browser_name': getattr(r, 'browser_name', '') or '-',
                'ip_address': getattr(r, 'ip_address', '') or '-',
            })

            cand_key = None
            if email_val and email_val.lower() in email_to_key:
                cand_key = email_to_key[email_val.lower()]
            elif usn_val and usn_val.upper() in usn_to_key:
                cand_key = usn_to_key[usn_val.upper()]
            else:
                cand_key = _student_identity_key(st, email_val, usn_val) or f"row:{r.pk}"

            if email_val:
                email_to_key.setdefault(email_val.lower(), cand_key)
            if usn_val and usn_val.upper() != 'N/A':
                usn_to_key.setdefault(usn_val.upper(), cand_key)

            rec = student_records.setdefault(cand_key, {
                'student_name': name_val,
                'usn': usn_val or 'N/A',
                'email': email_val or '-',
                'course': course_val,
                'year_sem': f"Y{year_val}/S{sem_val}" if (year_val or sem_val) else '-',
                'attempts_by_slot': {},
            })
            if rec['usn'] == 'N/A' and usn_val:
                rec['usn'] = usn_val
            if rec['email'] == '-' and email_val:
                rec['email'] = email_val

            rec['attempts_by_slot'][cur_slot] = {
                'taken': True,
                'marks_obtained': float(r.marks_obtained or 0),
                'total_marks': float(r.total_marks or 0),
                'percentage': pct,
                'status': status,
                'submitted_at': timezone.localtime(r.submitted_at).strftime('%Y-%m-%d %H:%M') if r.submitted_at else '',
            }

        # Include scheduled students who did not attempt this exam/practice test as "Not Taken"
        if ttype in ('exam', 'practice'):
            attempted_stu_ids = {st.id for _r, st, _pct, _status, _dm in attempts_rows if st is not None}
            unattempted_students = get_scheduled_unattempted_students(
                ttype,
                tid,
                attempted_stu_ids,
                college_id=college_id,
                course_ids=course_ids,
                year_ids=year_ids,
                semester_ids=semester_ids,
                section_names=section_names,
                submitted_date_from=submitted_date_from,
                submitted_date_to=submitted_date_to,
            )
            for st in unattempted_students:
                email_val = (st.user.email if st.user else '').strip()
                usn_val = (st.usn or '').strip()
                name_val = ((st.user.get_full_name() or st.user.first_name) if st.user else 'Student').strip()
                course_val = st.course.name if st.course else '-'
                phone_val = str(st.user.mobile_number).strip() if (st.user and st.user.mobile_number) else '-'
                col_val = st.college.name if st.college else college_name
                sec_val = st.section.name if st.section else '-'
                unatt_status = unattempted_status_for_student(st)

                detailed_reports[exam_key].append({
                    'usn': usn_val or 'N/A',
                    'student_name': name_val,
                    'email': email_val or '-',
                    'phone': phone_val,
                    'college': col_val,
                    'course': course_val,
                    'year_sem': f"Y{st.year}/S{st.semester}",
                    'section': sec_val,
                    'marks_obtained': '-',
                    'total_marks': max_marks,
                    'percentage': '-',
                    'status': unatt_status,
                    'attempted': '-',
                    'correct': '-',
                    'wrong': '-',
                    'unattempted': question_count,
                    'tab_switch_count': '-',
                    'time_spent_each_question': '-',
                    'submission_mode': unatt_status,
                    'topic_analysis': '-',
                    'time_taken': '-',
                    'submitted_at': '-',
                    'device_info': '-',
                    'browser_name': '-',
                    'ip_address': '-',
                })

                cand_key = (
                    (email_to_key.get(email_val.lower()) if email_val else None)
                    or (usn_to_key.get(usn_val.upper()) if usn_val and usn_val.upper() != 'N/A' else None)
                    or _student_identity_key(st, email_val, usn_val)
                )
                if email_val:
                    email_to_key.setdefault(email_val.lower(), cand_key)
                if usn_val and usn_val.upper() != 'N/A':
                    usn_to_key.setdefault(usn_val.upper(), cand_key)
                rec_entry = student_records.setdefault(cand_key, {
                    'student_name': name_val,
                    'usn': usn_val or 'N/A',
                    'email': email_val or '-',
                    'course': course_val,
                    'year_sem': f"Y{st.year}/S{st.semester}",
                    'unatt_status': unatt_status,
                    'attempts_by_slot': {},
                })
                if unatt_status == 'Not Registered':
                    rec_entry['unatt_status'] = 'Not Registered'

    total_exams = len(exam_metrics)
    student_comparison = []
    improved_count = 0
    declined_count = 0
    stable_count = 0
    multi_exam_students = 0
    deltas = []

    for rec in student_records.values():
        scores = []
        taken_pcts = []
        for idx in range(total_exams):
            att = rec['attempts_by_slot'].get(idx)
            if att:
                scores.append(att)
                taken_pcts.append(att['percentage'])
            else:
                scores.append({'taken': False})

        exams_taken = len(taken_pcts)
        avg_pct = round(sum(taken_pcts) / exams_taken, 2) if exams_taken else 0.0
        best_pct = round(max(taken_pcts), 2) if exams_taken else 0.0
        lowest_pct = round(min(taken_pcts), 2) if exams_taken else 0.0

        if exams_taken >= 2:
            multi_exam_students += 1
            delta = round(taken_pcts[-1] - taken_pcts[0], 2)
            deltas.append(delta)
            if delta >= 1.0:
                trend = 'Improved'
                improved_count += 1
            elif delta <= -1.0:
                trend = 'Declined'
                declined_count += 1
            else:
                trend = 'Stable'
                stable_count += 1
        else:
            delta = None
            trend = 'Single Attempt'

        student_comparison.append({
            'student_name': rec['student_name'],
            'usn': rec['usn'],
            'email': rec['email'],
            'course': rec['course'],
            'year_sem': rec['year_sem'],
            'unatt_status': rec.get('unatt_status', 'Not Taken'),
            'scores': scores,
            'exams_taken': exams_taken,
            'total_exams': total_exams,
            'avg_pct': avg_pct,
            'best_pct': best_pct,
            'lowest_pct': lowest_pct,
            'delta_pct': delta,
            'trend': trend,
        })

    student_comparison.sort(key=lambda r: (-r['exams_taken'], -r['avg_pct'], r['student_name'].lower()))

    topic_comparison = []
    for tname, per_exam in sorted(topic_matrix.items(), key=lambda x: x[0].lower()):
        exam_pcts = []
        for m in exam_metrics:
            stats = per_exam.get(m['key'])
            if stats and stats['possible'] > 0:
                exam_pcts.append(round((stats['earned'] / stats['possible']) * 100.0, 1))
            else:
                exam_pcts.append(None)
        valid_pcts = [p for p in exam_pcts if p is not None]
        topic_comparison.append({
            'topic': tname,
            'exam_pcts': exam_pcts,
            'overall_pct': round(sum(valid_pcts) / len(valid_pcts), 1) if valid_pcts else 0.0,
        })

    highest_avg_exam = max(exam_metrics, key=lambda m: m['avg_pct'])['title'] if exam_metrics else '-'
    lowest_avg_exam = min(exam_metrics, key=lambda m: m['avg_pct'])['title'] if exam_metrics else '-'

    selected_course_names = []
    seen_course_lower = set()
    if course_ids:
        for cname in Course.objects.filter(id__in=course_ids).order_by('name').values_list('name', flat=True):
            c_norm = (cname or '').strip()
            if c_norm and c_norm.lower() not in seen_course_lower:
                seen_course_lower.add(c_norm.lower())
                selected_course_names.append(c_norm)
        split_by_course = len(course_ids) > 1
    else:
        if college_id:
            for cname in (
                Course.objects
                .filter(Q(college_courses__college_id=college_id) | Q(studentprofile__college_id=college_id, studentprofile__is_current=True))
                .order_by('name')
                .values_list('name', flat=True)
            ):
                c_norm = (cname or '').strip()
                if c_norm and c_norm.lower() not in seen_course_lower:
                    seen_course_lower.add(c_norm.lower())
                    selected_course_names.append(c_norm)
        for st in student_comparison:
            c_norm = (st.get('course') or '').strip()
            if c_norm and c_norm != '-' and c_norm.lower() not in seen_course_lower:
                seen_course_lower.add(c_norm.lower())
                selected_course_names.append(c_norm)
        selected_course_names.sort(key=str.lower)
        split_by_course = len(selected_course_names) > 1

    overview = {
        'exams_compared': total_exams,
        'unique_students': len(student_comparison),
        'multi_exam_students': multi_exam_students,
        'improved_count': improved_count,
        'declined_count': declined_count,
        'stable_count': stable_count,
        'avg_progression_pct': round(sum(deltas) / len(deltas), 2) if deltas else 0.0,
        'highest_avg_exam': highest_avg_exam,
        'lowest_avg_exam': lowest_avg_exam,
        'overall_avg_pct': (
            round(sum(m['avg_pct'] for m in exam_metrics) / total_exams, 2) if total_exams else 0.0
        ),
    }

    return {
        'college_name': college_name,
        'selected_courses': selected_course_names,
        'split_by_course': split_by_course,
        'overview': overview,
        'exams': exam_metrics,
        'students': student_comparison,
        'topics': topic_comparison,
        'detailed_reports': dict(detailed_reports),
    }


def _unique_compare_sheet_title(raw_title, used_titles):
    cleaned = re.sub(r'[\\/*?:\[\]]', ' ', str(raw_title or 'Course')).strip() or 'Course'
    candidate = cleaned[:31]
    counter = 2
    while candidate in used_titles:
        suffix = f" ({counter})"
        candidate = f"{cleaned[:31 - len(suffix)]}{suffix}"
        counter += 1
    used_titles.add(candidate)
    return candidate


def _format_course_exam_sheet_title(course_name, exam_title, used_titles):
    c_clean = re.sub(r'[\\/*?:\[\]]', ' ', str(course_name or 'Course')).strip() or 'Course'
    e_clean = re.sub(r'[\\/*?:\[\]]', ' ', str(exam_title or 'Exam')).strip() or 'Exam'
    full = f"{c_clean} - {e_clean}"
    if len(full) <= 31:
        return _unique_compare_sheet_title(full, used_titles)
    # Keep both course name and exam title recognizable within Excel's 31-char tab limit
    max_course = min(len(c_clean), 12)
    c_part = c_clean[:max_course].strip()
    rem = 31 - len(c_part) - 3
    e_part = e_clean[:max(rem, 6)].strip()
    return _unique_compare_sheet_title(f"{c_part} - {e_part}", used_titles)


def _write_course_exam_detail_sheets(wb, course_name, exams, detailed_reports, college_name, generated_str, used_titles, filter_by_course=True):
    detail_headers = [
        '#', 'USN', 'Student Name', 'Email', 'Phone', 'College', 'Course', 'Year / Sem', 'Section',
        'Marks Obtained', 'Total Marks', 'Percentage (%)', 'Status',
        'Attempted', 'Correct', 'Wrong', 'Unattempted',
        'Tab Switches', 'Time Spent (Each Question)', 'Submission Mode',
        'Section/Topic Analysis', 'Time Taken', 'Submitted At',
        'Device / OS', 'Browser', 'IP Address',
    ]
    c_norm = (course_name or '').strip().lower()
    for m in exams:
        all_attempts = detailed_reports.get(m['key'], [])
        if filter_by_course:
            course_attempts = [
                a for a in all_attempts
                if (a.get('course') or '').strip().lower() == c_norm
            ]
        else:
            course_attempts = list(all_attempts)

        attempted_rows = [
            a for a in course_attempts
            if a.get('status') not in ('Not Taken', 'Not Registered') and isinstance(a.get('percentage'), (int, float))
        ]
        passed_cnt = sum(1 for a in attempted_rows if a.get('status') == 'Pass')
        failed_cnt = sum(1 for a in attempted_rows if a.get('status') == 'Fail')
        not_taken_cnt = sum(1 for a in course_attempts if a.get('status') == 'Not Taken')
        not_reg_cnt = sum(1 for a in course_attempts if a.get('status') == 'Not Registered')
        avg_pct = (
            round(sum(float(a.get('percentage') or 0) for a in attempted_rows) / len(attempted_rows), 2)
            if attempted_rows else 0.0
        )

        rows = [
            [
                idx + 1, a['usn'], a['student_name'], a['email'], a['phone'],
                a['college'], a['course'], a['year_sem'], a['section'],
                a['marks_obtained'], a['total_marks'], a['percentage'], a['status'],
                a['attempted'], a['correct'], a['wrong'], a['unattempted'],
                a['tab_switch_count'], a['time_spent_each_question'], a['submission_mode'],
                a['topic_analysis'], a['time_taken'], a['submitted_at'],
                a['device_info'], a['browser_name'], a['ip_address'],
            ]
            for idx, a in enumerate(course_attempts)
        ]

        tab_title = _format_course_exam_sheet_title(course_name, m['title'], used_titles)
        heading = f"{course_name} — {m['title']} (Detailed Report)"
        sub = (
            f"Scope: {college_name}  |  Course: {course_name}  |  "
            f"Exam: {m['title']} ({m['type_label']})  |  "
            f"Attempts: {len(attempted_rows)}  |  Passed: {passed_cnt}  |  "
            f"Failed: {failed_cnt}  |  Not Taken: {not_taken_cnt}  |  "
            f"Not Registered: {not_reg_cnt}  |  Avg: {avg_pct}%  |  Generated: {generated_str}"
        )
        _write_table_sheet(
            wb,
            heading,
            sub,
            detail_headers,
            rows,
            status_cols={13},
            sheet_title=tab_title,
        )


def _format_student_matrix_rows(students):
    mat_rows = []
    for st in students:
        row = [st['usn'], st['student_name'], st['email'], st['course'], st['year_sem']]
        unatt_label = st.get('unatt_status', 'Not Taken')
        for s_item in st['scores']:
            if s_item.get('taken'):
                row.append(s_item['percentage'])
                row.append(s_item['status'])
            else:
                row.append(unatt_label)
                row.append(unatt_label)
        delta_disp = (
            f"+{st['delta_pct']}%" if (st['delta_pct'] is not None and st['delta_pct'] > 0)
            else (f"{st['delta_pct']}%" if st['delta_pct'] is not None else '-')
        )
        row.extend([
            f"{st['exams_taken']} / {st['total_exams']}",
            st['avg_pct'],
            st['best_pct'],
            delta_disp,
            st['trend'],
        ])
        mat_rows.append(row)
    return mat_rows


def build_exam_comparison_workbook(compare_data):
    """Build multi-sheet styled Excel workbook for multi-exam comparison analysis."""
    wb = openpyxl.Workbook()
    default_ws = wb.active

    exams = compare_data.get('exams', [])
    students = compare_data.get('students', [])
    overview = compare_data.get('overview', {})
    selected_courses = compare_data.get('selected_courses') or []
    split_by_course = bool(compare_data.get('split_by_course'))
    detailed_reports = compare_data.get('detailed_reports') or {}
    college_name = compare_data.get('college_name', 'All Colleges')

    generated_str = timezone.localtime(timezone.now()).strftime('%d %b %Y, %I:%M %p')
    subtitle = (
        f"Scope: {college_name}  |  "
        f"Exams Compared: {overview.get('exams_compared', 0)}  |  "
        f"Students: {overview.get('unique_students', 0)}  |  "
        f"Generated: {generated_str}"
    )

    used_titles = {
        'Exam Summary Comparison',
        'Student Comparison Matrix',
    }

    # Sheet 1: Exam Summary Comparison
    ex_headers = [
        '#', 'Type', 'Exam Title', 'Domain', 'Students', 'Passed', 'Failed',
        'Pass Rate (%)', 'Average (%)', 'Median (%)', 'Highest (%)', 'Lowest (%)',
        'Avg Time', 'Questions', 'Max Marks',
    ]
    ex_rows = [
        [
            idx + 1, m['type_label'], m['title'], m['domain'], m['total_students'],
            m['passed'], m['failed'], m['pass_rate_pct'], m['avg_pct'], m['median_pct'],
            m['highest_pct'], m['lowest_pct'], m['avg_time_formatted'], m['question_count'], m['max_marks'],
        ]
        for idx, m in enumerate(exams)
    ]
    _write_table_sheet(
        wb, 'Exam Summary Comparison', subtitle, ex_headers, ex_rows,
        sum_cols={5, 6, 7},
    )

    # Sheet 2: Student-by-Student Multi-Exam Matrix
    mat_headers = ['USN', 'Student Name', 'Email', 'Course', 'Year / Sem']
    status_cols = set()
    for idx, m in enumerate(exams):
        short_title = m['title'][:28]
        mat_headers.append(f"{short_title} (%)")
        mat_headers.append(f"{short_title} Status")
        status_cols.add(len(mat_headers))

    mat_headers.extend(['Exams Taken', 'Overall Avg (%)', 'Best (%)', 'Score Change (%)', 'Trend'])
    status_cols.add(len(mat_headers))

    mat_rows = _format_student_matrix_rows(students)

    _write_table_sheet(
        wb, 'Student Comparison Matrix', subtitle, mat_headers, mat_rows,
        status_cols=status_cols,
    )

    # Per-Course Matrix Sheets (when multiple/all courses) + Detailed Exam Report Sheet per (Course, Exam)
    if split_by_course and selected_courses:
        matched_indices = set()
        for cname in selected_courses:
            c_norm = cname.strip().lower()
            course_students = []
            for s_idx, st in enumerate(students):
                if (st.get('course') or '').strip().lower() == c_norm:
                    course_students.append(st)
                    matched_indices.add(s_idx)

            sheet_tab = _unique_compare_sheet_title(cname, used_titles)
            course_sub = (
                f"Scope: {college_name}  |  "
                f"Course: {cname}  |  Students: {len(course_students)}  |  "
                f"Exams Compared: {len(exams)}  |  Generated: {generated_str}"
            )
            _write_table_sheet(
                wb,
                f"{cname} — Exam Comparison",
                course_sub,
                mat_headers,
                _format_student_matrix_rows(course_students),
                status_cols=status_cols,
                sheet_title=sheet_tab,
            )
            _write_course_exam_detail_sheets(
                wb, cname, exams, detailed_reports, college_name, generated_str, used_titles, filter_by_course=True
            )

        unassigned_students = [
            st for s_idx, st in enumerate(students) if s_idx not in matched_indices
        ]
        if unassigned_students:
            other_tab = _unique_compare_sheet_title('Other Courses', used_titles)
            other_sub = (
                f"Scope: {college_name}  |  "
                f"Course: Unassigned / Other  |  Students: {len(unassigned_students)}  |  "
                f"Exams Compared: {len(exams)}  |  Generated: {generated_str}"
            )
            _write_table_sheet(
                wb,
                'Other Courses — Exam Comparison',
                other_sub,
                mat_headers,
                _format_student_matrix_rows(unassigned_students),
                status_cols=status_cols,
                sheet_title=other_tab,
            )
    elif selected_courses:
        for cname in selected_courses:
            _write_course_exam_detail_sheets(
                wb, cname, exams, detailed_reports, college_name, generated_str, used_titles, filter_by_course=True
            )
    else:
        _write_course_exam_detail_sheets(
            wb, 'All', exams, detailed_reports, college_name, generated_str, used_titles, filter_by_course=False
        )

    wb.remove(default_ws)
    out = BytesIO()
    wb.save(out)
    out.seek(0)
    return out.getvalue()


def _is_valid_uuid_str(val):
    import uuid

    if not val:
        return False
    try:
        uuid.UUID(str(val))
        return True
    except (ValueError, TypeError, AttributeError):
        return False


def parse_selected_student_uuids(request):
    """Extract ordered, deduplicated valid StudentProfile UUID strings from POST/GET `students`."""
    raw_items = []
    if request.method == 'POST':
        raw_items.extend(request.POST.getlist('students'))
    raw_items.extend(request.GET.getlist('students'))

    parsed = []
    seen = set()
    for chunk in raw_items:
        for token in str(chunk or '').split(','):
            tok = token.strip()
            if tok and _is_valid_uuid_str(tok) and tok not in seen:
                seen.add(tok)
                parsed.append(tok)
    return parsed


def _normalize_test_filter_values(raw):
    if not raw:
        return []
    items = raw if isinstance(raw, (list, tuple, set)) else [raw]
    out = []
    seen = set()
    for item in items:
        s = str(item or '').strip()
        if s and s.lower() not in ('none', 'null', 'all') and s not in seen:
            seen.add(s)
            out.append(s)
    return out


def _apply_multi_test_filter(qs, values, id_field, title_field):
    if not values:
        return qs
    uuids = [v for v in values if _is_valid_uuid_str(v)]
    titles = list(values)
    q = Q()
    if uuids:
        q |= Q(**{f"{id_field}__in": uuids})
    if titles:
        q |= Q(**{f"{title_field}__in": titles})
    return qs.filter(q)


def collect_student_assessment_logs(student, selected_exam='', selected_practice='', date_from=None, date_to=None):
    """Collect attempted and scheduled-but-unattempted exam and practice logs for one student."""
    from admin_panel.views import _submission_mode_for_exam

    selected_exams = _normalize_test_filter_values(selected_exam)
    selected_practices = _normalize_test_filter_values(selected_practice)

    exam_logs = []
    attempted_exam_ids = set()
    er_qs = ExamResult.objects.filter(student=student).select_related('scheduled_exam').order_by('-submitted_at')
    er_qs = _apply_multi_test_filter(er_qs, selected_exams, 'exam_id', 'exam_title')
    if date_from:
        er_qs = er_qs.filter(submitted_at__date__gte=date_from)
    if date_to:
        er_qs = er_qs.filter(submitted_at__date__lte=date_to)

    for r in er_qs:
        if r.exam_id:
            attempted_exam_ids.add(r.exam_id)
        pct = round((r.marks_obtained / r.total_marks * 100), 2) if r.total_marks > 0 else 0.0
        time_taken_str = '—'
        if r.time_taken:
            total_sec = int(r.time_taken.total_seconds())
            mins, secs = divmod(total_sec, 60)
            hrs, mins = divmod(mins, 60)
            time_taken_str = f"{hrs}h {mins}m {secs}s" if hrs else f"{mins}m {secs}s"
        exam_logs.append({
            'result_id': str(r.id),
            'taken': True,
            'title': r.exam_title,
            'type': 'One-Time Assessment' if r.pre_assessment_id else 'Main Exam',
            'marks_obtained': round(float(r.marks_obtained), 2),
            'total_marks': round(float(r.total_marks), 2),
            'marks': f"{r.marks_obtained} / {r.total_marks}",
            'pct': f"{pct:.1f}%",
            'pct_val': pct,
            'status': 'Passed' if pct >= 50 else 'Failed',
            'date': timezone.localtime(r.submitted_at).strftime('%d %b %Y, %I:%M %p'),
            'time_taken': time_taken_str,
            'tab_switches': getattr(r, 'tab_switch_count', 0) or 0,
            'submission_mode': _submission_mode_for_exam(r),
            'device_info': r.device_info or '-',
            'device_type': r.device_type or '-',
            'os_name': r.os_name or '-',
            'browser_name': r.browser_name or '-',
            'ip_address': r.ip_address or '-',
        })

    if student.college_id and student.course_id and student.year and student.semester and not (date_from or date_to):
        seen_unattempted_exams = set()
        sched_qs = (
            ScheduledExam.objects
            .filter(
                college_id=student.college_id,
                course_id=student.course_id,
                year=student.year,
                semester=student.semester,
            )
            .select_related('exam')
            .order_by('-start_datetime')
        )
        sched_qs = _apply_multi_test_filter(sched_qs, selected_exams, 'exam_id', 'exam__title')
        for sc in sched_qs:
            if sc.exam_id in attempted_exam_ids or sc.exam_id in seen_unattempted_exams:
                continue
            if not student_matches_schedule_section(student, sc.section):
                continue
            unatt_status = unattempted_status_for_student(student)
            seen_unattempted_exams.add(sc.exam_id)
            exam_logs.append({
                'result_id': None,
                'taken': False,
                'title': sc.exam.title,
                'type': 'Main Exam',
                'marks_obtained': '-',
                'total_marks': round(float(sc.exam.max_marks or 0), 2),
                'marks': '—',
                'pct': unatt_status,
                'pct_val': None,
                'status': unatt_status,
                'date': f"Scheduled: {timezone.localtime(sc.start_datetime).strftime('%d %b %Y, %I:%M %p')}",
                'time_taken': '—',
                'tab_switches': 0,
                'submission_mode': unatt_status,
                'device_info': '-',
                'device_type': '-',
                'os_name': '-',
                'browser_name': '-',
                'ip_address': '-',
            })

    practice_logs = []
    attempted_prac_ids = set()
    pr_qs = PracticeResult.objects.filter(student=student).order_by('-submitted_at')
    pr_qs = _apply_multi_test_filter(pr_qs, selected_practices, 'practice_test_id', 'practice_title')
    if date_from:
        pr_qs = pr_qs.filter(submitted_at__date__gte=date_from)
    if date_to:
        pr_qs = pr_qs.filter(submitted_at__date__lte=date_to)

    for r in pr_qs:
        if r.practice_test_id:
            attempted_prac_ids.add(r.practice_test_id)
        pct = round((r.marks_obtained / r.total_marks * 100), 2) if r.total_marks > 0 else 0.0
        time_taken_str = '—'
        if r.time_taken:
            total_sec = int(r.time_taken.total_seconds())
            mins, secs = divmod(total_sec, 60)
            hrs, mins = divmod(mins, 60)
            time_taken_str = f"{hrs}h {mins}m {secs}s" if hrs else f"{mins}m {secs}s"
        practice_logs.append({
            'result_id': str(r.id),
            'taken': True,
            'title': r.practice_title,
            'type': 'Practice Test',
            'marks_obtained': round(float(r.marks_obtained), 2),
            'total_marks': round(float(r.total_marks), 2),
            'marks': f"{r.marks_obtained} / {r.total_marks}",
            'pct': f"{pct:.1f}%",
            'pct_val': pct,
            'status': 'Passed' if pct >= 50 else 'Failed',
            'date': timezone.localtime(r.submitted_at).strftime('%d %b %Y, %I:%M %p'),
            'time_taken': time_taken_str,
            'tab_switches': 0,
            'submission_mode': 'Practice Attempt',
            'device_info': '-',
            'device_type': '-',
            'os_name': '-',
            'browser_name': '-',
            'ip_address': '-',
        })

    if student.college_id and student.course_id and student.year and student.semester and not (date_from or date_to):
        seen_unattempted_prac = set()
        ps_qs = (
            ScheduledPracticeTest.objects
            .filter(
                college_id=student.college_id,
                course_id=student.course_id,
                year=student.year,
                semester=student.semester,
            )
            .select_related('practice_test')
            .order_by('-start_datetime')
        )
        ps_qs = _apply_multi_test_filter(ps_qs, selected_practices, 'practice_test_id', 'practice_test__title')
        for ps in ps_qs:
            if ps.practice_test_id in attempted_prac_ids or ps.practice_test_id in seen_unattempted_prac:
                continue
            unatt_status = unattempted_status_for_student(student)
            seen_unattempted_prac.add(ps.practice_test_id)
            practice_logs.append({
                'result_id': None,
                'taken': False,
                'title': ps.practice_test.title,
                'type': 'Practice Test',
                'marks_obtained': '-',
                'total_marks': round(float(ps.practice_test.max_marks or 0), 2),
                'marks': '—',
                'pct': unatt_status,
                'pct_val': None,
                'status': unatt_status,
                'date': f"Scheduled: {timezone.localtime(ps.start_datetime).strftime('%d %b %Y, %I:%M %p')}",
                'time_taken': '—',
                'tab_switches': 0,
                'submission_mode': unatt_status,
                'device_info': '-',
                'device_type': '-',
                'os_name': '-',
                'browser_name': '-',
                'ip_address': '-',
            })

    return exam_logs, practice_logs


def build_selected_students_workbook(
    students,
    scope_label='All Colleges',
    selected_exam='',
    selected_practice='',
    date_from=None,
    date_to=None,
    include_exams=True,
    include_practice=True,
):
    """
    Build an Excel workbook for 1..N selected students containing:
    - Selected Summary
    - Detailed Attempts (including scheduled Not Taken items)
    - Individual student tabs (up to 20 students)
    Returns `(xlsx_bytes, suggested_filename)`.
    """
    wb = openpyxl.Workbook()
    default_ws = wb.active
    used_titles = set()
    generated_str = timezone.localtime(timezone.now()).strftime('%d %b %Y, %I:%M %p')

    summary_rows = []
    detail_rows = []
    per_student_sheets = []

    for idx, st in enumerate(students, start=1):
        st_name = (
            (st.user.get_full_name() if st.user else '')
            or (st.user.username if st.user else '')
            or f'Student-{st.id}'
        )
        st_email = st.user.email if st.user else '-'
        course_name = st.course.name if st.course else '-'
        sec_name = st.section.name if st.section else 'None'

        exam_logs, practice_logs = collect_student_assessment_logs(
            st,
            selected_exam=selected_exam,
            selected_practice=selected_practice,
            date_from=date_from,
            date_to=date_to,
        )
        if not include_exams:
            exam_logs = []
        if not include_practice:
            practice_logs = []

        exam_taken_pcts = [log['pct_val'] for log in exam_logs if log['taken'] and log['pct_val'] is not None]
        prac_taken_pcts = [log['pct_val'] for log in practice_logs if log['taken'] and log['pct_val'] is not None]
        exam_avg = round(sum(exam_taken_pcts) / len(exam_taken_pcts), 2) if exam_taken_pcts else None
        prac_avg = round(sum(prac_taken_pcts) / len(prac_taken_pcts), 2) if prac_taken_pcts else None
        valid_avgs = [v for v in (exam_avg, prac_avg) if v is not None]
        overall_avg = round(sum(valid_avgs) / len(valid_avgs), 2) if valid_avgs else None

        if overall_avg is not None:
            if overall_avg >= 85:
                status_text = 'Excellent'
            elif overall_avg >= 70:
                status_text = 'Good'
            elif overall_avg >= 50:
                status_text = 'Average'
            else:
                status_text = 'Needs Focus'
        elif unattempted_status_for_student(st) == 'Not Registered':
            status_text = 'Not Registered'
        elif any(not log['taken'] for log in exam_logs + practice_logs):
            status_text = 'Not Taken'
        else:
            status_text = 'No Tests'

        summary_rows.append([
            idx,
            st.usn or '-',
            st_name,
            st_email,
            course_name,
            st.year or '-',
            st.semester or '-',
            sec_name,
            f"{len(exam_taken_pcts)} / {len(exam_logs)}",
            exam_avg if exam_avg is not None else '-',
            f"{len(prac_taken_pcts)} / {len(practice_logs)}",
            prac_avg if prac_avg is not None else '-',
            overall_avg if overall_avg is not None else '-',
            status_text,
        ])

        student_rows = []
        for log in exam_logs + practice_logs:
            pct_cell = log['pct_val'] if log['taken'] and log['pct_val'] is not None else log['status']
            detail_rows.append([
                len(detail_rows) + 1,
                st.usn or '-',
                st_name,
                course_name,
                f"Yr {st.year or '-'} / Sem {st.semester or '-'}",
                log['type'],
                log['title'],
                log['marks_obtained'],
                log['total_marks'],
                pct_cell,
                log['status'],
                log['date'],
                log['time_taken'],
                log['tab_switches'],
                log['submission_mode'],
                log['device_info'] if log['device_info'] != '-' else log['os_name'],
                log['browser_name'],
            ])
            student_rows.append([
                len(student_rows) + 1,
                log['type'],
                log['title'],
                log['marks_obtained'],
                log['total_marks'],
                pct_cell,
                log['status'],
                log['date'],
                log['time_taken'],
                log['tab_switches'],
                log['submission_mode'],
                log['device_info'] if log['device_info'] != '-' else log['os_name'],
            ])

        per_student_sheets.append({
            'title_seed': f"{st.usn or st_name[:8]} - {st_name}",
            'name': st_name,
            'usn': st.usn or '-',
            'email': st_email,
            'course': course_name,
            'year': st.year or '-',
            'semester': st.semester or '-',
            'section': sec_name,
            'overall': f"{overall_avg}%" if overall_avg is not None else '-',
            'status': status_text,
            'rows': student_rows,
        })

    _write_table_sheet(
        wb,
        'Selected Students Summary',
        f"Scope: {scope_label}  |  Selected Students: {len(students)}  |  Generated: {generated_str}",
        [
            '#', 'USN', 'Student Name', 'Email', 'Course', 'Year', 'Semester', 'Section',
            'Exams Taken / Scheduled', 'Main Exam Avg (%)',
            'Practice Taken / Scheduled', 'Practice Avg (%)',
            'Overall Avg (%)', 'Status',
        ],
        summary_rows,
        status_cols=[14],
        sheet_title=_unique_compare_sheet_title('Selected Summary', used_titles),
    )

    _write_table_sheet(
        wb,
        'Detailed Assessment & Practice Attempts',
        f"Scope: {scope_label}  |  Total Records: {len(detail_rows)}  |  Includes Scheduled Not Taken Exams",
        [
            '#', 'USN', 'Student Name', 'Course', 'Year / Sem', 'Category', 'Assessment Title',
            'Marks Obtained', 'Total Marks', 'Percentage (%)', 'Status',
            'Submitted / Scheduled At', 'Time Taken', 'Tab Switches', 'Submission Mode',
            'Device / OS', 'Browser',
        ],
        detail_rows,
        status_cols=[11],
        sheet_title=_unique_compare_sheet_title('Detailed Attempts', used_titles),
    )

    for ps_info in per_student_sheets[:20]:
        tab_name = _unique_compare_sheet_title(ps_info['title_seed'], used_titles)
        subtitle = (
            f"USN: {ps_info['usn']}  |  Course: {ps_info['course']} (Yr {ps_info['year']} Sem {ps_info['semester']}, Sec {ps_info['section']})  |  "
            f"Overall: {ps_info['overall']} ({ps_info['status']})  |  Email: {ps_info['email']}"
        )
        _write_table_sheet(
            wb,
            f"Student Performance Report - {ps_info['name']}",
            subtitle,
            [
                '#', 'Category', 'Assessment Title', 'Marks Obtained', 'Total Marks',
                'Percentage (%)', 'Status', 'Submitted / Scheduled At',
                'Time Taken', 'Tab Switches', 'Submission Mode', 'Device / OS',
            ],
            ps_info['rows'],
            status_cols=[7],
            sheet_title=tab_name,
        )

    wb.remove(default_ws)
    out = BytesIO()
    wb.save(out)
    out.seek(0)

    if len(students) == 1:
        st0 = students[0]
        raw_name = (st0.user.get_full_name() if st0.user else '') or st0.usn or 'Student'
        safe_part = '_'.join(f"{st0.usn or ''}_{raw_name}".split())[:50].strip('_') or 'Student'
        filename = f"Student_Report_{safe_part}.xlsx"
    else:
        safe_scope = '_'.join((scope_label or 'Report').split())[:40]
        filename = f"Selected_Students_Report_{safe_scope}_{len(students)}.xlsx"

    return out.getvalue(), filename
