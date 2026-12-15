from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ("assessments", "0009_interviewsession_face_violation_fields"),
        ("exam", "0046_examquestion_ai_interview_fields"),
    ]

    operations = [
        migrations.AddField(
            model_name="interviewsession",
            name="exam_question",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="ai_interview_sessions",
                to="exam.examquestion",
            ),
        ),
        migrations.AddField(
            model_name="interviewsession",
            name="scheduled_exam",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="ai_interview_sessions",
                to="exam.scheduledexam",
            ),
        ),
    ]
