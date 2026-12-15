from django.shortcuts import redirect
from django.contrib.auth import logout
from django.contrib import messages
from django.urls import reverse
from django.http import JsonResponse
import logging

logger = logging.getLogger(__name__)


class InstitutionSubscriptionMiddleware:
    """
    On every request, checks if the logged-in user's institution subscription
    is paused, suspended, or expired.
    If invalid, logs them out and redirects to login with an explanatory message.
    Super Admins (role == 'admin') are completely exempt.
    """

    EXEMPT_PREFIXES = (
        '/static/',
        '/media/',
        '/login/',
        '/logout/',
        '/api/users/logout/',
        '/password-reset/',
        '/resend-verification-email/',
    )

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        # 1. Skip unauthenticated users or Super Admins
        if not request.user.is_authenticated or getattr(request.user, 'role', None) == 'admin':
            return self.get_response(request)

        # 2. Skip exempt paths
        path = request.path
        if any(path.startswith(prefix) for prefix in self.EXEMPT_PREFIXES):
            return self.get_response(request)

        # 3. Check institution subscription
        try:
            from college.permissions import get_user_college
            from college.models import CollegeFeatureAccess

            college = get_user_college(request.user)
            if college:
                features = CollegeFeatureAccess.get_for_college(college)
                if not features.is_subscription_valid() or not college.is_active:
                    if features.is_expired:
                        exp_d = features._get_end_date()
                        exp_str = exp_d.strftime('%d %b %Y') if exp_d else 'recently'
                        msg = (
                            f"Your institution's ({college.name}) subscription expired on {exp_str}. "
                            f"Portal access is currently suspended. Please contact your administrator."
                        )
                    else:
                        msg = (
                            f"Your institution's ({college.name}) subscription is currently paused / suspended. "
                            f"Portal access is disabled. Please contact your administrator."
                        )

                    logout(request)

                    if (
                        request.headers.get('x-requested-with') == 'XMLHttpRequest'
                        or path.startswith('/api/')
                    ):
                        return JsonResponse(
                            {
                                'status': 'error',
                                'message': msg,
                                'subscription_suspended': True,
                                'redirect_url': reverse('login'),
                            },
                            status=403,
                        )

                    messages.error(request, msg)
                    return redirect('login')

        except Exception as exc:
            logger.exception("Error verifying institution subscription in middleware: %s", exc)

        return self.get_response(request)

