from django.contrib.auth import get_user_model
from django.db import connection
from django.test import TestCase
from django.urls import reverse

from college.models import College, Course, Section
from student.models import StudentProfile


class StudentDeletionCleanupTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.admin = User.objects.create_user(
            email='deladmin@example.com',
            password='secret123',
            first_name='Admin',
            role='admin',
            is_active=True,
            is_verified=True,
        )
        self.college = College.objects.create(name='Delete Test College')
        self.course = Course.objects.create(name='MCA')
        self.section = Section.objects.create(name='A')
        self.student_user = User.objects.create_user(
            email='delstudent@example.com',
            password='secret123',
            first_name='Delete Student',
            role='student',
            is_active=True,
        )
        self.profile = StudentProfile.objects.create(
            user=self.student_user,
            usn='DEL001',
            college=self.college,
            course=self.course,
            section=self.section,
            semester=1,
            year=1,
        )

    def test_admin_delete_student_cleans_up_legacy_compiler_job_fk(self):
        with connection.cursor() as cursor:
            cursor.execute("PRAGMA foreign_keys = ON")
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS lms_compiler_compilerjob (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    student_id CHAR(32) NOT NULL REFERENCES student_studentprofile(id)
                )
                """
            )
            cursor.execute(
                "INSERT INTO lms_compiler_compilerjob (student_id) VALUES (%s)",
                [self.profile.pk.hex],
            )

        self.client.force_login(self.admin)
        resp = self.client.post(
            reverse('admin_delete_student', kwargs={'student_id': self.profile.id})
        )
        self.assertEqual(resp.status_code, 302)
        self.assertFalse(StudentProfile.objects.filter(id=self.profile.id).exists())
        self.assertFalse(get_user_model().objects.filter(id=self.student_user.id).exists())

        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT COUNT(*) FROM lms_compiler_compilerjob WHERE student_id = %s",
                [self.profile.pk.hex],
            )
            self.assertEqual(cursor.fetchone()[0], 0)
            cursor.execute("DROP TABLE IF EXISTS lms_compiler_compilerjob")

    def test_delete_student_succeeds_without_legacy_table(self):
        self.client.force_login(self.admin)
        resp = self.client.post(
            reverse('admin_delete_student', kwargs={'student_id': self.profile.id})
        )
        self.assertEqual(resp.status_code, 302)
        self.assertFalse(StudentProfile.objects.filter(id=self.profile.id).exists())


class ATSResumeGeneratorTests(TestCase):
    def setUp(self):
        import tempfile
        self._media_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self._media_dir.cleanup)

        from college.models import CollegeFeatureAccess
        User = get_user_model()
        self.college = College.objects.create(name='ATS Test College')
        CollegeFeatureAccess.objects.update_or_create(
            college=self.college,
            defaults={'enable_resumes': True},
        )
        self.course = Course.objects.create(name='MCA')
        self.section = Section.objects.create(name='A')
        self.student_user = User.objects.create_user(
            email='atsstudent@example.com',
            password='secret123',
            first_name='ATS Student',
            role='student',
            is_active=True,
        )
        self.profile = StudentProfile.objects.create(
            user=self.student_user,
            usn='ATS001',
            college=self.college,
            course=self.course,
            section=self.section,
            semester=1,
            year=1,
            is_current=True,
        )

    @staticmethod
    def _extract_pdf_text(pdf_bytes):
        import base64
        import re
        import zlib

        chunks = []
        for match in re.finditer(rb'stream[\r\n]+(.*?)[\r\n]*endstream', pdf_bytes, flags=re.DOTALL):
            stream_data = match.group(1).strip()
            if stream_data.endswith(b'~>'):
                try:
                    stream_data = base64.a85decode(stream_data[:-2], adobe=False)
                except ValueError:
                    pass
            try:
                decompressed = zlib.decompress(stream_data)
            except zlib.error:
                decompressed = stream_data
            chunks.append(decompressed.decode('latin-1', errors='ignore'))
        return '\n'.join(chunks)

    def test_build_ats_resume_pdf_generates_selectable_text_and_respects_optional_flags(self):
        from student.ats_resume import build_ats_resume_pdf

        payload = {
            'full_name': 'Aarav Sharma',
            'email': 'aarav@example.com',
            'phone': '+91 9876543210',
            'linkedin': 'https://linkedin.com/in/aarav',
            'github': 'https://github.com/aarav',
            'address': 'Bengaluru, India',
            'objective': 'Software engineer focused on Python backend systems.',
            'technical_skills': ['Python', 'Django', 'PostgreSQL'],
            'personal_skills': ['Problem Solving'],
            'languages': 'English, Hindi',
            'experience': [
                {
                    'title': 'Backend Developer',
                    'company': 'Acme Corp',
                    'date': '2024 - 2025',
                    'description': ['Built REST APIs serving 10k requests/day.'],
                }
            ],
            'projects': [
                {
                    'name': 'LMS Portal',
                    'tech': 'Django, PostgreSQL',
                    'desc': 'Learning platform.',
                    'roles': ['Designed schema and tests.'],
                    'team': '3',
                }
            ],
            'education': [
                {
                    'degree': 'MCA',
                    'field': 'Computer Applications',
                    'university': 'VTU',
                    'year': '2025',
                    'gpa': '8.9',
                }
            ],
            'certifications': 'AWS Cloud Practitioner',
            'dob': '01-01-2001',
            'gender': 'Male',
            'father_name': 'Rajesh Sharma',
            'declaration': 'I hereby declare that the above information is true.',
            'include_personal_details': False,
            'include_declaration': False,
        }

        pdf_bytes = build_ats_resume_pdf(payload)
        self.assertTrue(pdf_bytes.startswith(b'%PDF-'))

        pdf_text = self._extract_pdf_text(pdf_bytes)
        self.assertIn('Aarav Sharma', pdf_text)
        self.assertIn('PROFESSIONAL SUMMARY', pdf_text)
        self.assertIn('SKILLS', pdf_text)
        self.assertIn('WORK EXPERIENCE', pdf_text)
        self.assertIn('PROJECTS', pdf_text)
        self.assertIn('EDUCATION', pdf_text)
        self.assertIn('CERTIFICATIONS', pdf_text)
        self.assertNotIn('Rajesh Sharma', pdf_text)
        self.assertNotIn('DECLARATION', pdf_text)

        payload['include_personal_details'] = True
        payload['include_declaration'] = True
        pdf_with_opt = build_ats_resume_pdf(payload)
        pdf_opt_text = self._extract_pdf_text(pdf_with_opt)
        self.assertIn('Rajesh Sharma', pdf_opt_text)
        self.assertIn('DECLARATION', pdf_opt_text)

    def test_generate_ats_resume_endpoint_saves_pdf_and_validates_required_fields(self):
        import json
        from django.test import override_settings

        self.client.force_login(self.student_user)
        url = reverse('generate_ats_resume')

        bad_resp = self.client.post(
            url,
            data=json.dumps({'full_name': '', 'email': ''}),
            content_type='application/json',
        )
        self.assertEqual(bad_resp.status_code, 400)

        with override_settings(MEDIA_ROOT=self._media_dir.name):
            resp = self.client.post(
                url,
                data=json.dumps({
                    'full_name': 'Aarav Sharma',
                    'email': 'aarav@example.com',
                    'objective': 'Backend developer',
                    'technical_skills': ['Python', 'Django'],
                }),
                content_type='application/json',
            )
            self.assertEqual(resp.status_code, 200)
            self.assertEqual(resp['Content-Type'], 'application/pdf')
            self.assertEqual(resp['X-Resume-Saved'], 'true')
            self.assertTrue(resp.content.startswith(b'%PDF-'))

            self.profile.refresh_from_db()
            self.assertTrue(bool(self.profile.resume.name))
            self.assertIn('ATS_resume.pdf', self.profile.resume.name)
            self.assertEqual(self.profile.resume_data.get('full_name'), 'Aarav Sharma')
            self.assertEqual(self.profile.resume_data.get('technical_skills'), ['Python', 'Django'])

    def test_existing_resume_prefills_page_and_updates_when_regenerated(self):
        import json
        from django.test import override_settings

        self.client.force_login(self.student_user)
        with override_settings(MEDIA_ROOT=self._media_dir.name):
            first_resp = self.client.post(
                reverse('generate_ats_resume'),
                data=json.dumps({
                    'full_name': 'Aarav Sharma',
                    'email': 'aarav@example.com',
                    'objective': 'Initial summary',
                    'technical_skills': ['Python'],
                }),
                content_type='application/json',
            )
            self.assertEqual(first_resp.status_code, 200)
            first_resume_id = first_resp['X-Resume-Id']
            self.assertTrue(bool(first_resume_id))
            self.profile.refresh_from_db()
            first_path = self.profile.resume.name
            storage = self.profile.resume.storage
            self.assertTrue(storage.exists(first_path))

            # Page load exposes saved resume_data, saved-resumes list, and current PDF URL
            page_resp = self.client.get(reverse('student_resume_page'))
            self.assertEqual(page_resp.status_code, 200)
            self.assertContains(page_resp, 'saved-resume-data')
            self.assertContains(page_resp, 'saved-resumes-list-data')
            self.assertContains(page_resp, 'Initial summary')
            self.assertContains(page_resp, 'View Current PDF')

            # Draft endpoint updates saved fields for selected resume
            draft_resp = self.client.post(
                reverse('save_resume_draft'),
                data=json.dumps({
                    'resume_id': first_resume_id,
                    'full_name': 'Aarav Updated',
                    'email': 'aarav@example.com',
                    'objective': 'Updated summary draft',
                    'technical_skills': ['Python', 'Django', 'PostgreSQL'],
                }),
                content_type='application/json',
            )
            self.assertEqual(draft_resp.status_code, 200)
            self.profile.refresh_from_db()
            self.assertEqual(self.profile.resume_data.get('objective'), 'Updated summary draft')

            # Updating the selected resume replaces its old PDF file without creating duplicates
            second_resp = self.client.post(
                reverse('generate_ats_resume'),
                data=json.dumps({
                    'resume_id': first_resume_id,
                    'resume_title': 'Backend Engineer CV',
                    'full_name': 'Aarav Updated',
                    'email': 'aarav@example.com',
                    'objective': 'Final updated summary',
                    'technical_skills': ['Python', 'Django', 'PostgreSQL'],
                }),
                content_type='application/json',
            )
            self.assertEqual(second_resp.status_code, 200)
            self.assertEqual(second_resp['X-Resume-Id'], first_resume_id)
            self.profile.refresh_from_db()
            second_path = self.profile.resume.name
            self.assertNotEqual(first_path, second_path)
            self.assertFalse(storage.exists(first_path))
            self.assertTrue(storage.exists(second_path))
            self.assertEqual(self.profile.resume_data.get('objective'), 'Final updated summary')
            pdf_text = self._extract_pdf_text(second_resp.content)
            self.assertIn('Aarav Updated', pdf_text)
            self.assertIn('Final updated summary', pdf_text)

    def test_select_multiple_saved_resumes_backfill_and_delete(self):
        import json
        from django.core.files.base import ContentFile
        from django.test import override_settings
        from student.ats_resume import build_ats_resume_pdf
        from student.models import StudentResume

        self.client.force_login(self.student_user)
        with override_settings(MEDIA_ROOT=self._media_dir.name):
            # Simulate an already-created ATS PDF with empty resume_data
            legacy_pdf = build_ats_resume_pdf({
                'full_name': 'Priya Nair',
                'email': 'priya@example.com',
                'phone': '9876543210',
                'objective': 'Data analyst with SQL and Python skills.',
                'education': [{
                    'degree': 'MCA',
                    'field': 'Computer Applications',
                    'university': 'Chanakya University',
                    'year': '2025',
                    'gpa': '8.4',
                }],
            })
            self.profile.resume.save('Priya_Nair_ATS_resume.pdf', ContentFile(legacy_pdf), save=True)

            # Visiting resume page backfills StudentResume and extracts editable fields from PDF
            page_resp = self.client.get(reverse('student_resume_page'))
            self.assertEqual(page_resp.status_code, 200)
            self.assertContains(page_resp, 'Priya Nair')
            self.assertContains(page_resp, 'Chanakya University')
            resumes = list(StudentResume.objects.filter(student=self.profile))
            self.assertEqual(len(resumes), 1)
            first_id = str(resumes[0].id)

            # Create a second resume version without overwriting the first
            second_resp = self.client.post(
                reverse('generate_ats_resume'),
                data=json.dumps({
                    'resume_title': 'Python Backend Role',
                    'full_name': 'Priya Nair',
                    'email': 'priya@example.com',
                    'objective': 'Backend Python Developer',
                    'technical_skills': ['Python', 'FastAPI'],
                }),
                content_type='application/json',
            )
            self.assertEqual(second_resp.status_code, 200)
            second_id = second_resp['X-Resume-Id']
            self.assertNotEqual(first_id, second_id)
            self.assertEqual(StudentResume.objects.filter(student=self.profile).count(), 2)

            # Selecting the first resume marks it active and returns parsed details for editing
            sel_resp = self.client.post(reverse('select_saved_resume', kwargs={'resume_id': first_id}))
            self.assertEqual(sel_resp.status_code, 200)
            sel_json = sel_resp.json()
            self.assertEqual(sel_json['resume']['resume_data']['full_name'], 'Priya Nair')
            self.assertTrue(StudentResume.objects.get(id=first_id).is_primary)
            self.assertFalse(StudentResume.objects.get(id=second_id).is_primary)

            # Deleting the first resume promotes the remaining one
            del_resp = self.client.post(reverse('delete_saved_resume', kwargs={'resume_id': first_id}))
            self.assertEqual(del_resp.status_code, 200)
            self.assertEqual(del_resp.json()['active_resume_id'], second_id)
            self.assertEqual(StudentResume.objects.filter(student=self.profile).count(), 1)
