from django.db import models
import uuid
from phonenumber_field.modelfields import PhoneNumberField
from django.utils import timezone
from django.conf import settings
<<<<<<< HEAD
from django.core.exceptions import ValidationError
=======
>>>>>>> origin/my-lms-contribution
from django.db.models.signals import post_save
from django.dispatch import receiver


# Course Model
class Course(models.Model):
    name = models.CharField(max_length=50, unique=True)

    def save(self, *args, **kwargs):
        # Clean and standardize the course name
        self.name = self.name.strip().upper()
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name

# Section Model
class Section(models.Model):    
    name = models.CharField(primary_key=True, max_length=10, unique=True)   
    
    def save(self, *args, **kwargs):
        # Clean and standardize the section name
        self.name = self.name.strip().upper()
        super().save(*args, **kwargs)
        
    def __str__(self):
        return self.name

# College Model
class College(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=100, unique=True)
    address = models.TextField(null=True, blank=True)
    contact_email = models.EmailField(null=True, blank=True)
    contact_number = PhoneNumberField(region='IN', blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    is_active = models.BooleanField(default=True)

    def save(self, *args, **kwargs):
        if self.name:
            self.name = self.name.strip().title()  
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name

    @property
    def features(self):
        obj, _ = CollegeFeatureAccess.objects.get_or_create(college=self)
        return obj


# Student Group Access (Pause/Resume) Model
class StudentGroupAccess(models.Model):
    """
    Tracks whether a specific student batch
    (College + Year + Semester + Section + Course + BatchYear)
    is paused or active. When paused, students in that batch cannot log in.

    batch_year: the passed out / graduation year (e.g. 2025, 2026).
    Each passout year is an independent batch, so pausing Batch 2025
    never affects Batch 2026 students in the same slot.
    """
    college    = models.ForeignKey(College, on_delete=models.CASCADE, related_name='group_access')
    year       = models.IntegerField()
    semester   = models.IntegerField()
    section    = models.ForeignKey(Section, on_delete=models.CASCADE)
    course     = models.ForeignKey(Course, on_delete=models.CASCADE)
    batch_year = models.IntegerField(default=2024)  # passed out year
    is_paused  = models.BooleanField(default=False)
    paused_at  = models.DateTimeField(null=True, blank=True)
    paused_by  = models.CharField(max_length=150, null=True, blank=True)

    class Meta:
        unique_together = ('college', 'year', 'semester', 'section', 'course', 'batch_year')

    def __str__(self):
        state = 'PAUSED' if self.is_paused else 'ACTIVE'
        return (
            f"{self.college} Y{self.year}S{self.semester} "
            f"{self.section} {self.course} Batch-{self.batch_year} — {state}"
        )

    @classmethod
    def is_group_paused(cls, college_id, year, semester, section_name, course_name, batch_year):
        """
        Returns True if the specified batch is currently paused.

        batch_year: the student's academic intake year (StudentProfile.batch_year).
        Each batch is a separate record, so pausing one batch never blocks another.
        """
        if not section_name or not course_name:
            return False
        try:
            obj = cls.objects.get(
                college_id=college_id,
                year=year,
                semester=semester,
                section__name=section_name,
                course__name=course_name,
                batch_year=batch_year,
            )
            return obj.is_paused
        except cls.DoesNotExist:
            return False  # No record = active by default


class CollegeCourse(models.Model):
    college = models.ForeignKey(College, on_delete=models.CASCADE, related_name='college_courses')
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name='college_courses')

    class Meta:
        unique_together = ('college', 'course')

    def __str__(self):
        return f"{self.college} - {self.course}"


class CollegeCourseSection(models.Model):
    college_course = models.ForeignKey(CollegeCourse, on_delete=models.CASCADE, related_name='sections')
    section = models.ForeignKey(Section, on_delete=models.CASCADE, related_name='college_course_sections')

    class Meta:
        unique_together = ('college_course', 'section')

    def __str__(self):
        return f"{self.college_course} - Section {self.section}"


# -------------------------------------------------------------
# College Admin Profile (Tenant Admin)
# -------------------------------------------------------------
class CollegeAdminProfile(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='college_admin_profile',
        limit_choices_to={'role': 'college_admin'}
    )
    college = models.ForeignKey(College, on_delete=models.CASCADE, related_name='college_admins')
    designation = models.CharField(max_length=100, blank=True, default='College Administrator')
    department = models.CharField(max_length=100, blank=True, default='')
    can_manage_students = models.BooleanField(default=True)
    can_manage_trainers = models.BooleanField(default=True)
    can_manage_tpo = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        name = self.user.get_full_name() or self.user.first_name or self.user.email
        return f"{name} ({self.college.name} Admin)"


# -------------------------------------------------------------
# College Feature Access / Licensing Matrix
# Controls which modules each college can use
# -------------------------------------------------------------
class CollegeFeatureAccess(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    college = models.OneToOneField(
        College,
        on_delete=models.CASCADE,
        related_name='feature_access'
    )

    # Core Academic & Assessment Modules
    enable_exams = models.BooleanField(default=True, verbose_name="Online Exams & Assessments")
    enable_practice_tests = models.BooleanField(default=True, verbose_name="Practice Tests")
    enable_pre_assessment = models.BooleanField(default=True, verbose_name="Pre-Assessment (Diagnostic)")

    # Learning & Course Content
    enable_materials = models.BooleanField(default=True, verbose_name="Course Materials & Modules")
    enable_compiler = models.BooleanField(default=True, verbose_name="Interactive Code Compiler")

    # Career & Placement Modules
    enable_company_prep = models.BooleanField(default=True, verbose_name="Company Placement Prep")
    enable_resumes = models.BooleanField(default=True, verbose_name="Resume Builder & Analyzer")
    enable_tpo = models.BooleanField(default=True, verbose_name="TPO Placement Portal")

    # Faculty & Operational Modules
    enable_trainer_sessions = models.BooleanField(default=True, verbose_name="Trainer Sessions & Scheduling")
    enable_attendance = models.BooleanField(default=True, verbose_name="Attendance Tracking")

    # Licensing Limits & Dates
    max_students = models.PositiveIntegerField(
<<<<<<< HEAD
        default=10000,
=======
        default=1000,
>>>>>>> origin/my-lms-contribution
        help_text="Maximum allowed student accounts (0 for unlimited)"
    )
    subscription_start = models.DateField(null=True, blank=True)
    subscription_end = models.DateField(null=True, blank=True)
    is_active = models.BooleanField(default=True, verbose_name="Subscription Active")

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "College Feature Access"
        verbose_name_plural = "College Feature Accesses"

    def __str__(self):
        status = "Active" if self.is_active else "Suspended"
        return f"Features for {self.college.name} ({status})"

    @classmethod
    def get_for_college(cls, college):
        if not college:
            return None
        obj, _ = cls.objects.get_or_create(college=college)
        return obj

    def _get_end_date(self):
        if not self.subscription_end:
            return None
        if isinstance(self.subscription_end, str):
            from datetime import datetime
            try:
                return datetime.strptime(self.subscription_end[:10], '%Y-%m-%d').date()
            except Exception:
                return None
        return self.subscription_end

    def _get_start_date(self):
        if not self.subscription_start:
            return None
        if isinstance(self.subscription_start, str):
            from datetime import datetime
            try:
                return datetime.strptime(self.subscription_start[:10], '%Y-%m-%d').date()
            except Exception:
                return None
        return self.subscription_start

    @property
    def is_expired(self):
        end_d = self._get_end_date()
        if end_d:
            from django.utils import timezone
            return timezone.now().date() > end_d
        return False

    @property
    def days_remaining(self):
        end_d = self._get_end_date()
        if end_d:
            from django.utils import timezone
            return (end_d - timezone.now().date()).days
        return None

    @property
    def subscription_status(self):
        if not self.is_active:
            return 'paused'
        if self.is_expired:
            return 'expired'
        return 'active'

    def is_subscription_valid(self):
        if not self.is_active:
            return False
        if self.is_expired:
            return False
        start_d = self._get_start_date()
        if start_d:
            from django.utils import timezone
            if timezone.now().date() < start_d:
                return False
        return True

    def has_feature(self, feature_name):
        if not self.is_subscription_valid():
            return False
        if hasattr(self, feature_name):
            return bool(getattr(self, feature_name))
        return False

<<<<<<< HEAD
    def current_student_count(self):
        from student.models import StudentProfile
        return StudentProfile.objects.filter(college=self.college, is_current=True).count()

    def has_student_capacity(self, existing_user=None):
        """
        Return True if the college can accept another active student profile.
        max_students == 0 means unlimited. Replacing an existing current profile
        for the same user at the same college does not consume a new seat.
        """
        if self.max_students == 0:
            return True
        if existing_user is not None:
            from student.models import StudentProfile
            if StudentProfile.objects.filter(
                user=existing_user,
                college=self.college,
                is_current=True,
            ).exists():
                return True
        return self.current_student_count() < self.max_students

    @classmethod
    def ensure_student_capacity(cls, college, existing_user=None, lock=False):
        """
        Raise ValidationError if `college` has reached its max_students limit.
        Pass lock=True inside transaction.atomic() to prevent concurrent overshoots.
        """
        if not college:
            return
        if lock:
            College.objects.select_for_update().get(pk=college.pk)
        features = cls.get_for_college(college)
        if not features.has_student_capacity(existing_user=existing_user):
            current_count = features.current_student_count()
            raise ValidationError(
                f"Student registration limit reached for {college.name} "
                f"({current_count}/{features.max_students} students). "
                f"Please contact your administrator to increase the student limit."
            )

=======
>>>>>>> origin/my-lms-contribution

# Auto-create feature access record when a College is created
@receiver(post_save, sender=College)
def ensure_college_feature_access(sender, instance, created, **kwargs):
    if created:
        CollegeFeatureAccess.objects.get_or_create(college=instance)


# -------------------------------------------------------------
# Teacher / Faculty Profile
# College-specific faculty with granular permissions set by College Admin
# -------------------------------------------------------------
class FacultyProfile(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='faculty_profile',
        limit_choices_to={'role': 'faculty'}
    )
    college = models.ForeignKey(College, on_delete=models.CASCADE, related_name='faculty_members')
    department = models.CharField(max_length=150, blank=True, default='')
    designation = models.CharField(max_length=100, blank=True, default='Teacher / Faculty')
    skill_summary = models.CharField(max_length=255, blank=True, default='')

    # Granular Feature Permissions granted by College Admin
    can_take_attendance = models.BooleanField(default=True, verbose_name="Student Attendance Tracking")
    can_monitor_exams = models.BooleanField(default=True, verbose_name="Live Exam Monitoring & Submissions")
    can_view_performance = models.BooleanField(default=True, verbose_name="Student Performance & Results Analytics")
    can_manage_practice_tests = models.BooleanField(default=True, verbose_name="Practice Tests & Assessments")
    can_access_materials = models.BooleanField(default=True, verbose_name="Course Materials & Study Modules")

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Teacher / Faculty Profile"
        verbose_name_plural = "Teacher / Faculty Profiles"

    def __str__(self):
        name = self.user.get_full_name() or self.user.first_name or self.user.email
        return f"{name} ({self.college.name} Faculty)"

