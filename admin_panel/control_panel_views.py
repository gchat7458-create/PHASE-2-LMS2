import json
import logging
from django.shortcuts import render, get_object_or_404
from django.contrib.auth.decorators import login_required, user_passes_test
from django.http import JsonResponse, HttpResponseBadRequest
from django.views.decorators.http import require_GET, require_POST
from django.db import transaction
from django.contrib.auth import get_user_model
from college.models import College, CollegeFeatureAccess, CollegeAdminProfile
from student.models import StudentProfile
from trainer.models import TrainerProfile
from tpo.models import TpoProfile

User = get_user_model()
logger = logging.getLogger(__name__)


def is_super_admin(user):
    return user.is_authenticated and user.role == 'admin'


@login_required
@user_passes_test(is_super_admin)
def control_panel_page(request):
    """
    Super Admin Master Control Panel:
    View all client colleges, manage feature licensing, and assign college admins.
    """
    colleges = College.objects.all().order_by('-created_at')
    college_data = []

    for col in colleges:
        features = CollegeFeatureAccess.get_for_college(col)
        student_count = StudentProfile.objects.filter(college=col, is_current=True).count()
        trainer_count = TrainerProfile.objects.filter(college=col).count()
        tpo_count = TpoProfile.objects.filter(college=col).count()
        admins = CollegeAdminProfile.objects.filter(college=col).select_related('user')

        college_data.append({
            'college': col,
            'features': features,
            'student_count': student_count,
            'trainer_count': trainer_count,
            'tpo_count': tpo_count,
            'admins': admins,
        })

    active_count = sum(1 for item in college_data if item['features'].subscription_status == 'active')
    paused_count = sum(1 for item in college_data if item['features'].subscription_status == 'paused')
    expired_count = sum(1 for item in college_data if item['features'].subscription_status == 'expired')

    return render(request, 'admin_control_panel.html', {
        'college_data': college_data,
        'total_colleges': colleges.count(),
        'active_subscriptions': active_count,
        'paused_subscriptions': paused_count,
        'expired_subscriptions': expired_count,
    })


@login_required
@user_passes_test(is_super_admin)
@require_GET
def api_get_college_features(request, college_id):
    """Get feature toggles and limits for a specific college."""
    college = get_object_or_404(College, pk=college_id)
    features = CollegeFeatureAccess.get_for_college(college)

    return JsonResponse({
        'status': 'success',
        'college': {
            'id': str(college.id),
            'name': college.name,
            'contact_email': college.contact_email or '',
            'contact_number': str(college.contact_number or ''),
        },
        'features': {
            'is_active': features.is_active,
            'subscription_status': features.subscription_status,
            'is_expired': features.is_expired,
            'days_remaining': features.days_remaining,
            'max_students': features.max_students,
            'subscription_start': str(features.subscription_start) if features.subscription_start else '',
            'subscription_end': str(features.subscription_end) if features.subscription_end else '',
            'enable_exams': features.enable_exams,
            'enable_practice_tests': features.enable_practice_tests,
            'enable_pre_assessment': features.enable_pre_assessment,
            'enable_materials': features.enable_materials,
            'enable_compiler': features.enable_compiler,
            'enable_company_prep': features.enable_company_prep,
            'enable_resumes': features.enable_resumes,
            'enable_trainer_sessions': features.enable_trainer_sessions,
            'enable_attendance': features.enable_attendance,
            'enable_tpo': features.enable_tpo,
        }
    })


@login_required
@user_passes_test(is_super_admin)
@require_POST
def api_update_college_features(request, college_id):
    """Update feature licensing toggles for a college."""
    college = get_object_or_404(College, pk=college_id)
    features = CollegeFeatureAccess.get_for_college(college)

    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({'status': 'error', 'message': 'Invalid JSON body.'}, status=400)

    # Boolean feature fields
    bool_fields = [
        'is_active', 'enable_exams', 'enable_practice_tests',
        'enable_pre_assessment', 'enable_materials', 'enable_compiler',
        'enable_company_prep', 'enable_resumes', 'enable_trainer_sessions',
        'enable_attendance', 'enable_tpo'
    ]

    for field in bool_fields:
        if field in data:
            setattr(features, field, bool(data[field]))
            if field == 'is_active':
                college.is_active = bool(data[field])
                college.save(update_fields=['is_active'])

    if 'max_students' in data:
        try:
            features.max_students = max(0, int(data['max_students']))
        except (ValueError, TypeError):
            pass

    if 'subscription_start' in data:
        features.subscription_start = _parse_date_input(data.get('subscription_start'))

    if 'subscription_end' in data:
        features.subscription_end = _parse_date_input(data.get('subscription_end'))

    features.save()

    return JsonResponse({
        'status': 'success',
        'message': f'Licensing configuration for "{college.name}" updated successfully.',
        'subscription_status': features.subscription_status,
        'is_active': features.is_active,
        'days_remaining': features.days_remaining,
    })


def _parse_date_input(val):
    if not val:
        return None
    val = str(val).strip()
    if not val:
        return None
    from datetime import datetime
    try:
        return datetime.strptime(val[:10], '%Y-%m-%d').date()
    except Exception:
        return None


@login_required
@user_passes_test(is_super_admin)
@require_POST
def api_toggle_college_subscription(request, college_id):
    """
    Quick Pause / Resume / Renew a College's subscription.
    Accepts action: 'pause' | 'resume' | 'renew' | 'set_dates'
    """
    college = get_object_or_404(College, pk=college_id)
    features = CollegeFeatureAccess.get_for_college(college)

    try:
        data = json.loads(request.body)
    except Exception:
        data = request.POST

    action = (data.get('action') or '').strip().lower()

    from django.utils import timezone
    from datetime import timedelta
    today = timezone.now().date()

    if action == 'pause':
        features.is_active = False
        features.save()
        college.is_active = False
        college.save(update_fields=['is_active'])
        msg = f'Subscription for "{college.name}" has been PAUSED. Portal access is temporarily suspended.'
    elif action == 'resume':
        features.is_active = True
        college.is_active = True
        college.save(update_fields=['is_active'])
        # If expired, auto-extend by 1 year or provided date
        end_d = features._get_end_date()
        if end_d and today > end_d:
            new_end = _parse_date_input(data.get('subscription_end'))
            if new_end:
                features.subscription_end = new_end
            else:
                features.subscription_end = today + timedelta(days=365)
        features.save()
        msg = f'Subscription for "{college.name}" has been RESUMED and is now ACTIVE.'
    elif action in ('renew', 'extend'):
        features.is_active = True
        college.is_active = True
        college.save(update_fields=['is_active'])
        new_end = _parse_date_input(data.get('subscription_end'))
        days = int(data.get('days', 0) or 0)
        end_d = features._get_end_date()
        if new_end:
            features.subscription_end = new_end
        elif days > 0:
            base_date = end_d if (end_d and end_d >= today) else today
            features.subscription_end = base_date + timedelta(days=days)
        else:
            features.subscription_end = today + timedelta(days=365)

        if not features.subscription_start:
            features.subscription_start = today
        features.save()
        msg = f'Subscription for "{college.name}" renewed until {features.subscription_end.strftime("%d %b %Y")}.'
    elif action == 'set_dates':
        if 'subscription_start' in data:
            features.subscription_start = _parse_date_input(data.get('subscription_start'))
        if 'subscription_end' in data:
            features.subscription_end = _parse_date_input(data.get('subscription_end'))
        if 'is_active' in data:
            features.is_active = bool(data['is_active'])
            college.is_active = bool(data['is_active'])
            college.save(update_fields=['is_active'])
        features.save()
        msg = f'Subscription dates for "{college.name}" updated successfully.'
    else:
        # Default toggle
        features.is_active = not features.is_active
        college.is_active = features.is_active
        college.save(update_fields=['is_active'])
        features.save()
        msg = f'Subscription for "{college.name}" is now {"ACTIVE" if features.is_active else "PAUSED"}.'

    return JsonResponse({
        'status': 'success',
        'message': msg,
        'is_active': features.is_active,
        'subscription_status': features.subscription_status,
        'subscription_start': str(features.subscription_start) if features.subscription_start else '',
        'subscription_end': str(features.subscription_end) if features.subscription_end else '',
        'days_remaining': features.days_remaining,
    })


@login_required
@user_passes_test(is_super_admin)
@require_POST
def api_create_college_admin(request):
    """Create a new College Administrator account linked to a college."""
    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({'status': 'error', 'message': 'Invalid JSON body.'}, status=400)

    college_id = data.get('college_id')
    first_name = data.get('first_name', '').strip()
    email = data.get('email', '').strip().lower()
    mobile_number = data.get('mobile_number', '').strip()
    gender = data.get('gender', 'NA')
    password = data.get('password', '').strip()
    designation = data.get('designation', 'College Administrator').strip()

    if not (college_id and first_name and email and password):
        return JsonResponse({'status': 'error', 'message': 'College, Name, Email, and Password are required.'}, status=400)

    if User.objects.filter(email__iexact=email).exists():
        return JsonResponse({'status': 'error', 'message': 'An account with this email already exists.'}, status=400)

    college = get_object_or_404(College, pk=college_id)

    try:
        with transaction.atomic():
            user = User.objects.create_user(
                email=email,
                password=password,
                first_name=first_name,
                mobile_number=mobile_number or '+910000000000',
                gender=gender,
                role='college_admin',
                is_active=True,
                is_verified=True,
            )
            profile = CollegeAdminProfile.objects.create(
                user=user,
                college=college,
                designation=designation or 'College Administrator',
            )

        return JsonResponse({
            'status': 'success',
            'message': f'College Admin "{first_name}" created successfully for {college.name}.',
            'admin': {
                'id': str(user.id),
                'name': user.first_name,
                'email': user.email,
                'college_name': college.name,
                'designation': profile.designation,
            }
        })
    except Exception as e:
        logger.exception("Error creating college admin: %s", e)
        return JsonResponse({'status': 'error', 'message': str(e)}, status=500)


@login_required
@user_passes_test(is_super_admin)
@require_POST
def api_delete_college_admin(request, user_id):
    """Delete a College Administrator account."""
    admin_user = get_object_or_404(User, pk=user_id, role='college_admin')
    name = admin_user.first_name or admin_user.email
    admin_user.delete()
    return JsonResponse({
        'status': 'success',
        'message': f'College Admin "{name}" removed successfully.',
    })

