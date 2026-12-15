import datetime
import io

import openpyxl
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from college.models import College, Course, Section
from exam.models import Exam, ExamQuestion, ExamResult, ScheduledExam
from material.models import Domain
from practicetest.models import PracticeResult, PracticeTest, ScheduledPracticeTest
from student.models import StudentProfile
from tpo.models import TpoProfile


class TpoPerformanceDetailedExcelTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.college = College.objects.create(name='TPO Excel College')
        self.other_college = College.objects.create(name='Other College')
        self.bca = Course.objects.create(name='BCA')
        self.mca = Course.objects.create(name='MCA')
        self.sec = Section.objects.create(name='A')
        self.domain = Domain.objects.create(domain_name='Technical')

        self.tpo_user = User.objects.create_user(
            email='tpo_excel@example.com',
            password='Test-password-123!',
            first_name='TPO',
            last_name='Lead',
            role='tpo',
            is_active=True,
            is_verified=True,
        )
        TpoProfile.objects.create(user=self.tpo_user, college=self.college)

        self.stu_bca = self._make_student('tpobca@example.com', 'BCA01', self.college, self.bca, '+919876543210')
        self.stu_mca = self._make_student('tpomca@example.com', 'MCA01', self.college, self.mca, '+919876543211')
        self.stu_other = self._make_student('othercol@example.com', 'OTH01', self.other_college, self.bca, '+919999999999')

        now = timezone.now()
        self.exam1 = Exam.objects.create(
            title='Aptitude Test', passing_marks=40, max_marks=100,
            domain=self.domain, duration_minutes=45, created_by=self.tpo_user,
        )
        q1 = ExamQuestion.objects.create(
            exam=self.exam1, question_text='1+1?', type='MCQ', section_tag='Quant', marks=100
        )
        self.sched1 = ScheduledExam.objects.create(
            exam=self.exam1, college=self.college, course=self.bca,
            semester=1, year=1, section='A',
            start_datetime=now - datetime.timedelta(days=2),
            end_datetime=now + datetime.timedelta(days=1), status='completed',
        )

        self.exam2 = Exam.objects.create(
            title='Coding Test', passing_marks=40, max_marks=100,
            domain=self.domain, duration_minutes=60, created_by=self.tpo_user,
        )
        q2 = ExamQuestion.objects.create(
            exam=self.exam2, question_text='Code', type='CODING', section_tag='DSA', marks=100
        )
        self.sched2 = ScheduledExam.objects.create(
            exam=self.exam2, college=self.college, course=self.mca,
            semester=1, year=1, section='A',
            start_datetime=now - datetime.timedelta(days=1),
            end_datetime=now + datetime.timedelta(days=2), status='started',
        )

        self.prac = PracticeTest.objects.create(
            title='SQL Drill', passing_marks=40, max_marks=100,
            domain=self.domain, duration_minutes=30,
        )
        ScheduledPracticeTest.objects.create(
            practice_test=self.prac, college=self.college, course=self.bca,
            semester=1, year=1,
            start_datetime=now - datetime.timedelta(days=1),
            end_datetime=now + datetime.timedelta(days=2),
        )

        ExamResult.objects.create(
            student=self.stu_bca, exam=self.exam1, scheduled_exam=self.sched1,
            exam_title=self.exam1.title, total_marks=100, marks_obtained=80,
            question_wise_breakdown=[{'question_id': str(q1.id), 'marks_awarded': 80}],
            submission_status='submitted',
        )
        ExamResult.objects.create(
            student=self.stu_mca, exam=self.exam2, scheduled_exam=self.sched2,
            exam_title=self.exam2.title, total_marks=100, marks_obtained=65,
            question_wise_breakdown=[{'question_id': str(q2.id), 'marks_awarded': 65}],
            submission_status='submitted',
        )
        ExamResult.objects.create(
            student=self.stu_other, exam=self.exam1, scheduled_exam=self.sched1,
            exam_title=self.exam1.title, total_marks=100, marks_obtained=95,
            question_wise_breakdown=[],
            submission_status='submitted',
        )
        PracticeResult.objects.create(
            student=self.stu_bca, practice_test=self.prac, practice_title=self.prac.title,
            total_marks=100, marks_obtained=90, question_wise_breakdown=[],
        )

    def _make_student(self, email, usn, college, course, phone):
        user = get_user_model().objects.create_user(
            email=email,
            password='Test-password-123!',
            first_name=usn,
            role='student',
            mobile_number=phone,
            is_active=True,
            is_verified=True,
        )
        return StudentProfile.objects.create(
            user=user, usn=usn, college=college, course=course,
            section=self.sec, semester=1, year=1,
        )

    def test_tpo_export_all_courses_has_per_course_and_detailed_exam_sheets(self):
        self.client.force_login(self.tpo_user)

        # Performance page includes synced export link ID
        page = self.client.get(reverse('tpo_student_performance'))
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, 'tpoExportExcelLink')

        # 1. All Courses -> per-course comparison + per-(course, exam) detailed sheets, strictly college-scoped
        resp = self.client.get(reverse('download_performance_excel'))
        self.assertEqual(resp.status_code, 200)
        wb = openpyxl.load_workbook(io.BytesIO(resp.content))

        self.assertEqual(
            wb.sheetnames,
            [
                'Exam Summary Comparison',
                'Student Comparison Matrix',
                'BCA',
                'BCA - Aptitude Test',
                'BCA - Coding Test',
                'BCA - SQL Drill',
                'MCA',
                'MCA - Aptitude Test',
                'MCA - Coding Test',
                'MCA - SQL Drill',
            ],
        )
        # Other college student must never leak into TPO workbook
        matrix_usns = [
            wb['Student Comparison Matrix'].cell(row=r, column=1).value
            for r in range(5, 8)
            if wb['Student Comparison Matrix'].cell(row=r, column=1).value
        ]
        self.assertEqual(set(matrix_usns), {'BCA01', 'MCA01'})

        # Detailed exam sheet contains Phone, Marks, Status, Section/Topic Analysis
        det_bca = wb['BCA - Aptitude Test']
        self.assertEqual(det_bca.cell(row=4, column=2).value, 'USN')
        self.assertEqual(det_bca.cell(row=4, column=5).value, 'Phone')
        self.assertEqual(det_bca.cell(row=4, column=13).value, 'Status')
        self.assertEqual(det_bca.cell(row=4, column=21).value, 'Section/Topic Analysis')
        self.assertEqual(det_bca.cell(row=5, column=2).value, 'BCA01')
        self.assertEqual(det_bca.cell(row=5, column=5).value, '+919876543210')
        self.assertEqual(det_bca.cell(row=5, column=10).value, 80.0)
        self.assertEqual(det_bca.cell(row=5, column=13).value, 'Pass')

        # 2. Single Course + Single Exam filter scopes neatly
        resp_single = self.client.get(
            reverse('download_performance_excel'),
            {'course': str(self.bca.id), 'exam': 'Aptitude Test', 'date_filter': 'today'},
        )
        self.assertEqual(resp_single.status_code, 200)
        wb_single = openpyxl.load_workbook(io.BytesIO(resp_single.content))
        self.assertEqual(
            wb_single.sheetnames,
            ['Exam Summary Comparison', 'Student Comparison Matrix', 'BCA - Aptitude Test'],
        )

    def test_scheduled_unattempted_exam_shows_not_taken_in_tpo_and_admin(self):
        # Create an enrolled BCA student who did NOT take scheduled exam1 or prac
        absent_bca = self._make_student('absentbca@example.com', 'BCA99', self.college, self.bca, '+919876500000')
        self.client.force_login(self.tpo_user)

        # 1. TPO Student Detail modal API shows Not Taken for scheduled unattempted exams & practice tests
        det_resp = self.client.get(reverse('tpo_student_performance_detail', kwargs={'student_id': absent_bca.id}))
        self.assertEqual(det_resp.status_code, 200)
        det_json = det_resp.json()
        self.assertEqual(len(det_json['exam_logs']), 1)
        self.assertEqual(det_json['exam_logs'][0]['title'], 'Aptitude Test')
        self.assertEqual(det_json['exam_logs'][0]['status'], 'Not Taken')
        self.assertFalse(det_json['exam_logs'][0]['taken'])
        self.assertEqual(len(det_json['practice_logs']), 1)
        self.assertEqual(det_json['practice_logs'][0]['title'], 'SQL Drill')
        self.assertEqual(det_json['practice_logs'][0]['status'], 'Not Taken')

        # 2. TPO main performance page shows Not Taken for absent_bca
        tpo_page = self.client.get(reverse('tpo_student_performance'), {'course': str(self.bca.id)})
        self.assertEqual(tpo_page.status_code, 200)
        self.assertContains(tpo_page, 'Not Taken')

        # 3. TPO detailed Excel report includes BCA99 as Not Taken in BCA - Aptitude Test & Matrix
        tpo_xl = self.client.get(reverse('download_performance_excel'), {'course': str(self.bca.id)})
        self.assertEqual(tpo_xl.status_code, 200)
        wb_tpo = openpyxl.load_workbook(io.BytesIO(tpo_xl.content))
        det_rows = {
            wb_tpo['BCA - Aptitude Test'].cell(row=r, column=2).value: wb_tpo['BCA - Aptitude Test'].cell(row=r, column=13).value
            for r in range(5, 8)
            if wb_tpo['BCA - Aptitude Test'].cell(row=r, column=2).value
        }
        self.assertEqual(det_rows.get('BCA01'), 'Pass')
        self.assertEqual(det_rows.get('BCA99'), 'Not Taken')

        # 4. Admin performance results & Admin Excel export show BCA99 as Not Taken
        admin_user = get_user_model().objects.create_user(
            email='perf_super@example.com',
            password='Test-password-123!',
            first_name='Perf',
            role='admin',
            is_active=True,
            is_verified=True,
        )
        self.client.force_login(admin_user)
        admin_res = self.client.get(
            reverse('admin_perf_results'),
            {
                'type': 'exam',
                'college': str(self.college.id),
                'course': str(self.bca.id),
                'year': '1',
                'semester': '1',
                'test': str(self.exam1.id),
            },
        )
        self.assertEqual(admin_res.status_code, 200)
        payload = admin_res.json()
        by_usn = {r['usn']: r for r in payload['results']}
        self.assertEqual(by_usn['BCA01']['status'], 'Pass')
        self.assertEqual(by_usn['BCA99']['status'], 'Not Taken')
        self.assertFalse(by_usn['BCA99']['taken'])
        self.assertEqual(payload['summary']['not_taken'], 1)

        admin_xl = self.client.get(
            reverse('admin_perf_download'),
            {
                'type': 'exam',
                'college': str(self.college.id),
                'course': str(self.bca.id),
                'year': '1',
                'semester': '1',
                'test': str(self.exam1.id),
            },
        )
        self.assertEqual(admin_xl.status_code, 200)

    def test_tpo_selected_students_report_download_and_ui_controls(self):
        absent_bca = self._make_student('sel_absent@example.com', 'BCA88', self.college, self.bca, '+919876500088')
        self.client.force_login(self.tpo_user)

        # 1. Directory page includes row checkboxes, select-all, and download button
        page_resp = self.client.get(reverse('tpo_student_performance'))
        self.assertEqual(page_resp.status_code, 200)
        self.assertContains(page_resp, 'id="selectAllStudentsCb"')
        self.assertContains(page_resp, 'id="tpoDownloadSelectedBtn"')
        self.assertContains(page_resp, f'value="{self.stu_bca.id}"')
        self.assertContains(page_resp, f'value="{absent_bca.id}"')

        # 2. Empty selection returns 400
        empty_resp = self.client.post(reverse('download_selected_students_report_excel'), {'students': ''})
        self.assertEqual(empty_resp.status_code, 400)

        # 3. Attempting to export a student from another college only yields 404
        other_resp = self.client.post(
            reverse('download_selected_students_report_excel'),
            {'students': str(self.stu_other.id)},
        )
        self.assertEqual(other_resp.status_code, 404)

        # 4. Multi-student POST export ignores other college student, includes Selected Summary,
        # Detailed Attempts, individual sheets, and Not Taken scheduled exam rows
        multi_resp = self.client.post(
            reverse('download_selected_students_report_excel'),
            {'students': f"{self.stu_bca.id},{absent_bca.id},{self.stu_other.id}"},
        )
        self.assertEqual(multi_resp.status_code, 200)
        self.assertIn('Selected_Students_Report_', multi_resp['Content-Disposition'])

        wb = openpyxl.load_workbook(io.BytesIO(multi_resp.content))
        self.assertIn('Selected Summary', wb.sheetnames)
        self.assertIn('Detailed Attempts', wb.sheetnames)
        # Per-student sheets exist and Other college USN is NOT present anywhere
        self.assertGreaterEqual(len(wb.sheetnames), 4)

        summary_ws = wb['Selected Summary']
        summary_usns = [
            summary_ws.cell(row=r, column=2).value
            for r in range(5, summary_ws.max_row + 1)
            if summary_ws.cell(row=r, column=2).value
        ]
        self.assertEqual(set(summary_usns), {'BCA01', 'BCA88'})
        self.assertNotIn('OTH01', summary_usns)

        detail_ws = wb['Detailed Attempts']
        statuses_by_pair = {
            (detail_ws.cell(row=r, column=2).value, detail_ws.cell(row=r, column=7).value): detail_ws.cell(row=r, column=11).value
            for r in range(5, detail_ws.max_row + 1)
            if detail_ws.cell(row=r, column=2).value
        }
        self.assertEqual(statuses_by_pair.get(('BCA01', 'Aptitude Test')), 'Passed')
        self.assertEqual(statuses_by_pair.get(('BCA88', 'Aptitude Test')), 'Not Taken')
        self.assertEqual(statuses_by_pair.get(('BCA88', 'SQL Drill')), 'Not Taken')

        # 5. Single-student GET export also works and includes student-specific filename
        single_resp = self.client.get(
            reverse('download_selected_students_report_excel'),
            {'students': str(self.stu_mca.id)},
        )
        self.assertEqual(single_resp.status_code, 200)
        self.assertIn('Student_Report_MCA01', single_resp['Content-Disposition'])
        wb_single = openpyxl.load_workbook(io.BytesIO(single_resp.content))
        self.assertEqual(wb_single['Selected Summary'].cell(row=5, column=2).value, 'MCA01')

    def test_tpo_performance_multiselect_filters_ui_and_excel(self):
        # Add a third course student (BBA) and an extra exam result for multi-select testing
        bba = Course.objects.create(name='BBA')
        stu_bba = self._make_student('tpobba@example.com', 'BBA01', self.college, bba, '+919876543299')
        stu_bca_y2 = StudentProfile.objects.create(
            user=get_user_model().objects.create_user(
                email='tpobcay2@example.com', password='pw', first_name='Y2',
                role='student', is_active=True, is_verified=True,
            ),
            usn='BCA20', college=self.college, course=self.bca, section=self.sec,
            year=2, semester=3, is_current=True,
        )
        ExamResult.objects.create(
            student=stu_bba, exam=self.exam1, scheduled_exam=self.sched1,
            exam_title=self.exam1.title, total_marks=100, marks_obtained=55,
            question_wise_breakdown=[], submission_status='submitted',
        )

        self.client.force_login(self.tpo_user)

        # 1. Multi-select dropdown checkboxes rendered for all 6 filters
        base_resp = self.client.get(reverse('tpo_student_performance'))
        self.assertEqual(base_resp.status_code, 200)
        for field_name in ('course', 'year', 'semester', 'exam', 'practice', 'date_filter'):
            self.assertContains(base_resp, f'type="checkbox" name="{field_name}"')

        # 2. Multi-course & multi-year filtering includes BCA+MCA (Y1) and excludes BBA & Y2
        filtered_resp = self.client.get(
            reverse('tpo_student_performance'),
            {
                'course': [str(self.bca.id), str(self.mca.id)],
                'year': ['1'],
                'semester': ['1'],
                'exam': ['Aptitude Test', 'Coding Test'],
                'date_filter': ['today', 'yesterday'],
            },
        )
        self.assertEqual(filtered_resp.status_code, 200)
        self.assertContains(filtered_resp, 'BCA01')
        self.assertContains(filtered_resp, 'MCA01')
        self.assertNotContains(filtered_resp, 'BBA01')
        self.assertNotContains(filtered_resp, 'BCA20')

        # 3. Multi-course Excel export returns a ZIP with one separate Excel file per selected course
        xl_resp = self.client.get(
            reverse('download_performance_excel'),
            {
                'course': [str(self.bca.id), str(self.mca.id)],
                'year': ['1'],
                'semester': ['1'],
                'exam': ['Aptitude Test', 'Coding Test'],
            },
        )
        self.assertEqual(xl_resp.status_code, 200)
        self.assertEqual(xl_resp['Content-Type'], 'application/zip')
        self.assertIn('.zip', xl_resp['Content-Disposition'])

        import zipfile
        with zipfile.ZipFile(io.BytesIO(xl_resp.content)) as zf:
            names = sorted(zf.namelist())
            self.assertEqual(len(names), 2)
            self.assertTrue(any('BCA.xlsx' in n for n in names))
            self.assertTrue(any('MCA.xlsx' in n for n in names))
            self.assertFalse(any('BBA' in n for n in names))

            bca_name = next(n for n in names if 'BCA.xlsx' in n)
            wb_bca = openpyxl.load_workbook(io.BytesIO(zf.read(bca_name)))
            self.assertIn('BCA - Aptitude Test', wb_bca.sheetnames)
            bca_matrix = wb_bca['Student Comparison Matrix']
            bca_usns = [
                bca_matrix.cell(row=r, column=2).value
                for r in range(5, bca_matrix.max_row + 1)
                if bca_matrix.cell(row=r, column=2).value
            ]
            self.assertIn('BCA01', bca_usns)
            self.assertNotIn('MCA01', bca_usns)

            mca_name = next(n for n in names if 'MCA.xlsx' in n)
            wb_mca = openpyxl.load_workbook(io.BytesIO(zf.read(mca_name)))
            self.assertIn('MCA - Coding Test', wb_mca.sheetnames)
            mca_matrix = wb_mca['Student Comparison Matrix']
            mca_usns = [
                mca_matrix.cell(row=r, column=2).value
                for r in range(5, mca_matrix.max_row + 1)
                if mca_matrix.cell(row=r, column=2).value
            ]
            self.assertIn('MCA01', mca_usns)
            self.assertNotIn('BCA01', mca_usns)

        # 4. Single course selection still returns a direct .xlsx file
        single_course_resp = self.client.get(
            reverse('download_performance_excel'),
            {'course': [str(self.bca.id)]},
        )
        self.assertEqual(single_course_resp.status_code, 200)
        self.assertTrue(single_course_resp['Content-Disposition'].endswith('.xlsx"'))

    def test_unactivated_student_without_password_shows_not_registered(self):
        User = get_user_model()
        unreg_user = User.objects.create_user(
            email='unreg_bca@example.com',
            password=None,
            first_name='Unregistered',
            last_name='Learner',
            role='student',
            is_active=False,
            is_verified=False,
        )
        unreg_stu = StudentProfile.objects.create(
            user=unreg_user,
            usn='BCA_UNREG',
            college=self.college,
            course=self.bca,
            section=self.sec,
            semester=1,
            year=1,
            is_current=True,
        )

        # Admin performance results & compare & Excel classify unactivated user as Not Registered
        admin_user = User.objects.create_user(
            email='perf_unreg_admin@example.com',
            password='pw',
            first_name='Admin',
            role='admin',
            is_active=True,
            is_verified=True,
        )
        self.client.force_login(admin_user)

        page_resp = self.client.get(reverse('admin_student_performance_page'))
        self.assertEqual(page_resp.status_code, 200)
        self.assertContains(page_resp, '<option value="not-registered">Not Registered</option>')

        res_resp = self.client.get(
            reverse('admin_perf_results'),
            {
                'type': 'exam',
                'college': str(self.college.id),
                'course': str(self.bca.id),
                'year': '1',
                'semester': '1',
                'test': str(self.exam1.id),
            },
        )
        self.assertEqual(res_resp.status_code, 200)
        payload = res_resp.json()
        by_usn = {r['usn']: r for r in payload['results']}
        self.assertEqual(by_usn['BCA_UNREG']['status'], 'Not Registered')
        self.assertEqual(by_usn['BCA_UNREG']['submission_mode'], 'Not Registered')
        self.assertFalse(by_usn['BCA_UNREG']['registered'])
        self.assertEqual(payload['summary']['not_registered'], 1)
        self.assertEqual(payload['summary']['not_taken'], 0)

        xl_resp = self.client.get(
            reverse('admin_perf_download'),
            {
                'type': 'exam',
                'college': str(self.college.id),
                'course': str(self.bca.id),
                'year': '1',
                'semester': '1',
                'test': str(self.exam1.id),
            },
        )
        self.assertEqual(xl_resp.status_code, 200)
        wb_xl = openpyxl.load_workbook(io.BytesIO(xl_resp.content))
        ws_xl = wb_xl.active
        statuses = {
            ws_xl.cell(row=r, column=1).value: ws_xl.cell(row=r, column=9).value
            for r in range(15, ws_xl.max_row + 1)
            if ws_xl.cell(row=r, column=1).value
        }
        self.assertEqual(statuses.get('BCA_UNREG'), 'Not Registered')

        # Admin compare API & TPO endpoints also classify as Not Registered
        cmp_resp = self.client.get(
            reverse('admin_perf_compare'),
            {
                'items': f'exam:{self.exam1.id}',
                'college': str(self.college.id),
                'course': str(self.bca.id),
                'year': '1',
                'semester': '1',
            },
        )
        self.assertEqual(cmp_resp.status_code, 200)
        cmp_students = {s['usn']: s for s in cmp_resp.json()['students']}
        self.assertEqual(cmp_students['BCA_UNREG']['unatt_status'], 'Not Registered')

        self.client.force_login(self.tpo_user)
        tpo_det = self.client.get(reverse('tpo_student_performance_detail', kwargs={'student_id': unreg_stu.id}))
        self.assertEqual(tpo_det.status_code, 200)
        self.assertEqual(tpo_det.json()['exam_logs'][0]['status'], 'Not Registered')

        tpo_page = self.client.get(reverse('tpo_student_performance'), {'course': str(self.bca.id)})
        self.assertEqual(tpo_page.status_code, 200)
        self.assertContains(tpo_page, 'Not Registered')
