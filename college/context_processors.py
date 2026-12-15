from .permissions import get_user_college, get_user_feature_access
from .models import CollegeFeatureAccess


def college_features(request):
    """
    Context processor providing current user's college and feature toggles to all templates.
    """
    if not hasattr(request, 'user') or not request.user.is_authenticated:
        return {'college_features': None, 'user_college': None}

    user = request.user
    if user.role == 'admin':
        # Super admin has all features enabled
        dummy_all_enabled = {
            'is_super_admin': True,
            'is_active': True,
            'enable_exams': True,
            'enable_practice_tests': True,
            'enable_pre_assessment': True,
            'enable_materials': True,
            'enable_compiler': True,
            'enable_company_prep': True,
            'enable_resumes': True,
            'enable_trainer_sessions': True,
            'enable_attendance': True,
            'enable_tpo': True,
        }
        return {
            'college_features': dummy_all_enabled,
            'user_college': None
        }

    college = get_user_college(user)
    if not college:
        return {'college_features': None, 'user_college': None}

    features = CollegeFeatureAccess.get_for_college(college)
    data = {
        'college_features': features,
        'user_college': college,
    }
    if user.role == 'faculty':
        f_prof = getattr(user, 'faculty_profile', None)
        data['faculty_profile'] = f_prof
        data['profile'] = f_prof
    elif user.role == 'college_admin':
        data['college_admin_profile'] = getattr(user, 'college_admin_profile', None)

    return data

