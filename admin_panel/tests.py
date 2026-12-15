<<<<<<< Updated upstream
import re

from django.test import Client, RequestFactory, TestCase, TransactionTestCase, override_settings
=======
import datetime
import io
import openpyxl
from django.test import RequestFactory, TestCase, TransactionTestCase, override_settings
>>>>>>> Stashed changes
from django.core import mail
from django.urls import reverse

from admin_panel.forms import (
    StudentRegistrationForm,
    TpoRegistrationForm,
    TrainerRegistrationForm,
)
from admin_panel.models import SessionSchedule
from admin_panel.views import admin_attendance_download
from college.models import College, Course, Section
from material.models import Domain
from student.models import StudentProfile
from trainer.models import AttendanceRecord
from users.models import User


class AdminAssessmentCsrfTokenTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            email='assessment-admin@example.com',
            password='secret123',
            first_name='Assessment',
            last_name='Admin',
            role='admin',
            mobile_number='+919999999997',
            gender='Male',
        )

    def test_assessment_page_renders_csrf_token_for_upload_requests(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.admin)

        response = client.get(reverse('admin_assessment_page'))

        self.assertEqual(response.status_code, 200)
        self.assertIn('csrftoken', response.cookies)
        token_match = re.search(
            rb'<meta name="csrf-token" content="([^"]+)">',
            response.content,
        )
        self.assertIsNotNone(token_match)
        self.assertNotEqual(token_match.group(1), b'NOTPROVIDED')


@override_settings(
    ALLOWED_HOSTS=['testserver'],
    DEFAULT_FROM_EMAIL='noreply@example.com',
    EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
)
class AdminRegistrationEmailTests(TransactionTestCase):
    def setUp(self):
        self.request = RequestFactory().post(
            '/admin-panel/register/',
            HTTP_HOST='testserver',
        )
        self.college = College.objects.create(name='Admin Test College')
        self.course = Course.objects.create(name='Admin Test Course')
        self.section = Section.objects.create(name='Z')

    def test_admin_created_student_trainer_and_tpo_send_after_commit(self):
        student_form = StudentRegistrationForm()
        student_form.cleaned_data = {
            'email': 'admin-student@example.com',
            'first_name': 'Admin Student',
            'mobile_number': '+919876543210',
            'gender': 'NA',
            'usn': 'ADMIN001',
            'college': self.college,
            'course': self.course,
            'section': self.section,
            'semester': 1,
            'year': 1,
        }
        student, student_email_sent = student_form.save(self.request)

        domain = Domain.objects.create(domain_name='Admin Test Domain')
        trainer_form = TrainerRegistrationForm()
        trainer_form.cleaned_data = {
            'email': 'admin-trainer@example.com',
            'first_name': 'Admin Trainer',
            'mobile_number': '+919876543211',
            'gender': 'NA',
            'skill_summary': 'Test skills',
            'profile_pdf': None,
            'domains': [domain],
            'subdomains': [],
        }
        trainer, trainer_email_sent = trainer_form.save(self.request)

        tpo_form = TpoRegistrationForm()
        tpo_form.cleaned_data = {
            'email': 'admin-tpo@example.com',
            'first_name': 'Admin TPO',
            'mobile_number': '+919876543212',
            'gender': 'NA',
            'college': self.college,
        }
        tpo, tpo_email_sent = tpo_form.save(self.request)

        self.assertEqual(
            [student.role, trainer.role, tpo.role],
            ['student', 'trainer', 'tpo'],
        )
        self.assertTrue(
            all((student_email_sent, trainer_email_sent, tpo_email_sent)),
            msg=(
                f"Delivery results: {student_email_sent}, {trainer_email_sent}, "
                f"{tpo_email_sent}; outbox recipients: "
                f"{[message.to for message in mail.outbox]}"
            ),
        )
        self.assertFalse(any((student.is_active, trainer.is_active, tpo.is_active)))
        self.assertEqual(len(mail.outbox), 3)
        self.assertEqual(
            {message.to[0] for message in mail.outbox},
            {
                'admin-student@example.com',
                'admin-trainer@example.com',
                'admin-tpo@example.com',
            },
        )
        self.assertEqual(User.objects.count(), 3)


<<<<<<< Updated upstream
@override_settings(SECURE_SSL_REDIRECT=False)
class StudentDetailPdfReportTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            email='pdf-admin@example.com',
            password='secret123',
            first_name='PDF',
            last_name='Admin',
            role='admin',
            mobile_number='+919999999991',
            gender='Male',
        )
        self.tpo_user = User.objects.create_user(
            email='pdf-tpo@example.com',
            password='secret123',
            first_name='PDF',
            last_name='TPO',
            role='tpo',
            mobile_number='+919999999992',
            gender='Female',
        )
        self.student_user = User.objects.create_user(
            email='chaitra@example.com',
            password='secret123',
            first_name='Chaitra',
            last_name='Latha',
            role='student',
            mobile_number='+919999999993',
            gender='Female',
        )
        self.college = College.objects.create(name='Kle')
        self.course = Course.objects.create(name='MCA')
        self.section = Section.objects.create(name='A')
        self.domain = Domain.objects.create(domain_name='Python')
        from student.models import StudentProfile
        from exam.models import Exam, ExamQuestion, ExamResult
        import datetime
        import json

        self.student_profile = StudentProfile.objects.create(
            user=self.student_user,
            usn='BCASMDC001',
=======
class AdminAttendanceDownloadTests(TestCase):
    def setUp(self):
        self.factory = RequestFactory()
        self.admin_user = User.objects.create_user(
            email='superadmin@example.com',
            password='Test-password-123!',
            first_name='Super Admin',
            role='admin',
            is_active=True,
            is_verified=True,
        )
        self.college = College.objects.create(name='Atom College')
        self.course_bba = Course.objects.create(name='BBA')
        self.course_bca = Course.objects.create(name='BCA')
        self.section = Section.objects.create(name='A')
        self.domain = Domain.objects.create(domain_name='Aptitude')

        u1 = User.objects.create_user(
            email='s1@example.com',
            password='Test-password-123!',
            first_name='Yesu',
            last_name='Das',
            role='student',
            is_active=True,
        )
        u2 = User.objects.create_user(
            email='s2@example.com',
            password='Test-password-123!',
            first_name='Ramya',
            last_name='S',
            role='student',
            is_active=True,
        )
        u3 = User.objects.create_user(
            email='s3@example.com',
            password='Test-password-123!',
            first_name='Ayaan',
            role='student',
            is_active=True,
        )
        self.stu1 = StudentProfile.objects.create(
            user=u1, usn='U19HM25S0001', college=self.college,
            course=self.course_bba, section=self.section, semester=3, year=2,
        )
        self.stu2 = StudentProfile.objects.create(
            user=u2, usn='U19HM25S0002', college=self.college,
            course=self.course_bba, section=self.section, semester=3, year=2,
        )
        self.stu3 = StudentProfile.objects.create(
            user=u3, usn='U19HM25S0003', college=self.college,
            course=self.course_bca, section=self.section, semester=5, year=3,
        )

    def test_matrix_export_matches_layout_and_multi_batch_tabs(self):
        d1 = datetime.date(2025, 10, 13)
        d2 = datetime.date(2025, 10, 14)

        s_d1_1 = SessionSchedule.objects.create(
            date=d1, slot_no=1, section=self.section, course=self.course_bba,
            semester=3, year=2, college=self.college, domain=self.domain,
        )
        s_d1_2 = SessionSchedule.objects.create(
            date=d1, slot_no=2, section=self.section, course=self.course_bba,
            semester=3, year=2, college=self.college, domain=self.domain,
        )
        s_d1_3 = SessionSchedule.objects.create(
            date=d1, slot_no=3, section=self.section, course=self.course_bba,
            semester=3, year=2, college=self.college, domain=self.domain,
        )
        s_d2_1 = SessionSchedule.objects.create(
            date=d2, slot_no=1, section=self.section, course=self.course_bba,
            semester=3, year=2, college=self.college, domain=self.domain,
        )
        s_bca = SessionSchedule.objects.create(
            date=d1, slot_no=1, section=self.section, course=self.course_bca,
            semester=5, year=3, college=self.college, domain=self.domain,
        )

        AttendanceRecord.objects.create(session=s_d1_1, student=self.stu2, status='Absent')
        AttendanceRecord.objects.create(session=s_d1_1, student=self.stu1, status='Present')
        AttendanceRecord.objects.create(session=s_d1_2, student=self.stu1, status='Present')
        AttendanceRecord.objects.create(session=s_d1_3, student=self.stu1, status='Absent')
        AttendanceRecord.objects.create(session=s_d2_1, student=self.stu2, status='Present')
        AttendanceRecord.objects.create(session=s_bca, student=self.stu3, status='Present')

        request = self.factory.get('/api/admin/admin/attendance/download/')
        request.user = self.admin_user
        resp = admin_attendance_download(request)

        self.assertEqual(resp.status_code, 200)
        wb = openpyxl.load_workbook(io.BytesIO(resp.content))
        self.assertEqual(wb.sheetnames, ['BBA 3rd', 'BCA 5th'])

        ws = wb['BBA 3rd']
        self.assertEqual(ws['C1'].value, 'Training Attendance - BBA 3rd')
        self.assertEqual(ws['C1'].fill.start_color.rgb, '00008037')
        self.assertGreaterEqual(len(ws._images), 1)

        # Row 2 date headers & Row 3 session headers
        self.assertEqual(ws['D2'].value, '13th October')
        self.assertEqual(ws['G2'].value, '14th October')
        self.assertEqual([ws.cell(row=3, column=c).value for c in range(1, 8)], [
            'Sl.No.', 'USN', 'Name of the Student', 'S1', 'S2', 'S3', 'S1',
        ])

        # Row 4: stu1 sorted first by USN
        self.assertEqual(ws['A4'].value, 1)
        self.assertEqual(ws['B4'].value, 'U19HM25S0001')
        self.assertEqual(ws['C4'].value, 'Yesu Das')
        self.assertEqual(ws['D4'].value, 'P')
        self.assertEqual(ws['D4'].fill.start_color.rgb, '00C6EFCE')
        self.assertEqual(ws['F4'].value, 'A')
        self.assertEqual(ws['F4'].fill.start_color.rgb, '00FFC7CE')
        self.assertIsNone(ws['G4'].value)

        # Row 5: stu2
        self.assertEqual(ws['A5'].value, 2)
        self.assertEqual(ws['B5'].value, 'U19HM25S0002')
        self.assertEqual(ws['D5'].value, 'A')
        self.assertEqual(ws['G5'].value, 'P')

        # Summary rows 6-9: Total, Present, Absent, Percentage
        self.assertEqual([ws[f'C{r}'].value for r in range(6, 10)], [
            'Total', 'Present', 'Absent', 'Percentage',
        ])
        self.assertEqual(ws['D6'].value, '=D7+D8')
        self.assertEqual(ws['D7'].value, '=COUNTIF(D4:D5,"P")')
        self.assertEqual(ws['D8'].value, '=COUNTIF(D4:D5,"A")')
        self.assertEqual(ws['D9'].value, '=IF(D6>0,D7/D6,0)')
        self.assertEqual(ws['D9'].number_format, '0%')
        self.assertIsNone(ws['A6'].value)
        self.assertIsNone(ws['B6'].value)

        # Second tab for BCA 5th
        ws_bca = wb['BCA 5th']
        self.assertEqual(ws_bca['C1'].value, 'Training Attendance - BCA 5th')
        self.assertEqual(ws_bca['D4'].value, 'P')

    def test_empty_attendance_export_returns_valid_workbook(self):
        request = self.factory.get('/api/admin/admin/attendance/download/')
        request.user = self.admin_user
        resp = admin_attendance_download(request)

        self.assertEqual(resp.status_code, 200)
        wb = openpyxl.load_workbook(io.BytesIO(resp.content))
        self.assertEqual(wb.sheetnames, ['Attendance'])
        self.assertEqual(wb['Attendance']['C1'].value, 'Training Attendance')

    def test_multiple_selected_courses_create_separate_sheets_even_when_one_has_no_records(self):
        course_bcom = Course.objects.create(name='BCOM')
        s_bba = SessionSchedule.objects.create(
            date=datetime.date(2025, 10, 13),
            slot_no=1,
            section=self.section,
            course=self.course_bba,
            semester=3,
            year=2,
            college=self.college,
            domain=self.domain,
        )
        AttendanceRecord.objects.create(session=s_bba, student=self.stu1, status='Present')

        request = self.factory.get(
            f'/api/admin/admin/attendance/download/?course={self.course_bba.id},{course_bcom.id}'
        )
        request.user = self.admin_user
        resp = admin_attendance_download(request)

        self.assertEqual(resp.status_code, 200)
        wb = openpyxl.load_workbook(io.BytesIO(resp.content))
        self.assertEqual(wb.sheetnames, ['BBA 3rd', 'BCOM'])
        self.assertEqual(wb['BBA 3rd']['C1'].value, 'Training Attendance - BBA 3rd')
        self.assertEqual(wb['BBA 3rd']['D4'].value, 'P')
        self.assertEqual(wb['BCOM']['C1'].value, 'Training Attendance - BCOM')
        self.assertIn('No attendance records', wb['BCOM']['A4'].value)


@override_settings(
    DEFAULT_FROM_EMAIL='noreply@example.com',
    EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
)
class AdminCompleteTrackerTests(TestCase):
    def setUp(self):
        from django.utils import timezone
        from exam.models import Exam, ExamResult, ScheduledExam

        self.admin_user = User.objects.create_user(
            email='trackeradmin@example.com',
            password='Test-password-123!',
            first_name='Tracker Admin',
            role='admin',
            is_active=True,
            is_verified=True,
        )
        self.college = College.objects.create(name='Tracker College')
        self.course = Course.objects.create(name='MCA')
        self.section = Section.objects.create(name='A')
        self.domain = Domain.objects.create(domain_name='Python')

        self.student_user = User.objects.create_user(
            email='trackstu@example.com',
            password='Test-password-123!',
            first_name='Track Student',
            role='student',
            is_active=True,
            is_verified=True,
        )
        self.profile = StudentProfile.objects.create(
            user=self.student_user,
            usn='TRK001',
>>>>>>> Stashed changes
            college=self.college,
            course=self.course,
            section=self.section,
            semester=1,
            year=1,
<<<<<<< Updated upstream
            batch_year=2026,
        )
        self.exam = Exam.objects.create(
            title='Midterm Assessment <2026>',
            passing_marks=10.0,
            max_marks=20.0,
            domain=self.domain,
            duration_minutes=30,
            created_by=self.admin,
        )
        self.q_mcq = ExamQuestion.objects.create(
            exam=self.exam,
            question_text='What is 2 + 2 & 3 < 5?',
            type='MCQ',
            marks=2.0,
            options=['3', '4', '5', '6'],
            correct_answer='4',
        )
        self.q_code = ExamQuestion.objects.create(
            exam=self.exam,
            question_text='Write a function to check if a < b.',
            type='Code',
            marks=18.0,
            correct_answer='return a < b',
        )
        self.result = ExamResult.objects.create(
            student=self.student_profile,
            exam=self.exam,
            exam_title=self.exam.title,
            total_marks=20.0,
            marks_obtained=2.0,
            attempted_questions=2,
            correct_answers=1,
            wrong_answers=1,
            time_taken=datetime.timedelta(seconds=36),
            device_info='💻 Laptop / Desktop (Windows 10 / 11 • Chrome)',
            device_type='Laptop',
            os_name='Windows 11',
            browser_name='Chrome',
            ip_address='127.0.0.1',
            question_wise_breakdown=[
                {
                    'question_id': str(self.q_mcq.id),
                    'type': 'MCQ',
                    'student_answer': '4',
                    'correct_answer': '4',
                    'correct': True,
                    'marks_awarded': 2.0,
                    'verdict': 'Accepted',
                },
                {
                    'question_id': str(self.q_code.id),
                    'type': 'CODE',
                    'student_answer': json.dumps({
                        'language': 'python',
                        'code': 'def check(a, b):\n    # check a < b & return bool\n    return a > b',
                    }),
                    'correct_answer': 'return a < b',
                    'correct': False,
                    'marks_awarded': 0.0,
                    'verdict': 'Wrong Answer',
                    'passed': 1,
                    'total': 2,
                    'test_results': [
                        {'status': 'pass', 'passed': True},
                        {'status': 'Wrong Answer', 'passed': False},
                    ],
                },
            ],
        )

    def test_admin_can_download_complete_student_detail_pdf(self):
        from admin_panel.pdf_reports import _find_logo_path
        import os

        logo_path = _find_logo_path()
        self.assertIsNotNone(logo_path)
        self.assertEqual(os.path.basename(logo_path), 'atom logo.png')

        self.client.force_login(self.admin)
        url = reverse('admin_perf_result_detail_pdf')
        response = self.client.get(url, {'type': 'exam', 'id': self.result.id})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'application/pdf')
        self.assertIn('BCASMDC001', response['Content-Disposition'])
        self.assertTrue(response.content.startswith(b'%PDF'))
        self.assertIn(b'/Subtype /Image', response.content)
        self.assertGreater(len(response.content), 2000)

    def test_tpo_can_download_complete_student_detail_pdf(self):
        self.client.force_login(self.tpo_user)
        url = reverse('admin_perf_result_detail_pdf')
        response = self.client.get(url, {'type': 'exam', 'id': self.result.id})

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.content.startswith(b'%PDF'))

    def test_student_cannot_download_other_detail_pdf(self):
        self.client.force_login(self.student_user)
        url = reverse('admin_perf_result_detail_pdf')
        response = self.client.get(url, {'type': 'exam', 'id': self.result.id})

        self.assertEqual(response.status_code, 302)

    def test_invalid_params_return_appropriate_status(self):
        self.client.force_login(self.admin)
        url = reverse('admin_perf_result_detail_pdf')

        resp_missing = self.client.get(url)
        self.assertEqual(resp_missing.status_code, 400)

        resp_bad_type = self.client.get(url, {'type': 'unknown', 'id': self.result.id})
        self.assertEqual(resp_bad_type.status_code, 400)

        resp_not_found = self.client.get(url, {'type': 'exam', 'id': 999999})
        self.assertEqual(resp_not_found.status_code, 404)

    def test_admin_can_download_all_student_reports_as_zip(self):
        import datetime
        import io
        import zipfile
        from student.models import StudentProfile
        from exam.models import ExamResult, ScheduledExam

        ScheduledExam.objects.create(
=======
        )

        self.exam = Exam.objects.create(
            title='Tracker Python Exam',
            passing_marks=40,
            max_marks=100,
            domain=self.domain,
            duration_minutes=60,
            created_by=self.admin_user,
        )
        now = timezone.now()
        self.sched = ScheduledExam.objects.create(
>>>>>>> Stashed changes
            exam=self.exam,
            college=self.college,
            course=self.course,
            semester=1,
            year=1,
            section='A',
<<<<<<< Updated upstream
            start_datetime=datetime.datetime(2026, 12, 1, 9, 0, tzinfo=datetime.timezone.utc),
            end_datetime=datetime.datetime(2026, 12, 1, 12, 0, tzinfo=datetime.timezone.utc),
            status='completed',
        )

        student2_user = User.objects.create_user(
            email='student2@example.com',
            password='secret123',
            first_name='Prajwal',
            last_name='S',
            role='student',
            mobile_number='+919999999994',
            gender='Male',
        )
        student2_profile = StudentProfile.objects.create(
            user=student2_user,
            usn='BCASMDC002',
=======
            start_datetime=now - datetime.timedelta(hours=1),
            end_datetime=now + datetime.timedelta(hours=2),
            status='started',
        )
        ExamResult.objects.create(
            student=self.profile,
            exam=self.exam,
            scheduled_exam=self.sched,
            exam_title=self.exam.title,
            total_marks=100,
            marks_obtained=85,
            attempted_questions=10,
            correct_answers=9,
            wrong_answers=1,
            question_wise_breakdown=[],
            submission_status='submitted',
        )

    def test_auth_events_log_and_tracker_api_periods(self):
        from django.urls import reverse
        from django.utils import timezone
        from users.forms import CustomSetPasswordForm
        from users.models import UserActivityLog
        from users.utils import send_verification_email

        rf = RequestFactory().post('/register/', HTTP_HOST='testserver')
        self.assertTrue(send_verification_email(rf, self.student_user))

        pw_form = CustomSetPasswordForm(
            self.student_user,
            data={'new_password1': 'NewPass@123', 'new_password2': 'NewPass@123'},
        )
        self.assertTrue(pw_form.is_valid(), msg=pw_form.errors)
        pw_form.save()

        self.assertTrue(self.client.login(email='trackstu@example.com', password='NewPass@123'))
        self.client.logout()

        actions = set(
            UserActivityLog.objects.filter(user=self.student_user).values_list('action', flat=True)
        )
        self.assertEqual(
            actions,
            {'registered', 'verification_email_sent', 'set_password', 'login'},
        )

        self.client.force_login(self.admin_user)
        today_str = timezone.localdate().isoformat()
        for period in ('day', 'week', 'month', '3months', '6months', '1year'):
            resp = self.client.get(reverse('admin_dashboard_tracker_api'), {'period': period})
            self.assertEqual(resp.status_code, 200)
            summary = resp.json()['tracker']['summary']
            self.assertGreaterEqual(summary['exams_created'], 1)
            self.assertGreaterEqual(summary['exams_scheduled'], 1)
            self.assertGreaterEqual(summary['exams_taken'], 1)
            self.assertGreaterEqual(summary['students_taken'], 1)
            self.assertGreaterEqual(summary['students_registered'], 1)
            self.assertGreaterEqual(summary['emails_sent'], 1)
            self.assertGreaterEqual(summary['passwords_set'], 1)
            self.assertGreaterEqual(summary['logins'], 1)

        custom_resp = self.client.get(
            reverse('admin_dashboard_tracker_api'),
            {'period': 'custom', 'start_date': today_str, 'end_date': today_str},
        )
        self.assertEqual(custom_resp.status_code, 200)
        self.assertEqual(len(custom_resp.json()['tracker']['daily_breakdown']), 1)

    def test_tracker_excel_download_and_dashboard_page(self):
        from django.urls import reverse
        from django.utils import timezone

        self.client.force_login(self.admin_user)
        page_resp = self.client.get(reverse('admin_dashboard'))
        self.assertEqual(page_resp.status_code, 200)
        self.assertContains(page_resp, 'Complete Activity')
        self.assertContains(page_resp, 'initial-tracker-data')
        self.assertContains(page_resp, 'trackerShowDataBtn')
        self.assertContains(page_resp, 'dashCommandTrigger')
        self.assertContains(page_resp, 'dashThemeToggle')
        self.assertContains(page_resp, 'dashActivityChart')
        self.assertContains(page_resp, 'dashFunnelChart')
        self.assertContains(page_resp, 'dashDetailDrawer')

        # College filter API returns scoped metrics for selected college and zeros for unrelated college
        other_col = College.objects.create(name='Other Empty College')
        col_resp = self.client.get(
            reverse('admin_dashboard_tracker_api'),
            {'period': 'month', 'college_id': str(self.college.id)},
        )
        self.assertEqual(col_resp.status_code, 200)
        col_tracker = col_resp.json()['tracker']
        self.assertEqual(col_tracker['college_name'], 'Tracker College')
        self.assertEqual(col_tracker['summary']['students_registered'], 1)
        self.assertEqual(col_tracker['summary']['exams_scheduled'], 1)
        self.assertEqual(col_tracker['summary']['students_taken'], 1)

        empty_resp = self.client.get(
            reverse('admin_dashboard_tracker_api'),
            {'period': 'month', 'college_id': str(other_col.id)},
        )
        self.assertEqual(empty_resp.status_code, 200)
        empty_tracker = empty_resp.json()['tracker']
        self.assertEqual(empty_tracker['college_name'], 'Other Empty College')
        self.assertEqual(empty_tracker['summary']['students_registered'], 0)
        self.assertEqual(empty_tracker['summary']['exams_scheduled'], 0)
        self.assertEqual(empty_tracker['summary']['students_taken'], 0)

        # Configure college licensing, training session, attendance, feedback, and pending student
        from college.models import CollegeFeatureAccess
        from student.models import StudentFeedback
        from trainer.models import TrainerProfile, TrainerSessionReport

        CollegeFeatureAccess.objects.update_or_create(
            college=self.college,
            defaults={'max_students': 50, 'is_active': True},
        )
        trainer_user = User.objects.create_user(
            email='trktrainer@example.com',
            password='Test-password-123!',
            first_name='Tracker Trainer',
            role='trainer',
            is_active=True,
            is_verified=True,
        )
        trainer_prof = TrainerProfile.objects.create(
            user=trainer_user,
            college=self.college,
            skill_summary='Python',
        )
        today_d = timezone.localdate()
        sess = SessionSchedule.objects.create(
            date=today_d,
            slot_no=1,
            section=self.section,
            course=self.course,
            semester=1,
            year=1,
            college=self.college,
            domain=self.domain,
            trainer=trainer_prof,
            done=True,
        )
        AttendanceRecord.objects.create(session=sess, student=self.profile, status='Present')
        TrainerSessionReport.objects.create(
            trainer=trainer_prof,
            date=today_d,
            college=self.college,
            course=self.course,
            semester=1,
            year=1,
            section=self.section,
            domain=self.domain,
            module='Python Basics',
            total_students=1,
            present_students=1,
            absent_students=0,
            exercises_solved='Yes',
            materials_shared='Yes',
            assignments_given='Yes',
            summary='Covered Python fundamentals',
        )
        StudentFeedback.objects.create(
            student=self.profile,
            date=today_d,
            content_rating=5,
            session_engagement='Very engaging and interactive',
            future_interest='Yes, definitely',
            objectives_clarity=5,
            structure_logic=5,
            satisfaction=5,
            takeaways='Good session',
        )

        pending_user = User.objects.create_user(
            email='pendingstu@example.com',
            password=None,
            first_name='Pending Student',
            role='student',
            is_active=False,
            is_verified=False,
        )
        StudentProfile.objects.create(
            user=pending_user,
            usn='TRK002',
>>>>>>> Stashed changes
            college=self.college,
            course=self.course,
            section=self.section,
            semester=1,
            year=1,
<<<<<<< Updated upstream
            batch_year=2026,
        )
        ExamResult.objects.create(
            student=student2_profile,
            exam=self.exam,
            exam_title=self.exam.title,
            total_marks=20.0,
            marks_obtained=15.0,
            attempted_questions=2,
            correct_answers=2,
            wrong_answers=0,
            time_taken=datetime.timedelta(seconds=45),
            question_wise_breakdown=[
                {
                    'question_id': str(self.q_mcq.id),
                    'type': 'MCQ',
                    'student_answer': '4',
                    'correct_answer': '4',
                    'correct': True,
                    'marks_awarded': 2.0,
                    'verdict': 'Accepted',
                }
            ],
        )

        self.client.force_login(self.admin)
        zip_url = reverse('admin_perf_download_zip')
        response = self.client.get(zip_url, {
            'type': 'exam',
            'college': str(self.college.id),
            'course': str(self.course.id),
            'year': '1',
            'semester': '1',
            'section': 'A',
            'test': str(self.exam.id),
        })

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'application/zip')
        self.assertIn('.zip', response['Content-Disposition'])

        with zipfile.ZipFile(io.BytesIO(response.content), 'r') as zf:
            names = zf.namelist()
            self.assertEqual(len(names), 2)
            self.assertTrue(any('BCASMDC001' in n for n in names))
            self.assertTrue(any('BCASMDC002' in n for n in names))
            for name in names:
                self.assertTrue(name.endswith('.pdf'))
                pdf_data = zf.read(name)
                self.assertTrue(pdf_data.startswith(b'%PDF'))
                self.assertIn(b'/Subtype /Image', pdf_data)

    def test_download_zip_empty_results_returns_404(self):
        self.client.force_login(self.admin)
        zip_url = reverse('admin_perf_download_zip')
        response = self.client.get(zip_url, {
            'type': 'exam',
            'college': str(self.college.id),
            'course': str(self.course.id),
            'year': '99',
            'semester': '1',
            'section': 'A',
        })
        self.assertEqual(response.status_code, 404)
=======
        )

        # Inline resend verification action works for pending student and rejects active student
        import json
        resend_url = reverse('admin_dashboard_tracker_resend_verification')
        ok_resend = self.client.post(
            resend_url,
            data=json.dumps({'user_id': str(pending_user.id)}),
            content_type='application/json',
        )
        self.assertEqual(ok_resend.status_code, 200)
        self.assertEqual(ok_resend.json()['status'], 'success')
        bad_resend = self.client.post(
            resend_url,
            data=json.dumps({'user_id': str(self.student_user.id)}),
            content_type='application/json',
        )
        self.assertEqual(bad_resend.status_code, 400)

        today_str = today_d.isoformat()
        dl_resp = self.client.get(
            reverse('admin_dashboard_tracker_download'),
            {'period': 'custom', 'start_date': today_str, 'end_date': today_str},
        )
        self.assertEqual(dl_resp.status_code, 200)
        self.assertIn(
            'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            dl_resp['Content-Type'],
        )
        wb = openpyxl.load_workbook(io.BytesIO(dl_resp.content))
        self.assertEqual(
            wb.sheetnames,
            [
                'Tracker Summary',
                'Date-Wise Breakdown',
                'College-Wise Breakdown',
                'Sessions & Attendance',
                'Exams Created & Scheduled',
                'Students Taken Exam',
                'Registered & Auth Status',
                'Pending Auth Follow-Up',
                'Email Login Password Logs',
            ],
        )
        taken_sheet = wb['Students Taken Exam']
        self.assertEqual(taken_sheet.cell(row=5, column=2).value, 'Tracker Python Exam')
        self.assertEqual(taken_sheet.cell(row=5, column=4).value, 'Track Student')

        col_sheet = wb['College-Wise Breakdown']
        col_rows = {
            col_sheet.cell(row=r, column=1).value: {
                'plan': col_sheet.cell(row=r, column=2).value,
                'seats': col_sheet.cell(row=r, column=4).value,
                'avg': col_sheet.cell(row=r, column=14).value,
            }
            for r in (5, 6)
        }
        self.assertEqual(col_rows['Tracker College']['plan'], 'Active')
        self.assertEqual(col_rows['Tracker College']['seats'], '2 / 50')
        self.assertEqual(col_rows['Tracker College']['avg'], 85.0)
        self.assertEqual(col_rows['Other Empty College']['avg'], 0)

        sess_sheet = wb['Sessions & Attendance']
        self.assertEqual(sess_sheet.cell(row=5, column=7).value, 'Completed')
        self.assertEqual(sess_sheet.cell(row=5, column=8).value, 1)
        self.assertEqual(sess_sheet.cell(row=5, column=11).value, 'Submitted')

        followup_sheet = wb['Pending Auth Follow-Up']
        followup_emails = [
            followup_sheet.cell(row=r, column=3).value
            for r in range(5, followup_sheet.max_row + 1)
        ]
        self.assertIn('pendingstu@example.com', followup_emails)


class AdminPerformanceMultiExamCompareTests(TestCase):
    def setUp(self):
        from django.utils import timezone
        from exam.models import Exam, ExamQuestion, ExamResult, ScheduledExam
        from practicetest.models import PracticeResult, PracticeTest, ScheduledPracticeTest

        self.admin_user = User.objects.create_user(
            email='perfadmin@example.com',
            password='Test-password-123!',
            first_name='Perf Admin',
            role='admin',
            is_active=True,
            is_verified=True,
        )
        self.college = College.objects.create(name='Perf College')
        self.course = Course.objects.create(name='BCA')
        self.section = Section.objects.create(name='A')
        self.domain = Domain.objects.create(domain_name='DSA')

        self.u1 = User.objects.create_user(
            email='pstu1@example.com',
            password='Test-password-123!',
            first_name='Ananya Rao',
            role='student',
            is_active=True,
            is_verified=True,
        )
        self.s1 = StudentProfile.objects.create(
            user=self.u1, usn='BCA001', college=self.college, course=self.course,
            section=self.section, semester=1, year=1,
        )
        self.u2 = User.objects.create_user(
            email='pstu2@example.com',
            password='Test-password-123!',
            first_name='Vikram Joshi',
            role='student',
            is_active=True,
            is_verified=True,
        )
        self.s2 = StudentProfile.objects.create(
            user=self.u2, usn='BCA002', college=self.college, course=self.course,
            section=self.section, semester=1, year=1,
        )

        now = timezone.now()
        self.exam1 = Exam.objects.create(
            title='Midterm DSA', passing_marks=40, max_marks=100,
            domain=self.domain, duration_minutes=60, created_by=self.admin_user,
        )
        q1 = ExamQuestion.objects.create(
            exam=self.exam1, question_text='Q1', type='MCQ',
            section_tag='Arrays', marks=100,
        )
        self.sched1 = ScheduledExam.objects.create(
            exam=self.exam1, college=self.college, course=self.course,
            semester=1, year=1, section='A',
            start_datetime=now - datetime.timedelta(days=2),
            end_datetime=now + datetime.timedelta(days=1), status='completed',
        )

        self.exam2 = Exam.objects.create(
            title='Final DSA', passing_marks=40, max_marks=100,
            domain=self.domain, duration_minutes=60, created_by=self.admin_user,
        )
        q2 = ExamQuestion.objects.create(
            exam=self.exam2, question_text='Q2', type='MCQ',
            section_tag='Arrays', marks=100,
        )
        self.sched2 = ScheduledExam.objects.create(
            exam=self.exam2, college=self.college, course=self.course,
            semester=1, year=1, section='A',
            start_datetime=now - datetime.timedelta(days=1),
            end_datetime=now + datetime.timedelta(days=2), status='started',
        )

        self.prac = PracticeTest.objects.create(
            title='DSA Drill', passing_marks=40, max_marks=100,
            domain=self.domain, duration_minutes=30,
        )
        ScheduledPracticeTest.objects.create(
            practice_test=self.prac, college=self.college, course=self.course,
            semester=1, year=1,
            start_datetime=now - datetime.timedelta(days=1),
            end_datetime=now + datetime.timedelta(days=2),
        )

        # Ananya improves: 50 -> 80 -> 90
        ExamResult.objects.create(
            student=self.s1, exam=self.exam1, scheduled_exam=self.sched1,
            exam_title=self.exam1.title, total_marks=100, marks_obtained=50,
            question_wise_breakdown=[{'question_id': str(q1.id), 'marks_awarded': 50}],
            submission_status='submitted',
        )
        ExamResult.objects.create(
            student=self.s1, exam=self.exam2, scheduled_exam=self.sched2,
            exam_title=self.exam2.title, total_marks=100, marks_obtained=80,
            question_wise_breakdown=[{'question_id': str(q2.id), 'marks_awarded': 80}],
            submission_status='submitted',
        )
        PracticeResult.objects.create(
            student=self.s1, practice_test=self.prac, practice_title=self.prac.title,
            total_marks=100, marks_obtained=90, question_wise_breakdown=[],
        )

        # Vikram declines: 70 -> 35 (only 2 exams, skips practice)
        ExamResult.objects.create(
            student=self.s2, exam=self.exam1, scheduled_exam=self.sched1,
            exam_title=self.exam1.title, total_marks=100, marks_obtained=70,
            question_wise_breakdown=[{'question_id': str(q1.id), 'marks_awarded': 70}],
            submission_status='submitted',
        )
        ExamResult.objects.create(
            student=self.s2, exam=self.exam2, scheduled_exam=self.sched2,
            exam_title=self.exam2.title, total_marks=100, marks_obtained=35,
            question_wise_breakdown=[{'question_id': str(q2.id), 'marks_awarded': 35}],
            submission_status='submitted',
        )

    def test_multi_exam_results_compare_api_and_excel_export(self):
        from django.urls import reverse

        self.client.force_login(self.admin_user)

        # Performance page renders multi-select & comparison widgets
        page_resp = self.client.get(reverse('admin_student_performance_page'))
        self.assertEqual(page_resp.status_code, 200)
        self.assertContains(page_resp, 'testMultiselect')
        self.assertContains(page_resp, 'addToCompareBtn')
        self.assertContains(page_resp, 'examComparisonSection')

        # Main results API accepts multiple comma-separated exam IDs
        multi_res = self.client.get(
            reverse('admin_perf_results'),
            {
                'type': 'exam',
                'college': str(self.college.id),
                'course': str(self.course.id),
                'year': '1',
                'semester': '1',
                'test': f"{self.exam1.id},{self.exam2.id}",
            },
        )
        self.assertEqual(multi_res.status_code, 200)
        self.assertEqual(len(multi_res.json()['results']), 4)

        # Compare API across 2 Exams + 1 Practice Test returns student matrix & progression
        items_param = f"exam:{self.exam1.id},exam:{self.exam2.id},practice:{self.prac.id}"
        cmp_resp = self.client.get(
            reverse('admin_perf_compare'),
            {
                'items': items_param,
                'college': str(self.college.id),
                'course': str(self.course.id),
                'year': '1',
                'semester': '1',
            },
        )
        self.assertEqual(cmp_resp.status_code, 200)
        cmp_data = cmp_resp.json()
        self.assertEqual(cmp_data['overview']['exams_compared'], 3)
        self.assertEqual(cmp_data['overview']['unique_students'], 2)
        self.assertEqual(cmp_data['overview']['improved_count'], 1)
        self.assertEqual(cmp_data['overview']['declined_count'], 1)

        students_by_usn = {st['usn']: st for st in cmp_data['students']}
        self.assertEqual(students_by_usn['BCA001']['exams_taken'], 3)
        self.assertEqual(students_by_usn['BCA001']['delta_pct'], 40.0)
        self.assertEqual(students_by_usn['BCA001']['trend'], 'Improved')
        self.assertEqual(students_by_usn['BCA002']['exams_taken'], 2)
        self.assertEqual(students_by_usn['BCA002']['delta_pct'], -35.0)
        self.assertEqual(students_by_usn['BCA002']['trend'], 'Declined')
        self.assertFalse(students_by_usn['BCA002']['scores'][2]['taken'])

        # Excel export downloads valid 3-sheet workbook
        dl_resp = self.client.get(
            reverse('admin_perf_compare_download'),
            {
                'items': items_param,
                'college': str(self.college.id),
                'course': str(self.course.id),
                'year': '1',
                'semester': '1',
            },
        )
        self.assertEqual(dl_resp.status_code, 200)
        wb = openpyxl.load_workbook(io.BytesIO(dl_resp.content))
        self.assertEqual(
            wb.sheetnames,
            [
                'Exam Summary Comparison',
                'Student Comparison Matrix',
                'BCA - Midterm DSA',
                'BCA - Final DSA',
                'BCA - DSA Drill',
            ],
        )
        mat_ws = wb['Student Comparison Matrix']
        self.assertEqual(mat_ws.cell(row=5, column=1).value, 'BCA001')
        self.assertEqual(mat_ws.cell(row=5, column=15).value, '+40.0%')
        self.assertEqual(mat_ws.cell(row=5, column=16).value, 'Improved')
        det_ws = wb['BCA - Midterm DSA']
        self.assertEqual(det_ws.cell(row=4, column=2).value, 'USN')
        self.assertEqual(det_ws.cell(row=4, column=13).value, 'Status')
        self.assertEqual(det_ws.cell(row=4, column=21).value, 'Section/Topic Analysis')
        self.assertEqual({det_ws.cell(row=5, column=2).value, det_ws.cell(row=6, column=2).value}, {'BCA001', 'BCA002'})

    def test_multi_course_compare_excel_creates_separate_sheet_per_course(self):
        from django.contrib.auth import get_user_model
        from django.urls import reverse
        from college.models import CollegeCourse, Course
        from exam.models import ExamResult
        from student.models import StudentProfile

        User = get_user_model()
        mca = Course.objects.create(name='MCA')
        bba = Course.objects.create(name='BBA')
        CollegeCourse.objects.get_or_create(college=self.college, course=self.course)
        CollegeCourse.objects.get_or_create(college=self.college, course=mca)
        CollegeCourse.objects.get_or_create(college=self.college, course=bba)

        u3 = User.objects.create_user(
            email='pstu3@example.com',
            password='Test-password-123!',
            first_name='Rohan Nair',
            role='student',
            mobile_number='+911234567890',
            is_active=True,
            is_verified=True,
        )
        s3 = StudentProfile.objects.create(
            user=u3, usn='MCA001', college=self.college, course=mca,
            semester=1, year=1,
        )
        ExamResult.objects.create(
            student=s3, exam=self.exam1, scheduled_exam=self.sched1,
            exam_title=self.exam1.title, total_marks=100, marks_obtained=65,
            question_wise_breakdown=[],
            submission_status='submitted',
        )

        self.client.force_login(self.admin_user)
        items_param = f"exam:{self.exam1.id},exam:{self.exam2.id}"

        # 1. Explicit multi-course selection (e.g. Select All courses) creates a dedicated sheet per course
        dl_multi = self.client.get(
            reverse('admin_perf_compare_download'),
            {
                'items': items_param,
                'college': str(self.college.id),
                'course': f"{self.course.id},{mca.id},{bba.id}",
                'year': '1',
                'semester': '1',
            },
        )
        self.assertEqual(dl_multi.status_code, 200)
        wb_multi = openpyxl.load_workbook(io.BytesIO(dl_multi.content))
        self.assertEqual(
            wb_multi.sheetnames,
            [
                'Exam Summary Comparison',
                'Student Comparison Matrix',
                'BBA',
                'BBA - Midterm DSA',
                'BBA - Final DSA',
                'BCA',
                'BCA - Midterm DSA',
                'BCA - Final DSA',
                'MCA',
                'MCA - Midterm DSA',
                'MCA - Final DSA',
            ],
        )
        self.assertEqual(wb_multi['BCA'].cell(row=5, column=1).value, 'BCA001')
        self.assertEqual(wb_multi['BCA'].cell(row=6, column=1).value, 'BCA002')
        self.assertIsNone(wb_multi['BCA'].cell(row=7, column=1).value)
        self.assertEqual(wb_multi['MCA'].cell(row=5, column=1).value, 'MCA001')
        self.assertIsNone(wb_multi['MCA'].cell(row=6, column=1).value)
        self.assertEqual(wb_multi['MCA - Midterm DSA'].cell(row=5, column=2).value, 'MCA001')
        self.assertEqual(wb_multi['MCA - Midterm DSA'].cell(row=5, column=5).value, '+911234567890')
        self.assertEqual(wb_multi['MCA - Midterm DSA'].cell(row=5, column=10).value, 65.0)
        self.assertEqual(wb_multi['MCA - Midterm DSA'].cell(row=5, column=13).value, 'Pass')
        self.assertIsNone(wb_multi['MCA - Final DSA'].cell(row=5, column=2).value)
        # Empty selected course still gets clean comparison and per-exam detailed header sheets
        self.assertEqual(wb_multi['BBA'].cell(row=4, column=1).value, 'USN')
        self.assertIsNone(wb_multi['BBA'].cell(row=5, column=1).value)
        self.assertEqual(wb_multi['BBA - Midterm DSA'].cell(row=4, column=2).value, 'USN')
        self.assertIsNone(wb_multi['BBA - Midterm DSA'].cell(row=5, column=2).value)

        # 2. Blank course filter (All Courses for selected college) also generates separate course & exam detailed sheets
        dl_all = self.client.get(
            reverse('admin_perf_compare_download'),
            {
                'items': items_param,
                'college': str(self.college.id),
                'course': '',
                'year': '1',
                'semester': '1',
            },
        )
        self.assertEqual(dl_all.status_code, 200)
        wb_all = openpyxl.load_workbook(io.BytesIO(dl_all.content))
        for expected_sheet in ('BCA', 'BCA - Midterm DSA', 'BCA - Final DSA', 'MCA', 'MCA - Midterm DSA', 'BBA', 'BBA - Final DSA'):
            self.assertIn(expected_sheet, wb_all.sheetnames)


class AdminTrainerAndTpoHubTests(TestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model
        from college.models import College
        from tpo.models import TpoProfile
        from trainer.models import TrainerProfile

        User = get_user_model()
        self.admin_user = User.objects.create_user(
            email='hub_admin@example.com',
            password='Test-password-123!',
            first_name='Hub',
            last_name='Admin',
            role='admin',
            is_active=True,
            is_verified=True,
        )
        self.college = College.objects.create(name='Atom College')

        self.pending_trainer = User.objects.create_user(
            email='pending_trainer@example.com',
            password=None,
            first_name='Pending Trainer',
            role='trainer',
            mobile_number='+919111111111',
            is_active=False,
            is_verified=False,
        )
        TrainerProfile.objects.create(user=self.pending_trainer, skill_summary='Python, DSA')

        self.verified_trainer = User.objects.create_user(
            email='verified_trainer@example.com',
            password='Trainer-Password-123!',
            first_name='Verified Trainer',
            role='trainer',
            is_active=True,
            is_verified=True,
        )
        TrainerProfile.objects.create(user=self.verified_trainer, skill_summary='Java')

        self.pending_tpo = User.objects.create_user(
            email='pending_tpo@example.com',
            password=None,
            first_name='Pending TPO',
            role='tpo',
            mobile_number='+919222222222',
            is_active=False,
            is_verified=False,
        )
        TpoProfile.objects.create(user=self.pending_tpo, college=self.college)

        self.verified_tpo = User.objects.create_user(
            email='verified_tpo@example.com',
            password='Tpo-Password-123!',
            first_name='Verified TPO',
            role='tpo',
            is_active=True,
            is_verified=True,
        )
        TpoProfile.objects.create(user=self.verified_tpo, college=self.college)

    def test_trainer_and_tpo_hub_endpoints_and_resend(self):
        from django.core import mail
        from django.test import override_settings
        from django.urls import reverse

        self.client.force_login(self.admin_user)

        # 1. Hub page renders Trainers & TPO switch controls
        page = self.client.get(reverse('admin_trainer'))
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, 'switchTrainersBtn')
        self.assertContains(page, 'switchTposBtn')
        self.assertContains(page, 'data-tpo-list-url=')
        self.assertContains(page, 'data-resend-url=')

        # 2. Trainer list includes auth status and password state
        tr_resp = self.client.get(reverse('admin_trainer_list'))
        self.assertEqual(tr_resp.status_code, 200)
        tr_by_email = {r['email']: r for r in tr_resp.json()['results']}
        self.assertFalse(tr_by_email['pending_trainer@example.com']['password_set'])
        self.assertTrue(tr_by_email['pending_trainer@example.com']['can_resend_verification'])
        self.assertTrue(tr_by_email['verified_trainer@example.com']['password_set'])
        self.assertFalse(tr_by_email['verified_trainer@example.com']['can_resend_verification'])

        # 3. TPO list includes college, email status, and password state
        tpo_resp = self.client.get(reverse('admin_tpo_list'))
        self.assertEqual(tpo_resp.status_code, 200)
        tpo_by_email = {r['email']: r for r in tpo_resp.json()['results']}
        self.assertEqual(tpo_by_email['pending_tpo@example.com']['college_name'], 'Atom College')
        self.assertFalse(tpo_by_email['pending_tpo@example.com']['password_set'])
        self.assertTrue(tpo_by_email['pending_tpo@example.com']['can_resend_verification'])
        self.assertTrue(tpo_by_email['verified_tpo@example.com']['password_set'])
        self.assertFalse(tpo_by_email['verified_tpo@example.com']['can_resend_verification'])

        # 4. Resend works for pending TPO & Trainer, blocks already-verified user
        mail.outbox.clear()
        with override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend'):
            r1 = self.client.post(
                reverse('admin_staff_resend_verification'),
                data={'user_id': str(self.pending_tpo.id), 'role': 'tpo'},
                content_type='application/json',
            )
            self.assertEqual(r1.status_code, 200)
            self.assertEqual(r1.json()['status'], 'success')

            r2 = self.client.post(
                reverse('admin_staff_resend_verification'),
                data={'user_id': str(self.pending_trainer.id), 'role': 'trainer'},
                content_type='application/json',
            )
            self.assertEqual(r2.status_code, 200)
            self.assertEqual(r2.json()['status'], 'success')
            self.assertEqual(len(mail.outbox), 2)

            r_already = self.client.post(
                reverse('admin_staff_resend_verification'),
                data={'user_id': str(self.verified_tpo.id), 'role': 'tpo'},
                content_type='application/json',
            )
            self.assertEqual(r_already.status_code, 400)

        # After sending, email_status updates to Sent
        tpo_after = {r['email']: r for r in self.client.get(reverse('admin_tpo_list')).json()['results']}
        self.assertEqual(tpo_after['pending_tpo@example.com']['email_status'], 'Sent')

        # 5. Delete TPO cleanly
        del_resp = self.client.delete(
            reverse('admin_tpo_delete', kwargs={'tpo_id': self.pending_tpo.id})
        )
        self.assertEqual(del_resp.status_code, 200)
        self.assertTrue(del_resp.json()['success'])


@override_settings(ALLOWED_HOSTS=['testserver'])
class AdminPermanentDeleteStudentTests(TestCase):
    def setUp(self):
        self.admin_user = User.objects.create_user(
            email='del_admin@example.com',
            password='pw',
            first_name='Admin',
            role='admin',
            is_active=True,
            is_verified=True,
        )
        self.college = College.objects.create(name='Delete Test College')
        self.course = Course.objects.create(name='MCA')
        self.domain = Domain.objects.create(domain_name='Technical')

        self.active_user = User.objects.create_user(
            email='active_stu@example.com',
            password='pw',
            first_name='Active',
            last_name='Learner',
            role='student',
            is_active=True,
            is_verified=True,
        )
        self.active_profile = StudentProfile.objects.create(
            user=self.active_user,
            usn='DEL001',
            college=self.college,
            course=self.course,
            section=None,
            semester=1,
            year=1,
            batch_year=2026,
            is_current=True,
        )

        self.inactive_user = User.objects.create_user(
            email='inactive_stu@example.com',
            password='pw',
            first_name='Inactive',
            last_name='Learner',
            role='student',
            is_active=False,
            is_verified=False,
        )
        self.inactive_profile = StudentProfile.objects.create(
            user=self.inactive_user,
            usn='INACT001',
            college=self.college,
            course=self.course,
            section=None,
            semester=1,
            year=1,
            batch_year=2026,
            is_current=True,
        )

        from django.utils import timezone
        from exam.models import Exam, ExamResult, ScheduledExam

        self.exam = Exam.objects.create(
            title='Delete Check Exam',
            passing_marks=1,
            max_marks=10,
            domain=self.domain,
            duration_minutes=30,
            created_by=self.admin_user,
        )
        now = timezone.now()
        self.schedule = ScheduledExam.objects.create(
            exam=self.exam,
            college=self.college,
            course=self.course,
            semester=1,
            year=1,
            section=None,
            start_datetime=now - datetime.timedelta(minutes=5),
            end_datetime=now + datetime.timedelta(minutes=55),
            status='started',
            live_exam_monitor=True,
        )
        ExamResult.objects.create(
            exam=self.exam,
            scheduled_exam=self.schedule,
            student=self.active_profile,
            exam_title=self.exam.title,
            marks_obtained=5,
            total_marks=10,
            question_wise_breakdown=[],
            submission_status='submitted',
        )

    def test_admin_delete_student_cleans_compiler_jobs_and_live_monitor(self):
        from django.db import connection
        from django.urls import reverse
        from exam.models import ExamResult
        from exam.views import _build_live_monitor_payload

        # Before deletion: active student appears, inactive student does NOT appear
        before_usns = [row['usn'] for row in _build_live_monitor_payload(self.schedule)['students']]
        self.assertIn('DEL001', before_usns)
        self.assertNotIn('INACT001', before_usns)

        # Simulate unmanaged lms_compiler_compilerjob table with FK row
        with connection.cursor() as cursor:
            cursor.execute(
                "CREATE TABLE IF NOT EXISTS lms_compiler_compilerjob "
                "(id INTEGER PRIMARY KEY AUTOINCREMENT, student_id TEXT)"
            )
            cursor.execute(
                "INSERT INTO lms_compiler_compilerjob (student_id) VALUES (%s)",
                [str(self.active_profile.id)],
            )

        self.client.force_login(self.admin_user)
        resp = self.client.post(
            reverse('admin_delete_student', kwargs={'student_id': self.active_profile.id}),
            data={'next': '/'},
        )
        self.assertEqual(resp.status_code, 302)
        self.assertFalse(User.objects.filter(id=self.active_user.id).exists())
        self.assertFalse(StudentProfile.objects.filter(id=self.active_profile.id).exists())
        self.assertFalse(ExamResult.objects.filter(scheduled_exam=self.schedule).exists())

        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT COUNT(*) FROM lms_compiler_compilerjob WHERE student_id = %s",
                [str(self.active_profile.id)],
            )
            self.assertEqual(cursor.fetchone()[0], 0)

        after_resp = self.client.get(
            reverse('admin_exam_submissions', kwargs={'schedule_id': self.schedule.id})
        )
        self.assertEqual(after_resp.status_code, 200)
        after_usns = [row['usn'] for row in after_resp.json()['students']]
        self.assertNotIn('DEL001', after_usns)
        self.assertNotIn('INACT001', after_usns)

        # College-admin API delete endpoint also uses permanent helper cleanly
        self.inactive_user.is_active = True
        self.inactive_user.save(update_fields=['is_active'])
        ca_resp = self.client.post(
            reverse('ca_delete_student', kwargs={'student_id': self.inactive_profile.id})
        )
        self.assertEqual(ca_resp.status_code, 200)
        self.assertFalse(User.objects.filter(id=self.inactive_user.id).exists())


@override_settings(ALLOWED_HOSTS=['testserver'])
class AdminSelectedStudentPerformanceDownloadTests(TestCase):
    def setUp(self):
        from django.utils import timezone
        from college.models import CollegeAdminProfile
        from exam.models import Exam, ExamQuestion, ExamResult, ScheduledExam

        self.admin_user = User.objects.create_user(
            email='adm_sel_perf@example.com',
            password='pw',
            first_name='Super',
            role='admin',
            is_active=True,
            is_verified=True,
        )
        self.college_a = College.objects.create(name='Admin Perf College A')
        self.college_b = College.objects.create(name='Admin Perf College B')
        self.course = Course.objects.create(name='MCA')
        self.domain = Domain.objects.create(domain_name='Technical')

        self.ca_user = User.objects.create_user(
            email='ca_sel_perf@example.com',
            password='pw',
            first_name='CollegeAdmin',
            role='college_admin',
            is_active=True,
            is_verified=True,
        )
        CollegeAdminProfile.objects.create(user=self.ca_user, college=self.college_a)

        self.stu_a1_user = User.objects.create_user(
            email='stu_a1@example.com', password='pw', first_name='Alpha', last_name='One',
            role='student', is_active=True, is_verified=True,
        )
        self.stu_a1 = StudentProfile.objects.create(
            user=self.stu_a1_user, usn='A001', college=self.college_a,
            course=self.course, semester=1, year=1, batch_year=2026, is_current=True,
        )

        self.stu_a2_user = User.objects.create_user(
            email='stu_a2@example.com', password='pw', first_name='Beta', last_name='Two',
            role='student', is_active=True, is_verified=True,
        )
        self.stu_a2 = StudentProfile.objects.create(
            user=self.stu_a2_user, usn='A002', college=self.college_a,
            course=self.course, semester=1, year=1, batch_year=2026, is_current=True,
        )

        self.stu_b1_user = User.objects.create_user(
            email='stu_b1@example.com', password='pw', first_name='Other', last_name='Col',
            role='student', is_active=True, is_verified=True,
        )
        self.stu_b1 = StudentProfile.objects.create(
            user=self.stu_b1_user, usn='B001', college=self.college_b,
            course=self.course, semester=1, year=1, batch_year=2026, is_current=True,
        )

        self.exam = Exam.objects.create(
            title='Admin Single Report Exam', passing_marks=40, max_marks=100,
            domain=self.domain, duration_minutes=30, created_by=self.admin_user,
        )
        q1 = ExamQuestion.objects.create(
            exam=self.exam, question_text='Q1', type='MCQ', marks=100,
        )
        now = timezone.now()
        self.sched = ScheduledExam.objects.create(
            exam=self.exam, college=self.college_a, course=self.course,
            semester=1, year=1,
            start_datetime=now - datetime.timedelta(hours=2),
            end_datetime=now + datetime.timedelta(hours=2),
            status='started',
        )
        self.res_a1 = ExamResult.objects.create(
            exam=self.exam, scheduled_exam=self.sched, student=self.stu_a1,
            exam_title=self.exam.title, marks_obtained=75, total_marks=100,
            question_wise_breakdown=[{'question_id': str(q1.id), 'marks_awarded': 75}],
            submission_status='submitted',
        )

    def test_admin_single_and_selected_student_download_and_scoping(self):
        from django.urls import reverse

        self.client.force_login(self.admin_user)

        # 1. Performance page includes selection & drawer download controls
        page_resp = self.client.get(reverse('admin_student_performance_page'))
        self.assertEqual(page_resp.status_code, 200)
        self.assertContains(page_resp, 'id="adminSelectAllStudentsCb"')
        self.assertContains(page_resp, 'id="adminDownloadSelectedBtn"')
        self.assertContains(page_resp, 'id="drawerDownloadStudentBtn"')

        # 2. Result detail endpoint includes student_id for single-click drawer download
        det_resp = self.client.get(
            reverse('admin_perf_result_detail'),
            {'type': 'exam', 'id': str(self.res_a1.id)},
        )
        self.assertEqual(det_resp.status_code, 200)
        self.assertEqual(det_resp.json()['student_id'], str(self.stu_a1.id))

        # 3. Single-student GET download works and returns student Excel report
        single_resp = self.client.get(
            reverse('admin_perf_selected_students_download'),
            {'students': str(self.stu_a1.id)},
        )
        self.assertEqual(single_resp.status_code, 200)
        self.assertIn('Student_Report_A001', single_resp['Content-Disposition'])
        wb_single = openpyxl.load_workbook(io.BytesIO(single_resp.content))
        self.assertIn('Selected Summary', wb_single.sheetnames)
        self.assertIn('Detailed Attempts', wb_single.sheetnames)
        self.assertEqual(wb_single['Selected Summary'].cell(row=5, column=2).value, 'A001')

        # 4. Empty selection returns 400
        empty_resp = self.client.post(
            reverse('admin_perf_selected_students_download'),
            {'students': ''},
        )
        self.assertEqual(empty_resp.status_code, 400)

        # 5. College Admin scoping blocks exporting another college's student
        self.client.force_login(self.ca_user)
        cross_resp = self.client.post(
            reverse('admin_perf_selected_students_download'),
            {'students': str(self.stu_b1.id)},
        )
        self.assertEqual(cross_resp.status_code, 404)

        # 6. College Admin multi-student download includes Not Taken for stu_a2 and drops stu_b1
        ca_multi = self.client.post(
            reverse('admin_perf_selected_students_download'),
            {'students': f"{self.stu_a1.id},{self.stu_a2.id},{self.stu_b1.id}", 'type': 'exam'},
        )
        self.assertEqual(ca_multi.status_code, 200)
        wb_multi = openpyxl.load_workbook(io.BytesIO(ca_multi.content))
        summary_ws = wb_multi['Selected Summary']
        usns = [
            summary_ws.cell(row=r, column=2).value
            for r in range(5, summary_ws.max_row + 1)
            if summary_ws.cell(row=r, column=2).value
        ]
        self.assertEqual(set(usns), {'A001', 'A002'})
        self.assertNotIn('B001', usns)

        detail_ws = wb_multi['Detailed Attempts']
        statuses = {
            (detail_ws.cell(row=r, column=2).value, detail_ws.cell(row=r, column=7).value): detail_ws.cell(row=r, column=11).value
            for r in range(5, detail_ws.max_row + 1)
            if detail_ws.cell(row=r, column=2).value
        }
        self.assertEqual(statuses.get(('A001', 'Admin Single Report Exam')), 'Passed')
        self.assertEqual(statuses.get(('A002', 'Admin Single Report Exam')), 'Not Taken')


@override_settings(
    ALLOWED_HOSTS=['testserver'],
    DEFAULT_FROM_EMAIL='noreply@example.com',
    EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
)
class AdminStudentExcelTemplateTests(TestCase):
    def setUp(self):
        self.admin_user = User.objects.create_user(
            email='tpl_admin@example.com',
            password='pw',
            first_name='Admin',
            role='admin',
            is_active=True,
            is_verified=True,
        )
        self.college = College.objects.create(name='Template College')
        self.course = Course.objects.create(name='MCA')
        self.section = Section.objects.create(name='A')

    def test_admin_registration_renders_template_download_and_roundtrip_upload_works(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        from django.urls import reverse

        self.client.force_login(self.admin_user)

        reg_resp = self.client.get(reverse('admin_registration'))
        self.assertEqual(reg_resp.status_code, 200)
        self.assertContains(reg_resp, reverse('admin_download_student_template'))
        self.assertContains(reg_resp, 'Download Excel Template')

        tpl_resp = self.client.get(reverse('admin_download_student_template'))
        self.assertEqual(tpl_resp.status_code, 200)
        self.assertIn('admin_student_registration_template.xlsx', tpl_resp['Content-Disposition'])

        wb = openpyxl.load_workbook(io.BytesIO(tpl_resp.content))
        self.assertIn('Student Upload Template', wb.sheetnames)
        self.assertIn('Reference Values', wb.sheetnames)

        ws = wb['Student Upload Template']
        headers = [ws.cell(row=1, column=c).value for c in range(1, 12)]
        self.assertEqual(
            headers,
            [
                'first_name', 'email', 'usn', 'college', 'course',
                'section', 'semester', 'year', 'year_of_passing', 'gender', 'mobile_number',
            ],
        )

        ref_ws = wb['Reference Values']
        self.assertEqual(ref_ws.cell(row=2, column=1).value, 'Template College')
        self.assertEqual(ref_ws.cell(row=2, column=2).value, 'MCA')
        self.assertEqual(ref_ws.cell(row=2, column=3).value, 'A')

        # Upload the exact downloaded template directly through Admin Bulk Upload
        upload_file = SimpleUploadedFile(
            'admin_student_registration_template.xlsx',
            tpl_resp.content,
            content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        )
        post_resp = self.client.post(
            reverse('admin_registration'),
            {'student_bulk': '1', 'excel_file': upload_file},
        )
        self.assertEqual(post_resp.status_code, 302)
        self.assertTrue(
            StudentProfile.objects.filter(
                user__email='john.doe@example.com',
                college=self.college,
                course=self.course,
                section=self.section,
            ).exists()
        )

        # Single student registration saves chosen Year of Passing (batch_year) and starts at 2026
        self.assertContains(reg_resp, 'Year of Passing')
        self.assertContains(reg_resp, '<option value="2026"')
        self.assertNotContains(reg_resp, '<option value="2020"')
        single_resp = self.client.post(
            reverse('admin_registration'),
            {
                'student_single': '1',
                'first_name': 'Passing Single',
                'email': 'pass_single@example.com',
                'mobile_number': '+919876543222',
                'gender': 'Female',
                'usn': 'YOP001',
                'college': str(self.college.id),
                'course': str(self.course.id),
                'section': self.section.name,
                'semester': '1',
                'year': '1',
                'batch_year': '2028',
            },
        )
        self.assertEqual(single_resp.status_code, 302)
        self.assertEqual(
            StudentProfile.objects.get(user__email='pass_single@example.com').batch_year,
            2028,
        )

        # Custom year_of_passing in bulk upload updates saved batch_year
        custom_wb = openpyxl.Workbook()
        cws = custom_wb.active
        cws.append(headers)
        cws.append([
            'Passing Bulk', 'pass_bulk@example.com', 'YOP002',
            'Template College', 'MCA', 'A', 1, 1, 2027, 'Male', '9876543233',
        ])
        cbuf = io.BytesIO()
        custom_wb.save(cbuf)
        cbuf.seek(0)
        custom_upload = SimpleUploadedFile(
            'custom_yop.xlsx',
            cbuf.read(),
            content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        )
        self.client.post(reverse('admin_registration'), {'student_bulk': '1', 'excel_file': custom_upload})
        self.assertEqual(
            StudentProfile.objects.get(user__email='pass_bulk@example.com').batch_year,
            2027,
        )


@override_settings(ALLOWED_HOSTS=['testserver'])
class AdminScheduleSlotRangeTests(TestCase):
    def setUp(self):
        self.admin_user = User.objects.create_user(
            email='sched_slot_admin@example.com',
            password='pw',
            first_name='Admin',
            role='admin',
            is_active=True,
            is_verified=True,
        )
        self.college = College.objects.create(name='Slot College')
        self.course = Course.objects.create(name='CSE')
        self.section = Section.objects.create(name='A')
        self.domain = Domain.objects.create(domain_name='Aptitude')

    def test_schedule_page_and_endpoints_support_slots_1_to_10(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        from django.urls import reverse

        self.client.force_login(self.admin_user)

        # 1. Schedule page renders Slot 1 through Slot 10
        page = self.client.get(reverse('admin_schedule_page'))
        self.assertEqual(page.status_code, 200)
        for s in range(1, 11):
            self.assertContains(page, f'<option value="{s}">Slot {s}</option>')

        # 2. Single create succeeds for Slot 10 and rejects Slot 11
        ok_resp = self.client.post(
            reverse('create_schedule'),
            {
                'date': '2026-12-20',
                'slot_no': '10',
                'college': str(self.college.id),
                'course': str(self.course.id),
                'section': self.section.name,
                'semester': '1',
                'year': '1',
                'domain': str(self.domain.id),
            },
        )
        self.assertEqual(ok_resp.status_code, 200)
        self.assertTrue(ok_resp.json()['success'])
        sched = SessionSchedule.objects.get(college=self.college, slot_no=10)
        sched.full_clean(exclude=['trainer'])  # Validates model choices include 10

        bad_resp = self.client.post(
            reverse('create_schedule'),
            {
                'date': '2026-12-20',
                'slot_no': '11',
                'college': str(self.college.id),
                'course': str(self.course.id),
                'section': self.section.name,
                'semester': '1',
                'year': '1',
                'domain': str(self.domain.id),
            },
        )
        self.assertEqual(bad_resp.status_code, 400)

        # 3. Bulk create supports Slot 8 and rejects Slot 11
        bulk_ok = self.client.post(
            reverse('bulk_create_schedule'),
            data={
                'schedules': [{
                    'date': '2026-12-21',
                    'slot_no': 8,
                    'college': str(self.college.id),
                    'course': str(self.course.id),
                    'section': self.section.name,
                    'semester': 1,
                    'year': 1,
                    'domain': str(self.domain.id),
                }]
            },
            content_type='application/json',
        )
        self.assertEqual(bulk_ok.status_code, 200)
        self.assertTrue(SessionSchedule.objects.filter(college=self.college, slot_no=8).exists())

        bulk_bad = self.client.post(
            reverse('bulk_create_schedule'),
            data={
                'schedules': [{
                    'date': '2026-12-21',
                    'slot_no': 11,
                    'college': str(self.college.id),
                    'course': str(self.course.id),
                    'section': self.section.name,
                    'semester': 1,
                    'year': 1,
                    'domain': str(self.domain.id),
                }]
            },
            content_type='application/json',
        )
        self.assertEqual(bulk_bad.status_code, 400)

        # 4. Excel upload accepts Slot 9 and rejects Slot 11
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.append(['Date', 'Slot', 'College', 'Course', 'Section', 'Year', 'Semester', 'Domain'])
        ws.append(['2026-12-22', 9, 'Slot College', 'CSE', 'A', 1, 1, 'Aptitude'])
        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)
        up_ok = SimpleUploadedFile('sched9.xlsx', buf.read(), content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
        xl_ok = self.client.post(reverse('bulk_upload_schedule_excel'), {'file': up_ok})
        self.assertEqual(xl_ok.status_code, 200)
        self.assertTrue(SessionSchedule.objects.filter(college=self.college, slot_no=9).exists())

        wb_bad = openpyxl.Workbook()
        ws_bad = wb_bad.active
        ws_bad.append(['Date', 'Slot', 'College', 'Course', 'Section', 'Year', 'Semester', 'Domain'])
        ws_bad.append(['2026-12-23', 11, 'Slot College', 'CSE', 'A', 1, 1, 'Aptitude'])
        buf_bad = io.BytesIO()
        wb_bad.save(buf_bad)
        buf_bad.seek(0)
        up_bad = SimpleUploadedFile('sched11.xlsx', buf_bad.read(), content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
        xl_bad = self.client.post(reverse('bulk_upload_schedule_excel'), {'file': up_bad})
        self.assertEqual(xl_bad.status_code, 400)

        # 5. Update schedule accepts Slot 7 and rejects Slot 11
        upd_ok = self.client.post(
            reverse('update_session_schedule', kwargs={'schedule_id': sched.id}),
            {'slot_no': '7'},
        )
        self.assertEqual(upd_ok.status_code, 200)
        sched.refresh_from_db()
        self.assertEqual(sched.slot_no, 7)

        upd_bad = self.client.post(
            reverse('update_session_schedule', kwargs={'schedule_id': sched.id}),
            {'slot_no': '11'},
        )
        self.assertEqual(upd_bad.status_code, 400)
>>>>>>> Stashed changes
