from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("assessments", "0010_interviewsession_exam_links"),
    ]

    operations = [
        migrations.AddField(
            model_name="interviewsession",
            name="interview_focus",
            field=models.TextField(blank=True, default=""),
        ),
    ]
