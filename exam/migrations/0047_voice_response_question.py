from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("exam", "0046_examquestion_ai_interview_fields"),
    ]

    operations = [
        migrations.AddField(
            model_name="examquestion",
            name="voice_response_language",
            field=models.CharField(
                choices=[
                    ("en-IN", "English (India)"),
                    ("en-US", "English (United States)"),
                    ("en-GB", "English (United Kingdom)"),
                    ("hi-IN", "Hindi (India)"),
                    ("ta-IN", "Tamil (India)"),
                    ("te-IN", "Telugu (India)"),
                ],
                default="en-IN",
                help_text="Language used for speaking the prompt and transcribing a voice response.",
                max_length=10,
            ),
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
                    ("VOICE", "Voice Response"),
                ],
                max_length=20,
            ),
        ),
    ]
