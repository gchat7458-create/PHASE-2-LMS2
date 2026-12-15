from django.db import migrations


def split_cross_college_assignments(apps, schema_editor):
    database = schema_editor.connection.alias
    Assignment = apps.get_model("assessments", "InterviewAssignment")
    Session = apps.get_model("assessments", "InterviewSession")
    StudentProfile = apps.get_model("student", "StudentProfile")

    for assignment in (
        Assignment.objects.using(database)
        .filter(college__isnull=True)
        .iterator()
    ):
        student_ids = set(
            assignment.students.using(database).values_list("pk", flat=True)
        )
        sessions = list(
            Session.objects.using(database)
            .filter(assignment_id=assignment.pk)
            .values_list("pk", "user_id", "college_id")
        )
        user_ids = student_ids | {user_id for _, user_id, _ in sessions}
        profiles = StudentProfile.objects.using(database).filter(
            user_id__in=user_ids,
            is_current=True,
        ).values_list("user_id", "college_id")
        college_by_user = dict(profiles)

        if any(user_id not in college_by_user for user_id in student_ids):
            continue

        students_by_college = {}
        for user_id in student_ids:
            students_by_college.setdefault(college_by_user[user_id], set()).add(
                user_id
            )

        sessions_by_college = {}
        for session_id, user_id, college_id in sessions:
            session_college_id = college_by_user.get(user_id) or college_id
            if not session_college_id:
                break
            sessions_by_college.setdefault(session_college_id, []).append(
                session_id
            )
        else:
            college_ids = sorted(
                set(students_by_college) | set(sessions_by_college),
                key=str,
            )
            if not college_ids:
                continue
            if len(college_ids) == 1:
                Assignment.objects.using(database).filter(pk=assignment.pk).update(
                    college_id=college_ids[0]
                )
                continue

            first_college_id = college_ids[0]
            Assignment.objects.using(database).filter(pk=assignment.pk).update(
                college_id=first_college_id
            )
            assignment.college_id = first_college_id
            assignment.students.set(students_by_college.get(first_college_id, set()))
            Session.objects.using(database).filter(
                pk__in=sessions_by_college.get(first_college_id, [])
            ).update(assignment_id=assignment.pk)

            for college_id in college_ids[1:]:
                clone = Assignment.objects.using(database).create(
                    title=assignment.title,
                    role=assignment.role,
                    job_description=assignment.job_description,
                    college_id=college_id,
                    question_limit=assignment.question_limit,
                    is_active=assignment.is_active,
                )
                Assignment.objects.using(database).filter(pk=clone.pk).update(
                    created_at=assignment.created_at
                )
                clone.students.set(students_by_college.get(college_id, set()))
                Session.objects.using(database).filter(
                    pk__in=sessions_by_college.get(college_id, [])
                ).update(assignment_id=clone.pk)


class Migration(migrations.Migration):

    dependencies = [
        ("assessments", "0006_backfill_prepwise_colleges"),
        ("student", "0012_unique_current_student_profile"),
    ]

    operations = [
        migrations.RunPython(
            split_cross_college_assignments,
            migrations.RunPython.noop,
        ),
    ]
