from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("assessments", "0008_interviewsession_camera_sharing_consented_at_and_more"),
    ]

    operations = [
        migrations.AddField(
            model_name="interviewsession",
            name="face_status",
            field=models.CharField(blank=True, default="", max_length=32),
        ),
        migrations.AddField(
            model_name="interviewsession",
            name="face_violation_count",
            field=models.PositiveIntegerField(default=0),
        ),
    ]
