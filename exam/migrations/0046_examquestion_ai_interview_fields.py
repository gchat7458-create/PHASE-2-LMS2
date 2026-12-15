from django.db import migrations, models
import django.core.validators


class Migration(migrations.Migration):

    dependencies = [
        ("exam", "0045_aigeneratedtestsession_aiquestionbank_and_more"),
    ]

    operations = [
        migrations.AddField(
            model_name="examquestion",
            name="ai_interview_job_description",
            field=models.TextField(blank=True, default=""),
        ),
        migrations.AddField(
            model_name="examquestion",
            name="ai_interview_question_limit",
            field=models.PositiveSmallIntegerField(
                blank=True,
                help_text="Maximum AI interviewer questions, including the opening question.",
                null=True,
                validators=[
                    django.core.validators.MinValueValidator(1),
                    django.core.validators.MaxValueValidator(20),
                ],
            ),
        ),
        migrations.AddField(
            model_name="examquestion",
            name="ai_interview_role",
            field=models.CharField(blank=True, default="", max_length=160),
        ),
        migrations.AlterField(
            model_name="examquestion",
            name="type",
            field=models.CharField(
                choices=[
                    ("MCQ", "MCQ"),
                    ("TF", "TrueFalse"),
                    ("Code", "Coding"),
                    ("DESC", "Descriptive"),
                    ("AI_INTERVIEW", "AI Interview"),
                ],
                max_length=20,
            ),
        ),
    ]
