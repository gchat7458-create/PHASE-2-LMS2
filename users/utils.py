# users/utils.py
import logging
from urllib.parse import urljoin

from django.conf import settings
from django.core.mail import send_mail
from django.contrib.auth.tokens import default_token_generator
from django.utils.http import urlsafe_base64_encode
from django.utils.encoding import force_bytes
from django.urls import reverse
from django.db import transaction
from django.utils import timezone

logger = logging.getLogger(__name__)


<<<<<<< Updated upstream
def send_verification_email_message(user, verify_url):
    subject = "Welcome to AtomShaale - Complete your registration"
    learner_name = user.get_full_name() or user.first_name or "Learner"
    message = (
        f"Hi {learner_name},\n\n"
        "We are pleased to welcome you to AtomShaale, your digital learning companion powered by Atom.\n\n"
        "To complete your registration, please verify your email address and set your password by clicking the link below.\n\n"
        f"{verify_url}\n\n"
        "You are now logged into our Learning Management System, where you can:\n\n"
        "Access your courses and study materials\n"
        "Appear for exams, view results, and track your progress\n\n"
        "We encourage you to explore the platform, stay organized, and make the most of your learning journey.\n\n"
        "For any assistance or queries, please reach out to your College Management.\n\n"
        "We wish you a successful and enriching learning experience.\n\n"
        "If you have not registered or believe this message was sent to you by mistake, please feel free to ignore it.\n\n"
        "Regards,\n"
        "The AtomShaale Team"
    )
    sent_count = send_mail(
        subject,
        message,
        settings.DEFAULT_FROM_EMAIL,
        [user.email],
        fail_silently=False,
    )
    if sent_count != 1:
        raise RuntimeError("The configured email backend did not accept the verification email.")
    user.email_sent = True
    user.email_sent_at = timezone.now()
    user.save(update_fields=['email_sent', 'email_sent_at'])
=======
def _extract_client_ip(request):
    if not request:
        return None
    forwarded = request.META.get('HTTP_X_FORWARDED_FOR', '')
    raw_ip = forwarded.split(',')[0].strip() if forwarded else request.META.get('REMOTE_ADDR', '')
    return raw_ip or None


def record_user_activity(
    user=None,
    email='',
    action='',
    status='success',
    college_id=None,
    college_name='',
    details='',
    request=None,
):
    """Best-effort audit logger for user registration, emails, password setup, and logins."""
    try:
        from users.models import UserActivityLog

        resolved_email = email or (getattr(user, 'email', '') if user else '')
        if not resolved_email or not action:
            return None

        resolved_name = ''
        resolved_role = ''
        if user is not None:
            resolved_name = (user.get_full_name() or user.first_name or '').strip()
            resolved_role = getattr(user, 'role', '') or ''
            if not college_id and resolved_role != 'admin':
                try:
                    from college.permissions import get_user_college
                    col = get_user_college(user)
                    if col:
                        college_id = col.id
                        college_name = college_name or col.name
                except Exception:
                    pass

        return UserActivityLog.objects.create(
            user=user if getattr(user, 'pk', None) else None,
            email=resolved_email,
            full_name=resolved_name[:150],
            role=resolved_role[:20],
            action=action,
            status=status,
            college_id=college_id,
            college_name=(college_name or '')[:150],
            details=(details or '')[:255],
            ip_address=_extract_client_ip(request),
        )
    except Exception:
        logger.debug("Skipping UserActivityLog write for action=%s", action, exc_info=True)
        return None
>>>>>>> Stashed changes


def send_verification_email(request, user):
    try:
        uidb64 = urlsafe_base64_encode(force_bytes(user.pk))
        token = default_token_generator.make_token(user)
        verify_url = urljoin(
            request.build_absolute_uri('/'),
            reverse('email_verify', kwargs={'uidb64': uidb64, 'token': token}),
        )
<<<<<<< Updated upstream
        send_verification_email_message(user, verify_url)
=======
        subject = "Welcome to AtomShaale - Complete your registration"
        learner_name = user.get_full_name() or user.first_name or "Learner"
        message = (
            f"Hi {learner_name},\n\n"
            "We are pleased to welcome you to AtomShaale, your digital learning companion powered by Atom.\n\n"
            "To complete your registration, please verify your email address and set your password by clicking the link below.\n\n"
            f"{verify_url}\n\n"
            "You are now logged into our Learning Management System, where you can:\n\n"
            "Access your courses and study materials\n"
            "Appear for exams, view results, and track your progress\n\n"
            "We encourage you to explore the platform, stay organized, and make the most of your learning journey.\n\n"
            "For any assistance or queries, please reach out to your College Management.\n\n"
            "We wish you a successful and enriching learning experience.\n\n"
            "If you have not registered or believe this message was sent to you by mistake, please feel free to ignore it.\n\n"
            "Regards,\n"
            "The AtomShaale Team"
        )
        sent_count = send_mail(subject, message, settings.DEFAULT_FROM_EMAIL, [user.email])
        if sent_count != 1:
            logger.error("Verification email was not accepted by the configured backend for %s", user.email)
            record_user_activity(
                user=user,
                action='verification_email_failed',
                status='failed',
                details='Verification email rejected by backend',
                request=request,
            )
            return False
        record_user_activity(
            user=user,
            action='verification_email_sent',
            status='success',
            details='Verification email sent',
            request=request,
        )
>>>>>>> Stashed changes
        return True
    except Exception as exc:
        logger.exception("Verification email failed for %s: %s", user.email, exc)
        record_user_activity(
            user=user,
            action='verification_email_failed',
            status='failed',
            details=str(exc),
            request=request,
        )
        return False


def send_verification_email_on_commit(request, user):
    delivery_results = []
    base_url = request.build_absolute_uri('/')
    uidb64 = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)

    def deliver_after_commit():
        if settings.EMAIL_BACKEND != 'django.core.mail.backends.smtp.EmailBackend':
            delivery_results.append(send_verification_email(request, user))
            return

        try:
            from .tasks import send_verification_email_task

            result = send_verification_email_task.apply_async(
                args=[user.pk, base_url, uidb64, token]
            )
            delivery_results.append(result.id)
        except Exception:
            logger.exception(
                "Could not queue verification email for user id %s",
                user.pk,
            )
            delivery_results.append(False)

    transaction.on_commit(deliver_after_commit)
    return delivery_results[0] if delivery_results else None


def send_password_reset_email(user, uid, token, domain, protocol):
    reset_link = f"{protocol}://{domain}{reverse('password_reset_confirm', kwargs={'uidb64': uid, 'token': token})}"
    subject = "Reset Your Password - Atom Shaale LMS"
    message = (
        f"Hi {user.get_full_name() or user.email},\n\n"
        f"You requested a password reset. Click the link below to reset your password:\n\n"
        f"{reset_link}\n\n"
        "If you didn’t request this, please ignore this email."
    )
    try:
        sent_count = send_mail(
            subject,
            message,
            settings.DEFAULT_FROM_EMAIL,
            [user.email],
            fail_silently=False,
        )
        if sent_count != 1:
            logger.error(
                "Password reset email was not accepted by the configured backend for %s",
                user.email,
            )
            record_user_activity(
                user=user,
                action='password_reset_email_failed',
                status='failed',
                details='Password reset email rejected by backend',
            )
            return False
        record_user_activity(
            user=user,
            action='password_reset_email_sent',
            status='success',
            details='Password reset email sent',
        )
        return True
    except Exception as exc:
        logger.exception("Password reset email failed for %s: %s", user.email, exc)
        record_user_activity(
            user=user,
            action='password_reset_email_failed',
            status='failed',
            details=str(exc),
        )
        return False