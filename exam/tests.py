<<<<<<< Updated upstream
import csv
import io
import json
from datetime import timedelta

=======
import json
>>>>>>> Stashed changes
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from college.models import College, Course, Section
from material.models import Domain
<<<<<<< Updated upstream
=======
from student.models import StudentProfile
>>>>>>> Stashed changes
from .models import Exam, ExamQuestion, ScheduledExam


class ScheduleExamBulkSchedulingTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            email='trainer@example.com',
            password='secret123',
            first_name='Test',
            last_name='Trainer',
            role='trainer',
            mobile_number='+919999999999',
            gender='Male',
        )
        self.domain = Domain.objects.create(domain_name='Technical')
        self.exam = Exam.objects.create(
            title='Sample Exam',
            passing_marks=30,
            max_marks=100,
            domain=self.domain,
            duration_minutes=60,
            created_by=self.user,
        )
        self.college_1 = College.objects.create(name='College One')
        self.college_2 = College.objects.create(name='College Two')
        self.course_1 = Course.objects.create(name='CSE')
        self.course_2 = Course.objects.create(name='ECE')

    def test_bulk_schedule_exam_creates_one_schedule_per_combination(self):
        self.client.force_login(self.user)
        start_datetime = timezone.localtime(timezone.now() + timedelta(days=30)).replace(
            second=0,
            microsecond=0,
        )
        end_datetime = start_datetime + timedelta(hours=2)
        payload = {
            'college': [str(self.college_1.id), str(self.college_2.id)],
            'course': [str(self.course_1.id), str(self.course_2.id)],
            'semester': [1, 2],
            'year': [1, 2],
            'section': ['A', 'B'],
            'start_datetime': start_datetime.strftime('%Y-%m-%dT%H:%M'),
            'end_datetime': end_datetime.strftime('%Y-%m-%dT%H:%M'),
            'status': 'pending',
            'allowed_tab_switches': 3,
            'result_released': True,
            'require_attendance': True,
            'live_exam_monitor': False,
        }

        url = reverse('admin_schedule_exam', kwargs={'exam_id': self.exam.id})
        response = self.client.post(
            url,
            data=payload,
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data['status'], 'success')
        self.assertEqual(ScheduledExam.objects.count(), 16)

        schedule = ScheduledExam.objects.order_by('college__name', 'course__name', 'semester', 'year').first()
        self.assertEqual(schedule.section, 'A,B')
        self.assertTrue(schedule.result_released)
        self.assertTrue(schedule.require_attendance)
        self.assertFalse(schedule.live_exam_monitor)
<<<<<<< Updated upstream


class BulkUploadQuestionTests(TestCase):
    def setUp(self):
        self.admin = get_user_model().objects.create_user(
            email='admin@example.com',
            password='secret123',
            first_name='Test',
            last_name='Admin',
            role='admin',
            mobile_number='+919999999998',
            gender='Male',
        )
        self.exam = Exam.objects.create(
            title='Bulk Upload Exam',
            passing_marks=1,
            max_marks=2,
            domain=Domain.objects.create(domain_name='Bulk Upload'),
            duration_minutes=30,
            created_by=self.admin,
        )

    def upload_csv_rows(self, rows):
        csv_file = io.StringIO(newline='')
        writer = csv.writer(csv_file)
        writer.writerow(['question_text', 'type', 'marks', 'negative_mark', 'options', 'correct_answer'])
        writer.writerows(rows)
        uploaded_file = SimpleUploadedFile(
            'questions.csv',
            csv_file.getvalue().encode('utf-8'),
            content_type='text/csv',
        )
        self.client.force_login(self.admin)

        return self.client.post(
            reverse('admin_bulk_upload_questions', kwargs={'exam_id': self.exam.id}),
            {'file': uploaded_file},
        )

    def test_bulk_upload_accepts_csv_fields_larger_than_default_parser_limit(self):
        correct_answer = 'x' * 140_000
        response = self.upload_csv_rows([[
            'Choose the complete correct statement.',
            'MCQ',
            '2',
            '0',
            json.dumps([correct_answer, 'Other option']),
            correct_answer,
        ]])

        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()['status'], 'success')
        question = ExamQuestion.objects.get(exam=self.exam)
        self.assertEqual(question.correct_answer, correct_answer)

    def test_bulk_upload_processes_more_than_one_insert_batch(self):
        rows = [
            [f'Question {index}', 'MCQ', '1', '0', '["A","B"]', 'A']
            for index in range(501)
        ]

        response = self.upload_csv_rows(rows)

        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(ExamQuestion.objects.filter(exam=self.exam).count(), 501)

    def test_bulk_upload_rolls_back_prior_batches_when_later_row_is_invalid(self):
        rows = [
            [f'Question {index}', 'MCQ', '1', '0', '["A","B"]', 'A']
            for index in range(500)
        ]
        rows.append(['Invalid question', 'MCQ', 'not-a-number', '0', '["A","B"]', 'A'])

        response = self.upload_csv_rows(rows)

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()['error_count'], 1)
        self.assertEqual(ExamQuestion.objects.filter(exam=self.exam).count(), 0)

    def test_admin_can_add_code_question_with_empty_test_case_input(self):
        self.client.force_login(self.admin)
        response = self.client.post(
            reverse('admin_add_question', kwargs={'exam_id': self.exam.id}),
            {
                'question_text': 'Print the number three.',
                'type': 'Code',
                'section_tag': '',
                'marks': '1',
                'negative_mark': '0',
                'options': '[]',
                'correct_answer': '',
                'test_cases': json.dumps([{'input': '', 'output': '3'}]),
                'input_example': '',
                'expected_output': '',
                'expected_keywords': '[]',
                'min_characters': '0',
            },
        )

        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()['status'], 'success')
        question = ExamQuestion.objects.get(exam=self.exam)
        self.assertEqual(question.test_cases[0]['input'], '')
        self.assertEqual(question.test_cases[0]['output'], '3')

    def test_admin_can_add_mcq_true_false_and_descriptive_questions(self):
        self.client.force_login(self.admin)
        question_payloads = [
            {
                'question_text': 'Choose the correct option.',
                'type': 'MCQ',
                'options': json.dumps(['Option A', 'Option B']),
                'correct_answer': 'Option B',
            },
            {
                'question_text': 'The statement is true or false.',
                'type': 'TF',
                'options': '[]',
                'correct_answer': 'True',
            },
            {
                'question_text': 'Explain the topic.',
                'type': 'DESC',
                'options': '[]',
                'correct_answer': '',
                'expected_keywords': json.dumps(['topic']),
                'min_characters': '100',
            },
        ]

        for payload in question_payloads:
            with self.subTest(question_type=payload['type']):
                response = self.client.post(
                    reverse('admin_add_question', kwargs={'exam_id': self.exam.id}),
                    {
                        'section_tag': '',
                        'marks': '1',
                        'negative_mark': '0',
                        'test_cases': '[]',
                        'input_example': '',
                        'expected_output': '',
                        'expected_keywords': '[]',
                        'min_characters': '0',
                        **payload,
                    },
                )

                self.assertEqual(response.status_code, 200, response.content)
                self.assertEqual(response.json()['status'], 'success')
=======
        self.assertFalse(schedule.allow_mobile)

    def test_schedule_exam_allow_mobile_toggle_create_and_update(self):
        self.client.force_login(self.user)
        start_datetime = timezone.localtime(timezone.now() + timedelta(days=20)).replace(
            second=0,
            microsecond=0,
        )
        end_datetime = start_datetime + timedelta(hours=2)
        payload = {
            'college': [str(self.college_1.id)],
            'course': [str(self.course_1.id)],
            'semester': [1],
            'year': [1],
            'start_datetime': start_datetime.strftime('%Y-%m-%dT%H:%M'),
            'end_datetime': end_datetime.strftime('%Y-%m-%dT%H:%M'),
            'status': 'pending',
            'allowed_tab_switches': 3,
            'allow_mobile': True,
        }
        url = reverse('admin_schedule_exam', kwargs={'exam_id': self.exam.id})
        resp = self.client.post(url, data=payload, content_type='application/json')
        self.assertEqual(resp.status_code, 200)
        sch = ScheduledExam.objects.get(id=resp.json()['schedule_ids'][0])
        self.assertTrue(sch.allow_mobile)

        # Now toggle off via update endpoint
        update_url = reverse('admin_update_schedule', kwargs={'pk': sch.id})
        payload_update = {
            'college': str(self.college_1.id),
            'course': self.course_1.id,
            'semester': 1,
            'year': 1,
            'start_datetime': start_datetime.strftime('%Y-%m-%dT%H:%M'),
            'end_datetime': end_datetime.strftime('%Y-%m-%dT%H:%M'),
            'status': 'pending',
            'allowed_tab_switches': 3,
            'allow_mobile': False,
        }
        upd_resp = self.client.post(update_url, data=payload_update, content_type='application/json')
        self.assertEqual(upd_resp.status_code, 200)
        sch.refresh_from_db()
        self.assertFalse(sch.allow_mobile)


class ScheduledExamMobileAccessTests(TestCase):
    MOBILE_UA = 'Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36'
    DESKTOP_UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'

    def setUp(self):
        User = get_user_model()
        self.college = College.objects.create(name='Mobile Test College')
        self.course = Course.objects.create(name='CSE')
        self.section = Section.objects.create(name='A')
        self.domain = Domain.objects.create(domain_name='Coding')
        self.student_user = User.objects.create_user(
            email='mobstudent@example.com',
            password='secret123',
            first_name='Mobile Student',
            role='student',
            is_active=True,
            is_verified=True,
        )
        self.student = StudentProfile.objects.create(
            user=self.student_user,
            usn='1MS21CS001',
            college=self.college,
            course=self.course,
            section=self.section,
            semester=1,
            year=1,
        )
        self.exam = Exam.objects.create(
            title='Mobile Gate Exam',
            passing_marks=1,
            max_marks=5,
            domain=self.domain,
            duration_minutes=30,
        )
        ExamQuestion.objects.create(
            exam=self.exam,
            question_text='2+2?',
            type='MCQ',
            marks=5,
            options=['3', '4'],
            correct_answer='4',
        )
        now = timezone.now()
        self.schedule = ScheduledExam.objects.create(
            exam=self.exam,
            college=self.college,
            course=self.course,
            semester=1,
            year=1,
            section='A',
            start_datetime=now - timedelta(minutes=10),
            end_datetime=now + timedelta(minutes=50),
            status='started',
            allow_mobile=False,
        )

    def test_mobile_and_desktop_mode_spoof_blocked_when_allow_mobile_false(self):
        self.client.force_login(self.student_user)
        q_url = reverse('student_get_exam_questions', kwargs={'scheduled_exam_id': self.schedule.id})

        # 1. Direct Mobile UA
        r_mobile = self.client.get(q_url, HTTP_USER_AGENT=self.MOBILE_UA)
        self.assertEqual(r_mobile.status_code, 403)
        self.assertEqual(r_mobile.json().get('code'), 'MOBILE_NOT_ALLOWED')

        # 2. Android Desktop Mode spoof via device_hints
        spoof_hints = json.dumps({
            'user_agent': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36',
            'webgl_renderer': 'Adreno (TM) 730',
            'touch_points': 5,
            'has_touch': True,
            'screen_width': 390,
            'screen_height': 844,
        })
        r_spoof = self.client.get(q_url, {'device_hints': spoof_hints}, HTTP_USER_AGENT='Mozilla/5.0 (X11; Linux x86_64)')
        self.assertEqual(r_spoof.status_code, 403)
        self.assertEqual(r_spoof.json().get('code'), 'MOBILE_NOT_ALLOWED')

        # 3. Live update & submit also blocked on mobile
        r_live = self.client.post(
            reverse('student_live_update'),
            data={'schedule_id': str(self.schedule.id)},
            content_type='application/json',
            HTTP_USER_AGENT=self.MOBILE_UA,
        )
        self.assertEqual(r_live.status_code, 403)
        self.assertEqual(r_live.json().get('code'), 'MOBILE_NOT_ALLOWED')

        r_sub = self.client.post(
            reverse('submit_exam', kwargs={'scheduled_exam_id': self.schedule.id}),
            data={'answers': []},
            content_type='application/json',
            HTTP_USER_AGENT=self.MOBILE_UA,
        )
        self.assertEqual(r_sub.status_code, 403)
        self.assertEqual(r_sub.json().get('code'), 'MOBILE_NOT_ALLOWED')

        # 4. Desktop allowed
        r_desk = self.client.get(q_url, HTTP_USER_AGENT=self.DESKTOP_UA)
        self.assertEqual(r_desk.status_code, 200)

    def test_mobile_allowed_when_allow_mobile_true(self):
        self.schedule.allow_mobile = True
        self.schedule.save(update_fields=['allow_mobile'])
        self.client.force_login(self.student_user)

        meta_resp = self.client.get(reverse('student_get_exam'))
        self.assertEqual(meta_resp.status_code, 200)
        self.assertTrue(meta_resp.json()['exams'][0]['allow_mobile'])

        q_url = reverse('student_get_exam_questions', kwargs={'scheduled_exam_id': self.schedule.id})
        r_mobile = self.client.get(q_url, HTTP_USER_AGENT=self.MOBILE_UA)
        self.assertEqual(r_mobile.status_code, 200)
        self.assertEqual(len(r_mobile.json()['questions']), 1)


class BulkDeleteExamQuestionsTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.admin = User.objects.create_user(
            email='qadmin@example.com',
            password='secret',
            first_name='Q',
            last_name='Admin',
            role='admin',
            mobile_number='+919888888888',
            gender='Male',
        )
        self.student = User.objects.create_user(
            email='qstudent@example.com',
            password='secret',
            first_name='Q',
            last_name='Student',
            role='student',
            mobile_number='+919777777777',
            gender='Female',
        )
        self.domain = Domain.objects.create(domain_name='Mechanical')
        self.exam = Exam.objects.create(
            title='Bulk Delete Exam',
            passing_marks=10,
            max_marks=50,
            domain=self.domain,
            duration_minutes=30,
            created_by=self.admin,
        )
        self.q1 = ExamQuestion.objects.create(
            exam=self.exam, type='MCQ', question_text='Q1?', marks=1, options=['A', 'B'], correct_answer='A'
        )
        self.q2 = ExamQuestion.objects.create(
            exam=self.exam, type='MCQ', question_text='Q2?', marks=1, options=['A', 'B'], correct_answer='B'
        )
        self.q3 = ExamQuestion.objects.create(
            exam=self.exam, type='MCQ', question_text='Q3?', marks=1, options=['A', 'B'], correct_answer='A'
        )

    def test_bulk_delete_selected_questions_and_permissions(self):
        url = reverse('admin_bulk_delete_questions', kwargs={'exam_id': self.exam.id})

        # Non-admin denied / redirected
        self.client.force_login(self.student)
        denied = self.client.post(
            url,
            data={'question_ids': [self.q1.id]},
            content_type='application/json',
        )
        self.assertNotEqual(denied.status_code, 200)
        self.assertEqual(ExamQuestion.objects.filter(exam=self.exam).count(), 3)

        # Empty selection returns 400
        self.client.force_login(self.admin)
        empty_resp = self.client.post(
            url,
            data={'question_ids': []},
            content_type='application/json',
        )
        self.assertEqual(empty_resp.status_code, 400)

        # Delete q1 & q3, leave q2 intact
        ok_resp = self.client.post(
            url,
            data={'question_ids': [self.q1.id, self.q3.id]},
            content_type='application/json',
        )
        self.assertEqual(ok_resp.status_code, 200)
        body = ok_resp.json()
        self.assertEqual(body['status'], 'success')
        self.assertEqual(body['deleted_count'], 2)
        remaining_ids = list(ExamQuestion.objects.filter(exam=self.exam).values_list('id', flat=True))
        self.assertEqual(remaining_ids, [self.q2.id])

        # Assessment page includes bulk-delete endpoint attribute
        page_resp = self.client.get(reverse('admin_assessment_page'))
        self.assertEqual(page_resp.status_code, 200)
        self.assertContains(page_resp, 'data-bulk-delete-questions=')


class ExamSubmissionThankYouTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.student_user = User.objects.create_user(
            email='ty_student@example.com',
            password='secret',
            first_name='Thank',
            last_name='Student',
            role='student',
            mobile_number='+919666666666',
            gender='Female',
            is_active=True,
            is_verified=True,
        )
        self.college = College.objects.create(name='Thank You College')
        self.course = Course.objects.create(name='BCA')
        self.section = Section.objects.create(name='A')
        self.student = StudentProfile.objects.create(
            user=self.student_user,
            usn='TY001',
            college=self.college,
            course=self.course,
            section=self.section,
            semester=1,
            year=1,
        )
        self.domain = Domain.objects.create(domain_name='Aptitude')
        self.exam = Exam.objects.create(
            title='Placement Final Test',
            passing_marks=1,
            max_marks=5,
            domain=self.domain,
            duration_minutes=30,
        )
        self.q1 = ExamQuestion.objects.create(
            exam=self.exam,
            question_text='2+2?',
            type='MCQ',
            marks=5,
            options=['3', '4'],
            correct_answer='4',
        )
        now = timezone.now()
        self.schedule = ScheduledExam.objects.create(
            exam=self.exam,
            college=self.college,
            course=self.course,
            semester=1,
            year=1,
            section='A',
            start_datetime=now - timedelta(minutes=10),
            end_datetime=now + timedelta(minutes=50),
            status='started',
            result_released=False,
        )

    def test_submit_exam_returns_thank_you_redirect_and_renders_confirmation(self):
        self.client.force_login(self.student_user)
        submit_url = reverse('submit_exam', kwargs={'scheduled_exam_id': self.schedule.id})
        resp = self.client.post(
            submit_url,
            data={'answers': [{'question_id': str(self.q1.id), 'answer': '4'}]},
            content_type='application/json',
            HTTP_USER_AGENT='Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/120.0.0.0',
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertIn('/thank-you/', body['redirect_url'])
        self.assertIn(f"result_id={body['result_id']}", body['redirect_url'])

        ty_resp = self.client.get(body['redirect_url'])
        self.assertEqual(ty_resp.status_code, 200)
        self.assertContains(ty_resp, 'Thank You! Exam Submitted')
        self.assertContains(ty_resp, 'Placement Final Test')
        self.assertContains(ty_resp, 'Go to Dashboard')
        self.assertNotContains(ty_resp, 'Back to Exams')
        self.assertNotContains(ty_resp, 'View Detailed Result')

        # Exam page includes data-thank-you fallback attribute
        exam_page = self.client.get(reverse('student_exam_page'))
        self.assertEqual(exam_page.status_code, 200)
        self.assertContains(exam_page, 'data-thank-you=')

>>>>>>> Stashed changes
