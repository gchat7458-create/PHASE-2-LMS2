from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone
from django.core.validators import MaxValueValidator, MinValueValidator


class Exam(models.Model):
    class AccessMode(models.TextChoices):
        ALL_STUDENTS = "all", "All students"
        SELECTED_STUDENTS = "selected", "Selected students only"

    company = models.CharField(max_length=120)
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    college = models.ForeignKey(
        "college.College",
        on_delete=models.SET_NULL,
        related_name="prepwise_exams",
        null=True,
        blank=True,
    )
    duration_minutes = models.PositiveIntegerField(default=30)
    is_active = models.BooleanField(default=True)
    access_mode = models.CharField(
        max_length=10,
        choices=AccessMode.choices,
        default=AccessMode.ALL_STUDENTS,
    )
    assigned_students = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        related_name="assigned_exams",
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["company", "title"]

    def __str__(self):
        return f"{self.company}: {self.title}"


class Question(models.Model):
    class Option(models.TextChoices):
        A = "A", "A"
        B = "B", "B"
        C = "C", "C"
        D = "D", "D"

    exam = models.ForeignKey(Exam, on_delete=models.CASCADE, related_name="questions")
    text = models.TextField()
    option_a = models.CharField(max_length=500)
    option_b = models.CharField(max_length=500)
    option_c = models.CharField(max_length=500)
    option_d = models.CharField(max_length=500)
    correct_option = models.CharField(max_length=1, choices=Option.choices)
    explanation = models.TextField(blank=True)
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["order", "id"]

    def __str__(self):
        return self.text[:80]

    def option_text(self, letter):
        return getattr(self, f"option_{letter.lower()}")


class ExamAttempt(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="exam_attempts"
    )
    exam = models.ForeignKey(Exam, on_delete=models.PROTECT, related_name="attempts")
    started_at = models.DateTimeField(default=timezone.now)
    completed_at = models.DateTimeField(null=True, blank=True)
    score = models.PositiveIntegerField(null=True, blank=True)
    total_questions = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["-started_at"]

    @property
    def is_completed(self):
        return self.completed_at is not None


class ExamAnswer(models.Model):
    attempt = models.ForeignKey(
        ExamAttempt, on_delete=models.CASCADE, related_name="answers"
    )
    question = models.ForeignKey(Question, on_delete=models.PROTECT)
    selected_option = models.CharField(max_length=1, choices=Question.Option.choices)
    is_correct = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["attempt", "question"], name="unique_exam_answer_per_attempt"
            )
        ]


class InterviewAssignment(models.Model):
    title = models.CharField(max_length=180)
    role = models.CharField(max_length=160)
    job_description = models.TextField()
    college = models.ForeignKey(
        "college.College",
        on_delete=models.SET_NULL,
        related_name="prepwise_interview_assignments",
        null=True,
        blank=True,
    )
    students = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        related_name="interview_assignments",
        blank=True,
    )
    question_limit = models.PositiveSmallIntegerField(
        default=5,
        validators=[MinValueValidator(1), MaxValueValidator(20)],
        help_text="Maximum number of interviewer questions, including the opening question.",
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "title"]

    def __str__(self):
        return f"{self.title} ({self.role})"


class InterviewSession(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="interviews",
        null=True,
        blank=True,
    )
    assignment = models.ForeignKey(
        InterviewAssignment,
        on_delete=models.SET_NULL,
        related_name="sessions",
        null=True,
        blank=True,
    )
    college = models.ForeignKey(
        "college.College",
        on_delete=models.SET_NULL,
        related_name="prepwise_interview_sessions",
        null=True,
        blank=True,
    )
    assignment_title_snapshot = models.CharField(max_length=180, blank=True, default="")
    role = models.CharField(max_length=160)
    interview_focus = models.TextField(blank=True, default="")
    experience = models.CharField(max_length=500, blank=True)
    job_description = models.TextField(blank=True)
    resume_text = models.TextField(blank=True)
    question_limit = models.PositiveSmallIntegerField(
        default=5,
        validators=[MinValueValidator(1), MaxValueValidator(20)],
    )
    started_at = models.DateTimeField(auto_now_add=True)
    last_seen_at = models.DateTimeField(default=timezone.now)
    is_tab_hidden = models.BooleanField(default=False)
    is_fullscreen = models.BooleanField(default=False)
    tab_switch_count = models.PositiveIntegerField(default=0)
    fullscreen_exit_count = models.PositiveIntegerField(default=0)
    camera_sharing_consented_at = models.DateTimeField(null=True, blank=True)
    face_violation_count = models.PositiveIntegerField(default=0)
    face_status = models.CharField(max_length=32, blank=True, default="")
    exam_question = models.ForeignKey(
        "exam.ExamQuestion",
        on_delete=models.SET_NULL,
        related_name="ai_interview_sessions",
        null=True,
        blank=True,
    )
    scheduled_exam = models.ForeignKey(
        "exam.ScheduledExam",
        on_delete=models.SET_NULL,
        related_name="ai_interview_sessions",
        null=True,
        blank=True,
    )
    pre_assessment = models.ForeignKey(
        "pre_assessment.PreAssessmentExam",
        on_delete=models.SET_NULL,
        related_name="ai_interview_sessions",
        null=True,
        blank=True,
    )
    pre_assessment_result = models.ForeignKey(
        "exam.ExamResult",
        on_delete=models.SET_NULL,
        related_name="ai_interview_sessions",
        null=True,
        blank=True,
    )
    completed_at = models.DateTimeField(null=True, blank=True)
    feedback = models.TextField(blank=True)
    evaluation = models.JSONField(default=dict, blank=True)
    evaluation_score = models.PositiveSmallIntegerField(
        null=True, blank=True, validators=[MaxValueValidator(100)]
    )

    class Meta:
        ordering = ["-started_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["assignment", "user"],
                condition=Q(assignment__isnull=False),
                name="unique_assigned_interview_per_student",
            )
        ]

    @property
    def is_completed(self):
        return self.completed_at is not None

    @property
    def questions_asked(self):
        return self.messages.filter(speaker=InterviewMessage.Speaker.INTERVIEWER).count()


class InterviewMessage(models.Model):
    class Speaker(models.TextChoices):
        INTERVIEWER = "interviewer", "Interviewer"
        CANDIDATE = "candidate", "Candidate"

    session = models.ForeignKey(
        InterviewSession, on_delete=models.CASCADE, related_name="messages"
    )
    speaker = models.CharField(max_length=12, choices=Speaker.choices)
    content = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]


class InterviewAlert(models.Model):
    class Category(models.TextChoices):
        CLARIFICATION = "clarification", "Clarification suggested"
        FOLLOW_UP = "follow_up", "Follow-up suggested"

    session = models.ForeignKey(
        InterviewSession,
        on_delete=models.CASCADE,
        related_name="monitor_alerts",
    )
    candidate_message = models.OneToOneField(
        InterviewMessage,
        on_delete=models.CASCADE,
        related_name="monitor_alert",
    )
    category = models.CharField(max_length=20, choices=Category.choices)
    message = models.CharField(max_length=240)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
