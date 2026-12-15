<<<<<<< HEAD
import datetime
=======
>>>>>>> origin/my-lms-contribution
import pandas as pd
from django import forms
from django.db import transaction
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.contrib.auth import get_user_model

<<<<<<< HEAD
from admin_panel.forms import parse_year_of_passing, year_of_passing_choices
from users.utils import send_verification_email_on_commit
from student.models import StudentProfile
from college.models import College, CollegeFeatureAccess, Course, Section, FacultyProfile
=======
from users.utils import send_verification_email_on_commit
from student.models import StudentProfile
from college.models import College, Course, Section, FacultyProfile
>>>>>>> origin/my-lms-contribution
from trainer.models import TrainerProfile
from tpo.models import TpoProfile

User = get_user_model()


class CollegeScopedStudentForm(forms.ModelForm):
    usn = forms.CharField(max_length=20, widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. 1RV21CS001'}))
    course = forms.ModelChoiceField(queryset=Course.objects.none(), widget=forms.Select(attrs={'class': 'form-select'}))
    section = forms.ModelChoiceField(queryset=Section.objects.all(), widget=forms.Select(attrs={'class': 'form-select'}))
    semester = forms.ChoiceField(choices=[(i, str(i)) for i in range(1, 13)], widget=forms.Select(attrs={'class': 'form-select'}))
    year = forms.ChoiceField(choices=[(i, str(i)) for i in range(1, 6)], widget=forms.Select(attrs={'class': 'form-select'}))
<<<<<<< HEAD
    batch_year = forms.TypedChoiceField(
        label="Year of Passing",
        required=False,
        coerce=int,
        empty_value=datetime.date.today().year,
        choices=year_of_passing_choices,
        initial=datetime.date.today().year,
        widget=forms.Select(attrs={'class': 'form-select'}),
    )
=======
>>>>>>> origin/my-lms-contribution
    password = forms.CharField(required=False, widget=forms.PasswordInput(attrs={'class': 'form-control', 'placeholder': 'Optional: leave blank for email activation'}))

    class Meta:
        model = User
        fields = ['first_name', 'email', 'mobile_number', 'gender']
        widgets = {
            'first_name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Student Full Name'}),
            'email': forms.EmailInput(attrs={'class': 'form-control', 'placeholder': 'student@college.edu'}),
            'mobile_number': forms.TextInput(attrs={'class': 'form-control', 'placeholder': '+91 9876543210'}),
            'gender': forms.Select(attrs={'class': 'form-select'}),
        }

    def __init__(self, *args, college=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.college = college
        if college:
            # Filter courses mapped to this college if mapped, otherwise all courses
            mapped = Course.objects.filter(college_courses__college=college)
            if mapped.exists():
                self.fields['course'].queryset = mapped
            else:
                self.fields['course'].queryset = Course.objects.all()
        else:
            self.fields['course'].queryset = Course.objects.all()

    def clean_usn(self):
        return self.cleaned_data.get('usn', '').strip().upper()

    def clean(self):
        cleaned_data = super().clean()
        email = cleaned_data.get('email')
        usn = cleaned_data.get('usn')
        course = cleaned_data.get('course')
        year = cleaned_data.get('year')
        semester = cleaned_data.get('semester')

        if self.college and usn and course and year and semester:
            if StudentProfile.objects.filter(
                college=self.college,
                usn=usn,
                course=course,
                year=year,
                semester=semester
            ).exists():
                raise ValidationError(f"A student with USN {usn} is already registered in this batch.")

<<<<<<< HEAD
        if self.college:
            existing_user = User.objects.filter(email__iexact=email).first() if email else None
            CollegeFeatureAccess.ensure_student_capacity(
                self.college,
                existing_user=existing_user,
            )

=======
>>>>>>> origin/my-lms-contribution
        return cleaned_data

    def save(self, request, commit=True):
        raw_password = self.cleaned_data.get('password')
        with transaction.atomic():
            email = self.cleaned_data['email']
            first_name = self.cleaned_data['first_name']
            mobile = self.cleaned_data['mobile_number']
            gender = self.cleaned_data['gender']

            user = User.objects.filter(email__iexact=email).first()
<<<<<<< HEAD
            CollegeFeatureAccess.ensure_student_capacity(
                self.college,
                existing_user=user,
                lock=True,
            )
=======
>>>>>>> origin/my-lms-contribution
            created_new = False
            if not user:
                user = User.objects.create_user(
                    email=email,
                    password=raw_password if raw_password else None,
                    first_name=first_name,
                    mobile_number=mobile,
                    gender=gender,
                    role='student',
                    is_active=True if raw_password else False,
                    is_verified=True if raw_password else False,
                )
                created_new = True

            # Demote older current profile if any
            StudentProfile.objects.filter(user=user, is_current=True).update(is_current=False)

            profile = StudentProfile.objects.create(
                user=user,
                usn=self.cleaned_data['usn'],
                college=self.college,
                course=self.cleaned_data['course'],
                section=self.cleaned_data['section'],
                semester=self.cleaned_data['semester'],
                year=self.cleaned_data['year'],
<<<<<<< HEAD
                batch_year=self.cleaned_data.get('batch_year') or datetime.date.today().year,
=======
>>>>>>> origin/my-lms-contribution
                is_current=True
            )

        email_sent = None
        if created_new and not raw_password:
            email_sent = send_verification_email_on_commit(request, user)

        return profile, email_sent


class CollegeScopedBulkUploadForm(forms.Form):
    excel_file = forms.FileField(
        label="Select Excel Spreadsheet (.xlsx or .xls)",
        widget=forms.FileInput(attrs={'class': 'form-control', 'accept': '.xlsx,.xls'})
    )

    def clean_excel_file(self):
        f = self.cleaned_data['excel_file']
        if not f.name.lower().endswith(('.xlsx', '.xls')):
            raise ValidationError("Please upload a valid Excel spreadsheet (.xlsx or .xls).")
        return f

    def process(self, request, college):
        df = pd.read_excel(self.cleaned_data['excel_file'])
        df.columns = [c.strip().lower().replace(' ', '_') for c in df.columns]

        df['mobile_number'] = df.get('mobile_number', '').fillna('').apply(lambda x: str(x).strip().rstrip('.0'))
        df['gender'] = df.get('gender', 'NA').fillna('NA').apply(lambda x: str(x).strip())

        created, failed = [], []

        for idx, row in enumerate(df.to_dict(orient='records'), start=2):
            first_name = row.get('first_name', '').strip()
            email = row.get('email', '').strip().lower()
            mobile_number = row.get('mobile_number', '').strip() or '+910000000000'
            gender = row.get('gender', 'NA').strip()
            usn = row.get('usn', '').strip().upper()
            course_name = row.get('course', '').strip()
            section_name = row.get('section', '').strip()
            semester = row.get('semester')
            year = row.get('year')

            if not (first_name and email and usn):
                failed.append({'row': idx, 'email': email, 'error': 'Missing first_name, email, or USN.'})
                continue

            try:
                validate_email(email)
            except ValidationError:
                failed.append({'row': idx, 'email': email, 'error': 'Invalid email format.'})
                continue

            course = Course.objects.filter(name__iexact=course_name).first()
            if not course:
                failed.append({'row': idx, 'email': email, 'error': f'Course "{course_name}" not found.'})
                continue

            section = Section.objects.filter(name__iexact=section_name).first()
            if not section:
                failed.append({'row': idx, 'email': email, 'error': f'Section "{section_name}" not found.'})
                continue

            try:
<<<<<<< HEAD
                year_of_passing = parse_year_of_passing(row)
                with transaction.atomic():
                    user = User.objects.filter(email__iexact=email).first()
                    CollegeFeatureAccess.ensure_student_capacity(
                        college,
                        existing_user=user,
                        lock=True,
                    )
=======
                with transaction.atomic():
                    user = User.objects.filter(email__iexact=email).first()
>>>>>>> origin/my-lms-contribution
                    if not user:
                        user = User.objects.create_user(
                            email=email,
                            password=None,
                            first_name=first_name,
                            mobile_number=mobile_number,
                            gender=gender if gender in ['Male', 'Female', 'NA'] else 'NA',
                            role='student',
                            is_active=False
                        )
                        send_verification_email_on_commit(request, user)

                    StudentProfile.objects.filter(user=user, is_current=True).update(is_current=False)

                    StudentProfile.objects.create(
                        user=user,
                        usn=usn,
                        college=college,
                        course=course,
                        section=section,
                        semester=int(semester),
                        year=int(year),
<<<<<<< HEAD
                        batch_year=year_of_passing,
                        is_current=True
                    )
                created.append(email)
            except ValidationError as ve:
                err_msg = ve.message if hasattr(ve, 'message') else '; '.join(ve.messages)
                failed.append({'row': idx, 'email': email, 'error': err_msg})
=======
                        is_current=True
                    )
                created.append(email)
>>>>>>> origin/my-lms-contribution
            except Exception as e:
                failed.append({'row': idx, 'email': email, 'error': str(e)})

        return created, failed


class CollegeScopedTrainerForm(forms.Form):
    first_name = forms.CharField(max_length=100, widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Teacher Full Name'}))
    email = forms.EmailField(widget=forms.EmailInput(attrs={'class': 'form-control', 'placeholder': 'teacher@college.edu'}))
    mobile_number = forms.CharField(max_length=20, widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': '+91 9876543210'}))
    gender = forms.ChoiceField(choices=[('Male', 'Male'), ('Female', 'Female'), ('NA', 'Prefer Not to Say')], widget=forms.Select(attrs={'class': 'form-select'}))
    skill_summary = forms.CharField(max_length=200, widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. Computer Science & Data Structures'}))
    password = forms.CharField(widget=forms.PasswordInput(attrs={'class': 'form-control', 'placeholder': 'Initial Login Password'}))

    def clean_email(self):
        email = self.cleaned_data.get('email', '').strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise ValidationError("An account with this email already exists.")
        return email

    def save(self, college):
        with transaction.atomic():
            user = User.objects.create_user(
                email=self.cleaned_data['email'],
                password=self.cleaned_data['password'],
                first_name=self.cleaned_data['first_name'],
                mobile_number=self.cleaned_data['mobile_number'],
                gender=self.cleaned_data['gender'],
                role='trainer',
                is_active=True,
                is_verified=True,
            )
            profile = TrainerProfile.objects.create(
                user=user,
                college=college,
                skill_summary=self.cleaned_data['skill_summary']
            )
        return user, profile


class CollegeScopedFacultyForm(forms.Form):
    first_name = forms.CharField(max_length=100, widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Teacher / Faculty Full Name'}))
    email = forms.EmailField(widget=forms.EmailInput(attrs={'class': 'form-control', 'placeholder': 'teacher@college.edu'}))
    mobile_number = forms.CharField(max_length=20, widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': '+91 9876543210'}))
    gender = forms.ChoiceField(choices=[('Male', 'Male'), ('Female', 'Female'), ('NA', 'Prefer Not to Say')], widget=forms.Select(attrs={'class': 'form-select'}))
    department = forms.CharField(max_length=150, required=False, widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. Computer Science & Engineering'}))
    designation = forms.CharField(max_length=100, required=False, widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. Assistant Professor'}))
    skill_summary = forms.CharField(max_length=200, required=False, widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. Python, Operating Systems, DBMS'}))
    password = forms.CharField(widget=forms.PasswordInput(attrs={'class': 'form-control', 'placeholder': 'Initial Login Password'}))

    # Feature Permissions
    can_take_attendance = forms.BooleanField(required=False, initial=True)
    can_monitor_exams = forms.BooleanField(required=False, initial=True)
    can_view_performance = forms.BooleanField(required=False, initial=True)
    can_manage_practice_tests = forms.BooleanField(required=False, initial=True)
    can_access_materials = forms.BooleanField(required=False, initial=True)

    def clean_email(self):
        email = self.cleaned_data.get('email', '').strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise ValidationError("An account with this email already exists.")
        return email

    def save(self, college):
        with transaction.atomic():
            user = User.objects.create_user(
                email=self.cleaned_data['email'],
                password=self.cleaned_data['password'],
                first_name=self.cleaned_data['first_name'],
                mobile_number=self.cleaned_data['mobile_number'],
                gender=self.cleaned_data['gender'],
                role='faculty',
                is_active=True,
                is_verified=True,
            )
            profile = FacultyProfile.objects.create(
                user=user,
                college=college,
                department=self.cleaned_data.get('department') or '',
                designation=self.cleaned_data.get('designation') or 'Teacher / Faculty',
                skill_summary=self.cleaned_data.get('skill_summary') or '',
                can_take_attendance=self.cleaned_data.get('can_take_attendance', False),
                can_monitor_exams=self.cleaned_data.get('can_monitor_exams', False),
                can_view_performance=self.cleaned_data.get('can_view_performance', False),
                can_manage_practice_tests=self.cleaned_data.get('can_manage_practice_tests', True),
                can_access_materials=self.cleaned_data.get('can_access_materials', False),
            )
        return user, profile


class CollegeScopedTpoForm(forms.Form):
    first_name = forms.CharField(max_length=100, widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'TPO Officer Full Name'}))
    email = forms.EmailField(widget=forms.EmailInput(attrs={'class': 'form-control', 'placeholder': 'tpo@college.edu'}))
    mobile_number = forms.CharField(max_length=20, widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': '+91 9876543210'}))
    gender = forms.ChoiceField(choices=[('Male', 'Male'), ('Female', 'Female'), ('NA', 'Prefer Not to Say')], widget=forms.Select(attrs={'class': 'form-select'}))
    password = forms.CharField(widget=forms.PasswordInput(attrs={'class': 'form-control', 'placeholder': 'Initial Login Password'}))

    def clean_email(self):
        email = self.cleaned_data.get('email', '').strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise ValidationError("An account with this email already exists.")
        return email

    def save(self, college):
        with transaction.atomic():
            user = User.objects.create_user(
                email=self.cleaned_data['email'],
                password=self.cleaned_data['password'],
                first_name=self.cleaned_data['first_name'],
                mobile_number=self.cleaned_data['mobile_number'],
                gender=self.cleaned_data['gender'],
                role='tpo',
                is_active=True,
                is_verified=True,
            )
            profile = TpoProfile.objects.create(
                user=user,
                college=college
            )
        return user, profile

