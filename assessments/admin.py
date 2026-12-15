from django import forms
from django.contrib import admin
from django.contrib.auth import get_user_model

from .models import (
    Exam,
    ExamAnswer,
    ExamAttempt,
    InterviewAssignment,
    InterviewMessage,
    InterviewSession,
    Question,
)


class ExamAdminForm(forms.ModelForm):
    class Meta:
        model = Exam
        fields = "__all__"

    def clean(self):
        cleaned_data = super().clean()
        if (
            cleaned_data.get("access_mode") == Exam.AccessMode.SELECTED_STUDENTS
            and not cleaned_data.get("assigned_students")
        ):
            self.add_error(
                "assigned_students",
                "Choose at least one student, or make this exam available to all students.",
            )
        return cleaned_data


class QuestionInline(admin.TabularInline):
    model = Question
    extra = 1


@admin.register(Exam)
class ExamAdmin(admin.ModelAdmin):
    form = ExamAdminForm
    list_display = ("company", "title", "duration_minutes", "access_mode", "is_active")
    list_filter = ("company", "access_mode", "is_active")
    search_fields = ("company", "title")
    inlines = [QuestionInline]
    filter_horizontal = ("assigned_students",)

    def formfield_for_manytomany(self, db_field, request, **kwargs):
        if db_field.name == "assigned_students":
            kwargs["queryset"] = get_user_model().objects.filter(
                role="student", is_active=True
            ).order_by("email")
        return super().formfield_for_manytomany(db_field, request, **kwargs)


@admin.register(ExamAttempt)
class ExamAttemptAdmin(admin.ModelAdmin):
    list_display = ("user", "exam", "score", "total_questions", "started_at", "completed_at")
    list_filter = ("exam", "completed_at")
    readonly_fields = ("started_at", "completed_at", "score", "total_questions")


class InterviewMessageInline(admin.TabularInline):
    model = InterviewMessage
    extra = 0
    readonly_fields = ("speaker", "content", "created_at")
    can_delete = False


@admin.register(InterviewSession)
class InterviewSessionAdmin(admin.ModelAdmin):
    list_display = (
        "user",
        "role",
        "assignment",
        "question_limit",
        "evaluation_score",
        "started_at",
        "completed_at",
    )
    list_filter = ("completed_at",)
    search_fields = ("user__email", "user__first_name", "role", "assignment__title")
    inlines = [InterviewMessageInline]
    readonly_fields = (
        "user",
        "role",
        "assignment",
        "experience",
        "job_description",
        "resume_text",
        "question_limit",
        "started_at",
        "completed_at",
        "feedback",
        "evaluation",
        "evaluation_score",
    )


@admin.register(InterviewAssignment)
class InterviewAssignmentAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "role",
        "question_limit",
        "student_count",
        "is_active",
        "created_at",
    )
    list_filter = ("is_active", "created_at")
    search_fields = ("title", "role", "students__first_name", "students__email")
    filter_horizontal = ("students",)
    readonly_fields = ("created_at",)
    fieldsets = (
        (
            "Interview details",
            {
                "fields": (
                    "title",
                    "role",
                    "job_description",
                    "question_limit",
                    "is_active",
                )
            },
        ),
        (
            "Assign students",
            {
                "description": "Select the student accounts that should see this interview on their dashboard.",
                "fields": ("students",),
            },
        ),
        ("Record", {"fields": ("created_at",)}),
    )

    @admin.display(description="Students assigned")
    def student_count(self, obj):
        return obj.students.count()

    def formfield_for_manytomany(self, db_field, request, **kwargs):
        if db_field.name == "students":
            kwargs["queryset"] = get_user_model().objects.filter(
                role="student", is_active=True
            ).order_by("email")
        return super().formfield_for_manytomany(db_field, request, **kwargs)


@admin.register(ExamAnswer)
class ExamAnswerAdmin(admin.ModelAdmin):
    list_display = ("attempt", "question", "selected_option", "is_correct")
    readonly_fields = ("attempt", "question", "selected_option", "is_correct")
