from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from college.models import College, Course, Section
from company_prep.models import Company
from student.models import StudentProfile


class CompanyPlacementDashboardTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.college = College.objects.create(name='Placement College')
        self.course = Course.objects.create(name='CSE')
        self.section = Section.objects.create(name='A')
        self.student_user = User.objects.create_user(
            email='placementstudent@example.com',
            password='secret123',
            first_name='Student One',
            role='student',
            is_active=True,
            is_verified=True,
        )
        self.student = StudentProfile.objects.create(
            user=self.student_user,
            usn='1PL21CS001',
            college=self.college,
            course=self.course,
            section=self.section,
            semester=1,
            year=1,
        )
        self.role_ase = Company.objects.create(
            name='Accenture',
            job_role='Associate Software Engineer (ASE)',
            package='4.5 - 6.5 LPA',
            place='Bengaluru / Pan India',
            year=2026,
            round1_active=True,
            round1_duration=60,
            round1_questions=45,
            round2_active=False,
            is_published=True,
        )
        self.role_ada = Company.objects.create(
            name='Accenture',
            job_role='Application Development Associate (ADA)',
            package='4.5 - 6.5 LPA',
            place='Bengaluru / Pan India',
            year=2024,
            round1_active=True,
            round1_duration=75,
            round1_questions=60,
            round2_active=False,
            is_published=True,
        )
        self.role_draft = Company.objects.create(
            name='Accenture',
            job_role='Draft Role Should Be Hidden',
            package='5 LPA',
            place='Pune',
            year=2025,
            is_published=False,
        )

    def test_company_dashboard_renders_role_cards_and_hides_unpublished(self):
        self.client.force_login(self.student_user)
        resp = self.client.get(
            reverse('company_prep:company_dashboard', kwargs={'company_id': self.role_ase.id})
        )
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Accenture Placement Dashboard')
        self.assertContains(resp, 'Back to Corporate Listings')
        self.assertContains(resp, 'Associate Software Engineer (ASE)')
        self.assertContains(resp, 'Application Development Associate (ADA)')
        self.assertContains(resp, 'Accenture Placement Paper 2026')
        self.assertContains(resp, '60 mins')
        self.assertContains(resp, '45 Questions')
        self.assertContains(resp, 'Ready')
        self.assertContains(resp, 'Start Associate Software Engineer (ASE) Assessment')
        self.assertNotContains(resp, 'Draft Role Should Be Hidden')
