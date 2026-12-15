from django.db import migrations


def backfill_prepwise_colleges(apps, schema_editor):
    database = schema_editor.connection.alias
    Assignment = apps.get_model("assessments", "InterviewAssignment")
    Exam = apps.get_model("assessments", "Exam")
    ExamAttempt = apps.get_model("assessments", "ExamAttempt")
    Session = apps.get_model("assessments", "InterviewSession")
    StudentProfile = apps.get_model("student", "StudentProfile")

    def college_for_users(user_ids):
        college_ids = set(
            StudentProfile.objects.using(database)
            .filter(user_id__in=user_ids, is_current=True)
            .values_list("college_id", flat=True)
        )
        return next(iter(college_ids)) if len(college_ids) == 1 else None

    for assignment in Assignment.objects.using(database).filter(
        college__isnull=True
    ).iterator():
        user_ids = set(
            assignment.students.using(database).values_list("pk", flat=True)
        )
        user_ids.update(
            Session.objects.using(database)
            .filter(assignment_id=assignment.pk)
            .values_list("user_id", flat=True)
        )
        college_id = college_for_users(user_ids)
        if college_id:
            Assignment.objects.using(database).filter(pk=assignment.pk).update(
                college_id=college_id
            )

    for exam in Exam.objects.using(database).filter(college__isnull=True).iterator():
        user_ids = set(
            exam.assigned_students.using(database).values_list("pk", flat=True)
        )
        user_ids.update(
            ExamAttempt.objects.using(database)
            .filter(exam_id=exam.pk)
            .values_list("user_id", flat=True)
        )
        college_id = college_for_users(user_ids)
        if college_id:
            Exam.objects.using(database).filter(pk=exam.pk).update(
                college_id=college_id
            )

    for session in (
        Session.objects.using(database)
        .filter(college__isnull=True)
        .select_related("assignment")
        .iterator()
    ):
        college_id = (
            session.assignment.college_id if session.assignment_id else None
        ) or college_for_users([session.user_id])
        if college_id:
            Session.objects.using(database).filter(pk=session.pk).update(
                college_id=college_id
            )


class Migration(migrations.Migration):

    dependencies = [
        ("assessments", "0005_exam_college_interviewassignment_college_and_more"),
        ("student", "0012_unique_current_student_profile"),
    ]

    operations = [
        migrations.RunPython(backfill_prepwise_colleges, migrations.RunPython.noop),
    ]
