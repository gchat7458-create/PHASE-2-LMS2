import io
import openpyxl
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import RequestFactory, TestCase, override_settings
from django.urls import reverse

from admin_panel.forms import (
    BulkStudentUploadForm,
    StudentRegistrationForm as AdminStudentRegistrationForm,
)
from college.college_admin_forms import (
    CollegeScopedBulkUploadForm,
    CollegeScopedStudentForm,
)
from college.models import (
    College,
    CollegeCourse,
    CollegeCourseSection,
    CollegeFeatureAccess,
    Course,
    Section,
)
from student.models import StudentProfile
from users.forms import StudentRegistrationForm as PublicStudentRegistrationForm
from users.models import User


@override_settings(
    ALLOWED_HOSTS=['testserver'],
    DEFAULT_FROM_EMAIL='noreply@example.com',
    EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
)
class CollegeStudentCapacityTests(TestCase):
    def setUp(self):
        self.request = RequestFactory().post('/register/', HTTP_HOST='testserver')
        self.college = College.objects.create(name='Atom Test College')
        self.course = Course.objects.create(name='B.TECH CSE')
        self.section = Section.objects.create(name='A')
        cc = CollegeCourse.objects.create(college=self.college, course=self.course)
        CollegeCourseSection.objects.create(college_course=cc, section=self.section)
        self.features = CollegeFeatureAccess.get_for_college(self.college)

    def _public_form_data(self, email, usn):
        return {
            'email': email,
            'first_name': 'Test Student',
            'mobile_number': '+919876543210',
            'gender': 'Male',
            'usn': usn,
            'college': self.college.id,
            'course': self.course.id,
            'section': self.section.name,
            'semester': 1,
            'year': 1,
            'batch_year': 2025,
        }

    def _make_excel_upload(self, rows, include_college=False):
        wb = openpyxl.Workbook()
        ws = wb.active
        headers = ['first_name', 'email', 'usn']
        if include_college:
            headers.append('college')
        headers.extend(['course', 'section', 'semester', 'year', 'gender', 'mobile_number'])
        ws.append(headers)
        for row in rows:
            ws.append(row)
        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)
        return SimpleUploadedFile(
            'students.xlsx',
            buf.read(),
            content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        )

    def test_public_registration_blocked_when_limit_reached(self):
        self.features.max_students = 1
        self.features.save()

        form1 = PublicStudentRegistrationForm(data=self._public_form_data('one@gmail.com', 'USN001'))
        self.assertTrue(form1.is_valid(), form1.errors)
        form1.save()

        form2 = PublicStudentRegistrationForm(data=self._public_form_data('two@gmail.com', 'USN002'))
        self.assertFalse(form2.is_valid())
        self.assertIn('college', form2.errors)
        self.assertIn('limit reached', form2.errors['college'][0].lower())
        self.assertEqual(
            StudentProfile.objects.filter(college=self.college, is_current=True).count(),
            1,
        )

    def test_public_registration_save_enforces_limit_under_direct_call(self):
        self.features.max_students = 1
        self.features.save()

        form1 = PublicStudentRegistrationForm(data=self._public_form_data('one@gmail.com', 'USN001'))
        self.assertTrue(form1.is_valid(), form1.errors)

        form2 = PublicStudentRegistrationForm(data=self._public_form_data('two@gmail.com', 'USN002'))
        self.assertTrue(form2.is_valid(), form2.errors)

        form1.save()
        with self.assertRaises(ValidationError):
            form2.save()

        self.assertFalse(User.objects.filter(email='two@gmail.com').exists())
        self.assertEqual(
            StudentProfile.objects.filter(college=self.college, is_current=True).count(),
            1,
        )

    def test_zero_max_students_allows_unlimited_registrations(self):
        self.features.max_students = 0
        self.features.save()

        for idx in (1, 2):
            form = PublicStudentRegistrationForm(
                data=self._public_form_data(f'student{idx}@gmail.com', f'UNLIM00{idx}')
            )
            self.assertTrue(form.is_valid(), form.errors)
            form.save()

        self.assertEqual(
            StudentProfile.objects.filter(college=self.college, is_current=True).count(),
            2,
        )

    def test_admin_and_college_admin_single_forms_enforce_limit_and_allow_existing_student(self):
        self.features.max_students = 1
        self.features.save()

        cform1 = CollegeScopedStudentForm(
            data={
                'first_name': 'First Student',
                'email': 'first@example.com',
                'mobile_number': '+919876543210',
                'gender': 'Male',
                'usn': 'COL001',
                'course': self.course.id,
                'section': self.section.name,
                'semester': 1,
                'year': 1,
            },
            college=self.college,
        )
        self.assertTrue(cform1.is_valid(), cform1.errors)
        cform1.save(self.request)

        # New student via College Admin form is blocked
        cform2 = CollegeScopedStudentForm(
            data={
                'first_name': 'Second Student',
                'email': 'second@example.com',
                'mobile_number': '+919876543211',
                'gender': 'Female',
                'usn': 'COL002',
                'course': self.course.id,
                'section': self.section.name,
                'semester': 1,
                'year': 1,
            },
            college=self.college,
        )
        self.assertFalse(cform2.is_valid())
        self.assertIn('limit reached', str(cform2.non_field_errors()).lower())

        # New student via Super Admin form is blocked
        aform = AdminStudentRegistrationForm(
            data={
                'first_name': 'Admin Second',
                'email': 'adminsecond@example.com',
                'mobile_number': '+919876543212',
                'gender': 'Male',
                'usn': 'ADM002',
                'college': self.college.id,
                'course': self.course.id,
                'section': self.section.name,
                'semester': 1,
                'year': 1,
            }
        )
        self.assertFalse(aform.is_valid())
        self.assertIn('college', aform.errors)

        # Updating/promoting existing student in the same college via bulk upload
        # does not consume an extra seat
        promote_excel = self._make_excel_upload([
            ['First Student', 'first@example.com', 'COL001', 'B.TECH CSE', 'A', 2, 1, 'Male', '9876543210'],
        ])
        promote_bulk = CollegeScopedBulkUploadForm(files={'excel_file': promote_excel})
        self.assertTrue(promote_bulk.is_valid(), promote_bulk.errors)
        created, failed = promote_bulk.process(self.request, self.college)
        self.assertEqual(created, ['first@example.com'])
        self.assertEqual(failed, [])
        self.assertEqual(
            StudentProfile.objects.filter(college=self.college, is_current=True).count(),
            1,
        )

    def test_public_register_view_shows_limit_error(self):
        self.features.max_students = 1
        self.features.save()

        form1 = PublicStudentRegistrationForm(data=self._public_form_data('one@gmail.com', 'USN001'))
        self.assertTrue(form1.is_valid(), form1.errors)
        form1.save()

        response = self.client.post(
            reverse('student_register'),
            data=self._public_form_data('two@gmail.com', 'USN002'),
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Student registration limit reached')
        self.assertFalse(User.objects.filter(email='two@gmail.com').exists())

    def test_bulk_uploads_stop_creating_students_once_limit_reached(self):
        self.features.max_students = 2
        self.features.save()

        college_excel = self._make_excel_upload([
            ['One', 'b1@example.com', 'BLK001', 'B.TECH CSE', 'A', 1, 1, 'Male', '9876543210'],
            ['Two', 'b2@example.com', 'BLK002', 'B.TECH CSE', 'A', 1, 1, 'Female', '9876543211'],
            ['Three', 'b3@example.com', 'BLK003', 'B.TECH CSE', 'A', 1, 1, 'Male', '9876543212'],
        ])
        cbulk = CollegeScopedBulkUploadForm(files={'excel_file': college_excel})
        self.assertTrue(cbulk.is_valid(), cbulk.errors)
        created, failed = cbulk.process(self.request, self.college)
        self.assertEqual(len(created), 2)
        self.assertEqual(len(failed), 1)
        self.assertIn('limit reached', failed[0]['error'].lower())

        admin_excel = self._make_excel_upload(
            [
                ['Four', 'b4@example.com', 'BLK004', self.college.name, 'B.TECH CSE', 'A', 1, 1, 'Male', '9876543213'],
            ],
            include_college=True,
        )
        abulk = BulkStudentUploadForm(files={'excel_file': admin_excel})
        self.assertTrue(abulk.is_valid(), abulk.errors)
        a_created, a_failed, _ = abulk.process(self.request)
        self.assertEqual(len(a_created), 0)
        self.assertEqual(len(a_failed), 1)
        self.assertIn('limit reached', a_failed[0]['error'].lower())


@override_settings(ALLOWED_HOSTS=['testserver'])
class CollegeSectionNoneStudentListingTests(TestCase):
    def setUp(self):
        self.admin_user = User.objects.create_user(
            email='col_admin@example.com',
            password='pw',
            first_name='Admin',
            role='admin',
            is_active=True,
            is_verified=True,
        )
        self.college = College.objects.create(name='Kle Test')
        self.course = Course.objects.create(name='MCA')
        self.stu_user = User.objects.create_user(
            email='nosec_stu@example.com',
            password='pw',
            first_name='NoSec',
            last_name='Student',
            role='student',
            is_active=True,
            is_verified=True,
        )
        self.profile = StudentProfile.objects.create(
            user=self.stu_user,
            usn='NOSEC001',
            college=self.college,
            course=self.course,
            section=None,
            year=1,
            semester=1,
            batch_year=2026,
            is_current=True,
        )

    def test_section_none_students_listed_in_admin_batch_and_group_api(self):
        self.client.force_login(self.admin_user)

        list_url = reverse(
            'college_students_list',
            kwargs={
                'college_id': self.college.id,
                'year': 1,
                'semester': 1,
                'section': 'None',
                'course': 'MCA',
                'batch_year': 2026,
            },
        )
        list_resp = self.client.get(list_url)
        self.assertEqual(list_resp.status_code, 200)
        self.assertContains(list_resp, 'NOSEC001')

        group_resp = self.client.get(
            reverse('college_students'),
            {
                'college': str(self.college.id),
                'year': 1,
                'semester': 1,
                'section': 'None',
                'course': 'MCA',
            },
        )
        self.assertEqual(group_resp.status_code, 200)
        students = group_resp.json()['students']
        self.assertEqual(len(students), 1)
        self.assertEqual(students[0]['usn'], 'NOSEC001')
        self.assertEqual(students[0]['section'], 'None')

    def test_college_admin_single_and_bulk_year_of_passing(self):
        from college.models import CollegeAdminProfile

        ca_user = User.objects.create_user(
            email='ca_yop@example.com', password='pw', first_name='CA',
            role='college_admin', is_active=True, is_verified=True,
        )
        CollegeAdminProfile.objects.create(user=ca_user, college=self.college)
        sec = Section.objects.create(name='A')

        self.client.force_login(ca_user)
        tpl_resp = self.client.get(reverse('download_student_template'))
        self.assertEqual(tpl_resp.status_code, 200)
        wb_tpl = openpyxl.load_workbook(io.BytesIO(tpl_resp.content))
        tpl_headers = [wb_tpl.active.cell(row=1, column=c).value for c in range(1, 11)]
        self.assertIn('year_of_passing', tpl_headers)

        cform = CollegeScopedStudentForm(
            data={
                'first_name': 'CA Single',
                'email': 'ca_single_yop@example.com',
                'mobile_number': '+919876543255',
                'gender': 'Male',
                'usn': 'CAYOP01',
                'course': self.course.id,
                'section': sec.name,
                'semester': '1',
                'year': '1',
                'batch_year': '2029',
            },
            college=self.college,
        )
        self.assertTrue(cform.is_valid(), cform.errors)
        prof, _ = cform.save(RequestFactory().post('/'))
        self.assertEqual(prof.batch_year, 2029)

        bulk_wb = openpyxl.Workbook()
        bws = bulk_wb.active
        bws.append(['first_name', 'email', 'usn', 'course', 'section', 'semester', 'year', 'year_of_passing', 'gender', 'mobile_number'])
        bws.append(['CA Bulk', 'ca_bulk_yop@example.com', 'CAYOP02', 'MCA', 'A', 1, 1, 2027, 'Female', '9876543256'])
        buf = io.BytesIO()
        bulk_wb.save(buf)
        buf.seek(0)
        up = SimpleUploadedFile('ca_bulk.xlsx', buf.read(), content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
        bulk_form = CollegeScopedBulkUploadForm(files={'excel_file': up})
        self.assertTrue(bulk_form.is_valid(), bulk_form.errors)
        created, failed = bulk_form.process(RequestFactory().post('/'), self.college)
        self.assertEqual(created, ['ca_bulk_yop@example.com'])
        self.assertEqual(failed, [])
        self.assertEqual(StudentProfile.objects.get(usn='CAYOP02').batch_year, 2027)
