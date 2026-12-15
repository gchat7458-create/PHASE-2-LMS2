from django.db import migrations
from django.db.models import F, OuterRef, Subquery
from django.db.models.functions import Coalesce


def backfill_last_seen_at(apps, schema_editor):
    session_model = apps.get_model("assessments", "InterviewSession")
    message_model = apps.get_model("assessments", "InterviewMessage")
    database = schema_editor.connection.alias
    latest_message = (
        message_model.objects.using(database)
        .filter(session_id=OuterRef("pk"))
        .order_by("-created_at", "-pk")
        .values("created_at")[:1]
    )
    session_model.objects.using(database).update(
        last_seen_at=Coalesce(Subquery(latest_message), F("started_at"))
    )


class Migration(migrations.Migration):
    dependencies = [
        ("assessments", "0003_interviewsession_fullscreen_exit_count_and_more"),
    ]

    operations = [
        migrations.RunPython(backfill_last_seen_at, migrations.RunPython.noop),
    ]
