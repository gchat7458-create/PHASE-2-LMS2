from django import forms
from django.contrib.auth import get_user_model
from django.db.models import Q

from college.models import College
from student.models import StudentProfile

from .models import Exam, InterviewAssignment, Question


User = get_user_model()


class StudentSelectionField(forms.ModelMultipleChoiceField):
    def label_from_instance(self, user):
        name = user.get_full_name()
        return f"{name} ({user.email})" if name else user.email


def _configure_college_scope(form, user, college_id):
    college_field = form.fields["college"]
    if user and user.role == "college_admin":
        profile = getattr(user, "college_admin_profile", None)
        college = profile.college if profile else None
        colleges = College.objects.filter(pk=college.pk) if college else College.objects.none()
        selected_college_id = college.pk if college else None
        college_field.widget = forms.HiddenInput()
    else:
        colleges = College.objects.filter(is_active=True).order_by("name")
        if form.instance.pk and form.instance.college_id:
            colleges = College.objects.filter(
                Q(is_active=True) | Q(pk=form.instance.college_id)
            ).order_by("name")
        selected_college_id = (
            college_id
            or form.data.get(form.add_prefix("college"))
            or getattr(form.instance, "college_id", None)
        )
        college_field.widget = forms.HiddenInput()

    college_field.queryset = colleges
    if selected_college_id:
        college_field.initial = selected_college_id
        student_ids = StudentProfile.objects.filter(
            college_id=selected_college_id,
            is_current=True,
            user__role="student",
            user__is_active=True,
        ).values_list("user_id", flat=True)
        student_field = (
            "students" if "students" in form.fields else "assigned_students"
        )
        form.fields[student_field].queryset = User.objects.filter(
            pk__in=student_ids
        ).order_by("first_name", "last_name", "email")


class InterviewAssignmentForm(forms.ModelForm):
    students = StudentSelectionField(
        queryset=get_user_model().objects.none(),
        required=False,
        widget=forms.CheckboxSelectMultiple,
        help_text="Select the active student accounts that should receive this interview.",
    )

    class Meta:
        model = InterviewAssignment
        fields = (
            "title",
            "role",
            "job_description",
            "college",
            "question_limit",
            "students",
            "is_active",
        )
        widgets = {
            "title": forms.TextInput(attrs={"placeholder": "e.g. Backend engineer screening"}),
            "role": forms.TextInput(attrs={"placeholder": "e.g. Backend engineer"}),
            "job_description": forms.Textarea(
                attrs={
                    "rows": 7,
                    "placeholder": "Paste the role requirements and responsibilities.",
                }
            ),
            "question_limit": forms.NumberInput(attrs={"min": 1, "max": 20}),
        }

    def __init__(self, *args, user=None, college_id=None, **kwargs):
        super().__init__(*args, **kwargs)
        _configure_college_scope(self, user, college_id)

    def clean(self):
        cleaned_data = super().clean()
        college = cleaned_data.get("college")
        if not college:
            self.add_error("college", "Choose a college for this assignment.")
        elif (
            self.instance.pk
            and self.instance.college_id != college.pk
            and self.instance.sessions.exists()
        ):
            self.add_error(
                "college",
                "An assignment with interview history cannot be moved to another college.",
            )
        return cleaned_data


class ExamAssignmentForm(forms.ModelForm):
    assigned_students = StudentSelectionField(
        queryset=get_user_model().objects.none(),
        required=False,
        widget=forms.CheckboxSelectMultiple,
        help_text="Select the active student accounts allowed to take this exam.",
    )

    class Meta:
        model = Exam
        fields = (
            "company",
            "title",
            "description",
            "college",
            "duration_minutes",
            "is_active",
            "access_mode",
            "assigned_students",
        )
        widgets = {
            "company": forms.TextInput(attrs={"placeholder": "e.g. Example Company"}),
            "title": forms.TextInput(attrs={"placeholder": "e.g. Python fundamentals"}),
            "description": forms.Textarea(
                attrs={"rows": 4, "placeholder": "What should students expect?"}
            ),
            "duration_minutes": forms.NumberInput(attrs={"min": 1}),
            "access_mode": forms.RadioSelect,
        }

    def __init__(self, *args, user=None, college_id=None, **kwargs):
        super().__init__(*args, **kwargs)
        _configure_college_scope(self, user, college_id)

    def clean(self):
        cleaned_data = super().clean()
        college = cleaned_data.get("college")
        if not college:
            self.add_error("college", "Choose a college for this exam.")
        elif (
            self.instance.pk
            and self.instance.college_id != college.pk
            and self.instance.attempts.exists()
        ):
            self.add_error(
                "college",
                "An exam with student attempts cannot be moved to another college.",
            )
        if (
            cleaned_data.get("access_mode") == Exam.AccessMode.SELECTED_STUDENTS
            and not cleaned_data.get("assigned_students")
        ):
            self.add_error(
                "assigned_students",
                "Choose at least one student, or make this exam available to all students.",
            )
        return cleaned_data


ExamQuestionFormSet = forms.inlineformset_factory(
    Exam,
    Question,
    fields=(
        "text",
        "option_a",
        "option_b",
        "option_c",
        "option_d",
        "correct_option",
        "explanation",
        "order",
    ),
    extra=1,
    can_delete=True,
)
