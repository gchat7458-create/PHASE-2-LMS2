import uuid
from django.db import models
from django.contrib.auth.models import AbstractUser
from phonenumber_field.modelfields import PhoneNumberField
from .managers import CustomUserManager


class User(AbstractUser):
    username = None  # disable default username
    ROLE_CHOICES = [
        ('admin', 'Admin'),
        ('college_admin', 'College Admin'),
        ('student', 'Student'),
        ('trainer', 'Trainer'),
        ('tpo', 'TPO'),
        ('faculty', 'Teacher / Faculty'),
    ]
    GENDER_CHOICES = [('Male', 'Male'), ('Female', 'Female'), ('NA', 'Perfer Not to Say')]
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    role = models.CharField(max_length=20, choices=ROLE_CHOICES)
    #full_name = models.CharField(max_length=100)    we are using first_name
    email = models.EmailField(unique=True)
    mobile_number = PhoneNumberField(region='IN')
    gender = models.CharField(max_length=10, choices=GENDER_CHOICES)
    updated_at = models.DateTimeField(auto_now=True)
    is_verified = models.BooleanField(default=False)
    email_sent = models.BooleanField(default=False, help_text="True if verification email was sent successfully")
    email_sent_at = models.DateTimeField(null=True, blank=True, help_text="Timestamp when verification email was sent")
    password_set_at = models.DateTimeField(null=True, blank=True, help_text="Timestamp when password was set")

    #created_at = models.DateTimeField(auto_now_add=True) we are using date_joined

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['first_name','role','mobile_number','gender']
    
    objects = CustomUserManager()

    @property
    def is_mail_sent(self):
        """Returns True if verification email has been sent or if user is already verified."""
        return bool(self.email_sent or self.is_verified)

    @property
    def is_password_set(self):
        """Returns True if user has set a usable password / verified their account."""
        return bool(self.password_set_at or (self.is_verified and self.has_usable_password()))

    def __str__(self):
        return f"{self.first_name} ({self.email})"


class UserActivityLog(models.Model):
    """Audit log tracking registration, verification/reset emails, password setup, and logins."""

    ACTION_CHOICES = [
        ('registered', 'Registered'),
        ('verification_email_sent', 'Verification Email Sent'),
        ('verification_email_failed', 'Verification Email Failed'),
        ('password_reset_email_sent', 'Password Reset Email Sent'),
        ('password_reset_email_failed', 'Password Reset Email Failed'),
        ('set_password', 'Password Set / Verified'),
        ('login', 'Login'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        'users.User',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='activity_logs',
    )
    email = models.EmailField(db_index=True)
    full_name = models.CharField(max_length=150, blank=True, default='')
    role = models.CharField(max_length=20, blank=True, default='')
    action = models.CharField(max_length=40, choices=ACTION_CHOICES, db_index=True)
    status = models.CharField(max_length=20, default='success')
    college_id = models.UUIDField(null=True, blank=True, db_index=True)
    college_name = models.CharField(max_length=150, blank=True, default='')
    details = models.CharField(max_length=255, blank=True, default='')
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['action', 'created_at']),
            models.Index(fields=['email', 'action']),
        ]

    def __str__(self):
        return f"{self.email} - {self.action} ({self.created_at:%Y-%m-%d %H:%M})"
