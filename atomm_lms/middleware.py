from django.utils.deprecation import MiddlewareMixin

class CSPFrameAllowMiddleware(MiddlewareMixin):
    """
    Extends Content Security Policy headers to allow safe embedding of
    YouTube videos and Google Docs Viewer without overriding existing CSP rules.
    """

    def process_response(self, request, response):
        # Get any existing CSP header (from django-csp or settings)
        existing_csp = response.get("Content-Security-Policy", "")
        directives = [
            directive.strip()
            for directive in existing_csp.split(";")
            if directive.strip()
        ]

        resolver_match = getattr(request, "resolver_match", None)
        user = request.user
        is_student = getattr(user, "role", None) == "student"
        is_global_admin = (
            getattr(user, "is_superuser", False)
            or getattr(user, "role", None) == "admin"
        )
        is_pre_assessment_candidate = getattr(
            request,
            "allow_pre_assessment_interview_embed",
            False,
        )
        is_exam_interview_embed = (
            request.GET.get("embed") == "1"
            and getattr(user, "is_authenticated", False)
            and (is_student or is_global_admin)
            and getattr(resolver_match, "view_name", None)
            in {
                "assessments:exam_ai_interview_start",
                "assessments:interview_detail",
            }
        )
        is_exam_interview_embed = is_exam_interview_embed or (
            request.GET.get("embed") == "1"
            and is_pre_assessment_candidate
            and getattr(resolver_match, "view_name", None)
            in {
                "assessments:exam_ai_interview_start",
                "assessments:interview_detail",
            }
        )

        if is_exam_interview_embed:
            response["X-Frame-Options"] = "SAMEORIGIN"
            ancestor_directive = "frame-ancestors 'self'"
            has_ancestor_directive = False
            for index, directive in enumerate(directives):
                if directive.split(None, 1)[0].lower() == "frame-ancestors":
                    directives[index] = ancestor_directive
                    has_ancestor_directive = True
            if not has_ancestor_directive:
                directives.append(ancestor_directive)

        # Append safe frame and media sources if not already allowed
        if not any(
            directive.split(None, 1)[0].lower() == "frame-src"
            for directive in directives
        ):
            directives.extend([
                "frame-src 'self' https://www.youtube.com https://docs.google.com",
                "media-src 'self' blob: data: https://www.youtube.com https://docs.google.com",
                "child-src 'self' https://www.youtube.com https://docs.google.com",
            ])
        if directives:
            response["Content-Security-Policy"] = "; ".join(directives)
        return response
