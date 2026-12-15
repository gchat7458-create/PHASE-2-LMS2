import json
from datetime import timedelta
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from exam.models import Exam, ExamQuestion
from material.models import Domain
from pre_assessment.models import PreAssessmentExam


class PreAssessmentMobileAccessTests(TestCase):
    MOBILE_UA = 'Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36'
    DESKTOP_UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'

    def setUp(self):
        User = get_user_model()
        self.admin_user = User.objects.create_user(
            email='preadmin@example.com',
            password='secret123',
            first_name='Admin',
            role='admin',
            is_active=True,
            is_verified=True,
        )
        self.domain = Domain.objects.create(domain_name='Aptitude')
        self.exam = Exam.objects.create(
            title='One Time Assessment',
            passing_marks=1,
            max_marks=5,
            domain=self.domain,
            duration_minutes=20,
            created_by=self.admin_user,
        )
        ExamQuestion.objects.create(
            exam=self.exam,
            question_text='1+1?',
            type='MCQ',
            marks=5,
            options=['1', '2'],
            correct_answer='2',
        )

    def test_admin_create_and_update_pre_assessment_allow_mobile(self):
        self.client.force_login(self.admin_user)
        create_resp = self.client.post(
            reverse('pre_assessment_create_api'),
            data={
                'exam_id': str(self.exam.id),
                'allowed_tab_switches': 3,
                'allow_mobile': True,
            },
            content_type='application/json',
        )
        self.assertEqual(create_resp.status_code, 200)
        pre_exam = PreAssessmentExam.objects.get(code=create_resp.json()['code'])
        self.assertTrue(pre_exam.allow_mobile)

        upd_resp = self.client.post(
            reverse('pre_assessment_update_settings_api', kwargs={'pk': pre_exam.id}),
            data={'allow_mobile': False},
            content_type='application/json',
        )
        self.assertEqual(upd_resp.status_code, 200)
        pre_exam.refresh_from_db()
        self.assertFalse(pre_exam.allow_mobile)

    def test_pre_assessment_blocks_mobile_when_disabled_and_allows_when_enabled(self):
        now = timezone.now()
        pre_exam = PreAssessmentExam.objects.create(
            exam=self.exam,
            code='PREMOB',
            is_active=True,
            start_datetime=now - timedelta(minutes=10),
            end_datetime=now + timedelta(minutes=50),
            allow_mobile=False,
            registration_fields={
                'standard_fields': {
                    'usn': {'enabled': False, 'required': False},
                    'phone': {'enabled': False, 'required': False},
                    'college': {'enabled': False, 'required': False},
                    'course': {'enabled': False, 'required': False},
                    'year': {'enabled': False, 'required': False},
                    'sem': {'enabled': False, 'required': False},
                },
                'custom_fields': [],
            },
        )

        reg_url = reverse('pre_assessment_register', kwargs={'code': pre_exam.code})

        # GET on mobile blocked
        r_get_mob = self.client.get(reg_url, HTTP_USER_AGENT=self.MOBILE_UA)
        self.assertEqual(r_get_mob.status_code, 403)
        self.assertContains(r_get_mob, 'Laptop / Desktop Required', status_code=403)

        # POST on mobile (including Desktop Mode spoof) blocked
        r_post_mob = self.client.post(
            reg_url,
            data={
                'name': 'Candidate One',
                'email': 'cand1@example.com',
                'device_hints': json.dumps({
                    'user_agent': 'Mozilla/5.0 (X11; Linux x86_64)',
                    'webgl_renderer': 'Mali-G78',
                    'touch_points': 5,
                    'has_touch': True,
                    'screen_width': 390,
                    'screen_height': 844,
                }),
            },
            HTTP_USER_AGENT='Mozilla/5.0 (X11; Linux x86_64)',
        )
        self.assertEqual(r_post_mob.status_code, 403)

        # Desktop registration works, then mobile API calls are still blocked while allow_mobile=False
        r_post_desk = self.client.post(
            reg_url,
            data={'name': 'Candidate Desk', 'email': 'canddesk@example.com'},
            HTTP_USER_AGENT=self.DESKTOP_UA,
        )
        self.assertEqual(r_post_desk.status_code, 302)

        q_url = reverse('pre_assessment_get_questions_api', kwargs={'code': pre_exam.code})
        r_q_mob = self.client.get(q_url, HTTP_USER_AGENT=self.MOBILE_UA)
        self.assertEqual(r_q_mob.status_code, 403)
        self.assertEqual(r_q_mob.json().get('code'), 'MOBILE_NOT_ALLOWED')

        # Now enable allow_mobile and confirm mobile access succeeds
        pre_exam.allow_mobile = True
        pre_exam.save(update_fields=['allow_mobile'])

        r_q_mob_ok = self.client.get(q_url, HTTP_USER_AGENT=self.MOBILE_UA)
        self.assertEqual(r_q_mob_ok.status_code, 200)
        self.assertEqual(len(r_q_mob_ok.json()['questions']), 1)
