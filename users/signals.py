from django.contrib.auth.signals import user_logged_in
from django.db.models.signals import post_save
from django.dispatch import receiver

from student.models import StudentProfile
from users.utils import record_user_activity


@receiver(user_logged_in)
def log_user_login_activity(sender, request, user, **kwargs):
    record_user_activity(
        user=user,
        action='login',
        status='success',
        details='User logged in',
        request=request,
    )


@receiver(post_save, sender=StudentProfile)
def log_student_profile_registered(sender, instance, created, **kwargs):
    if not created:
        return
    college_name = instance.college.name if getattr(instance, 'college', None) else ''
    record_user_activity(
        user=instance.user,
        action='registered',
        status='success',
        college_id=instance.college_id,
        college_name=college_name,
        details=f"Registered USN {instance.usn}",
    )
