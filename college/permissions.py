from functools import wraps
from django.shortcuts import render, redirect
from django.http import JsonResponse, HttpResponseForbidden
from django.contrib import messages
from college.models import CollegeFeatureAccess, CollegeAdminProfile
from student.models import StudentProfile
from tpo.models import TpoProfile
from trainer.models import TrainerProfile


def get_user_college(user):
    """
    Returns the College associated with the given user based on their role,
    or None if the user is a super admin or not associated with a college.
    """
    if not user.is_authenticated:
        return None

    if user.role == 'college_admin':
        profile = getattr(user, 'college_admin_profile', None)
        return profile.college if profile else None

    if user.role == 'student':
        profile = StudentProfile.objects.filter(user=user, is_current=True).select_related('college').first()
        if not profile:
            profile = StudentProfile.objects.filter(user=user).select_related('college').first()
        return profile.college if profile else None

    if user.role == 'tpo':
        profile = getattr(user, 'tpoprofile', None)
        return profile.college if profile else None

    if user.role == 'trainer':
        profile = getattr(user, 'trainerprofile', None)
        return profile.college if profile and profile.college else None

    if user.role == 'faculty':
        profile = getattr(user, 'faculty_profile', None)
        return profile.college if profile and profile.college else None

    return None


def get_user_feature_access(user):
    """
    Returns CollegeFeatureAccess for the user's college.
    Super admin ('admin') gets None (or full bypass).
    """
    if not user.is_authenticated:
        return None
    if user.role == 'admin':
        return None  # Super admin has unrestricted access

    college = get_user_college(user)
    if not college:
        return None

    return CollegeFeatureAccess.get_for_college(college)


def is_college_admin(user):
    return user.is_authenticated and (user.role == 'college_admin' or user.role == 'admin')


def is_super_admin(user):
    return user.is_authenticated and user.role == 'admin'


def college_admin_required(view_func):
    """Decorator ensuring the logged-in user is a College Admin or Super Admin."""
    @wraps(view_func)
    def _wrapped_view(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect('login')
        if request.user.role not in ('college_admin', 'admin'):
            messages.error(request, "Access restricted to College Administrators.")
            return redirect('login')
        return view_func(request, *args, **kwargs)
    return _wrapped_view


def feature_required(feature_name, feature_label=None):
    """
    Decorator to guard views based on college feature subscription.
    feature_name: e.g. 'enable_exams', 'enable_compiler', 'enable_company_prep'
    """
    if not feature_label:
        feature_label = feature_name.replace('enable_', '').replace('_', ' ').title()

    def decorator(view_func):
        @wraps(view_func)
        def _wrapped_view(request, *args, **kwargs):
            user = request.user
            if not user.is_authenticated:
                return redirect('login')

            # Super admin always has access
            if user.role == 'admin':
                return view_func(request, *args, **kwargs)

            college = get_user_college(user)
            if not college:
                # If no college bound, allow default or proceed
                return view_func(request, *args, **kwargs)

            features = CollegeFeatureAccess.get_for_college(college)
            is_ajax_or_api = (
                request.headers.get('x-requested-with') == 'XMLHttpRequest' or
                request.path.startswith('/api/') or
                '/api/' in request.path or
                'application/json' in request.headers.get('Accept', '') or
                request.content_type == 'application/json'
            )

            if not features.is_subscription_valid():
                if features.is_expired:
                    reason = f'Your institution subscription expired on {features.subscription_end.strftime("%d %b %Y") if features.subscription_end else "an earlier date"}. Please contact your administrator to renew.'
                else:
                    reason = 'Your institution subscription is currently paused or inactive. Please contact your college administrator.'

                if is_ajax_or_api:
                    return JsonResponse({
                        'status': 'error',
                        'success': False,
                        'message': reason,
                        'error': reason
                    }, status=403)
                return render(request, 'college/feature_disabled.html', {
                    'feature_label': feature_label,
                    'reason': reason
                }, status=403)

            if not getattr(features, feature_name, True):
                reason = f'The "{feature_label}" module is not included in your institution subscription plan. Please contact your administrator to upgrade.'
                if is_ajax_or_api:
                    return JsonResponse({
                        'status': 'error',
                        'success': False,
                        'message': reason,
                        'error': reason
                    }, status=403)
                return render(request, 'college/feature_disabled.html', {
                    'feature_label': feature_label,
                    'reason': reason
                }, status=403)

            return view_func(request, *args, **kwargs)
        return _wrapped_view
    return decorator

