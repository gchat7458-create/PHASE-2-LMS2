from django.contrib.auth import get_user_model
import json
from unittest.mock import patch

import jwt
from django.test import TestCase, override_settings
from django.urls import Resolver404, resolve, reverse
from django.utils import timezone
from django.core.files.uploadedfile import SimpleUploadedFile
from groq import RateLimitError
from httpx import Request, Response

from college.models import College, CollegeAdminProfile, Course
from exam.models import (
    Exam as LmsExam,
    ExamQuestion as LmsExamQuestion,
    ExamResult as LmsExamResult,
    ScheduledExam,
)
from material.models import Domain
from pre_assessment.models import PreAssessmentExam
from student.models import StudentProfile

from .forms import ExamAssignmentForm, InterviewAssignmentForm
from .models import (
    Exam,
    InterviewAlert,
    InterviewAssignment,
    InterviewMessage,
    InterviewSession,
    Question,
)
from .services import (
    AIServiceError,
    VOICE_COMPETENCY_DIMENSIONS,
    _complete,
    _interview_hr_question_count,
    _interview_question_slot,
    _interview_reply_messages,
    get_assigned_interview_reply,
    get_interview_reply,
    start_interview_question,
)


def _not_assessed_voice_competencies():
    return [
        {
            "id": competency_id,
            "status": "not_assessed",
            "score": None,
            "evidence": "",
            "feedback": "This answer does not provide evidence for this dimension.",
        }
        for competency_id, _, _ in VOICE_COMPETENCY_DIMENSIONS
    ]


class PrepwiseLmsIntegrationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.college = College.objects.create(name="North College")
        cls.other_college = College.objects.create(name="South College")

    def create_user(self, email, role, college=None):
        user = get_user_model().objects.create_user(
            email=email,
            password="Secure-test-password-9173",
            first_name=role.title(),
            role=role,
            mobile_number="+919876543210",
            gender="NA",
        )
        if role == "student":
            StudentProfile.objects.create(
                user=user,
                usn=email.split("@")[0][:20].upper(),
                college=college or self.college,
                semester=1,
                year=1,
            )
        return user

    def create_college_admin(self, email, college=None):
        user = self.create_user(email, "college_admin")
        CollegeAdminProfile.objects.create(
            user=user,
            college=college or self.college,
        )
        return user

    def test_interview_question_schedule_includes_hr_and_core_questions(self):
        for question_limit in range(1, 21):
            slots = [
                _interview_question_slot(question_number, question_limit)
                for question_number in range(1, question_limit + 1)
            ]
            core_count = slots.count("core")
            hr_count = slots.count("hr_fit") + slots.count("hr_behavioral")

            self.assertEqual(slots[0], "hr_fit")
            self.assertEqual(hr_count, _interview_hr_question_count(question_limit))
            if question_limit > 1:
                self.assertGreaterEqual(core_count, (question_limit + 1) // 2)
            if question_limit >= 4:
                self.assertIn("hr_behavioral", slots)
        self.assertEqual(_interview_hr_question_count(5), 2)

    @patch("assessments.services._complete")
    def test_opening_question_is_hr_role_fit_for_both_role_types(self, complete):
        roles = (
            ("Python Developer", "Build web applications with Python and Django."),
            ("Customer Support Specialist", "Resolve customer concerns and document cases."),
        )

        for role, job_description in roles:
            question = start_interview_question(
                role,
                "",
                job_description,
                "Relevant experience.",
            )
            self.assertIn(role, question)
            self.assertIn("interests", question)

            focused_question = start_interview_question(
                role,
                "",
                job_description,
                "Relevant experience.",
                interview_focus="Complete the interview.",
            )
            self.assertIn("interests", focused_question)

        complete.assert_not_called()

    def test_interview_reply_prompt_enforces_scheduled_question_categories(self):
        session = InterviewSession.objects.create(
            role="Software Engineer",
            job_description="Build reliable services and collaborate with stakeholders.",
            question_limit=6,
            interview_focus="Improve REST API response time.",
        )
        InterviewMessage.objects.create(
            session=session,
            speaker=InterviewMessage.Speaker.INTERVIEWER,
            content="Opening question.",
        )
        core_prompt = _interview_reply_messages(session)[0]["content"]
        self.assertIn("This is a role-focused slot.", core_prompt)
        self.assertIn("Do not ask about motivation, workplace or culture fit", core_prompt)
        self.assertIn("no category labels, headings", core_prompt)

        InterviewMessage.objects.create(
            session=session,
            speaker=InterviewMessage.Speaker.INTERVIEWER,
            content="Core role question.",
        )
        behavioral_prompt = _interview_reply_messages(session)[0]["content"]
        self.assertIn("This is an HR and workplace-behavior question slot.", behavioral_prompt)
        self.assertIn("Do not turn this into a technical test.", behavioral_prompt)

        InterviewMessage.objects.create(
            session=session,
            speaker=InterviewMessage.Speaker.INTERVIEWER,
            content="Scheduled HR question.",
        )
        next_core_prompt = _interview_reply_messages(session)[0]["content"]
        self.assertIn("This is a role-focused slot.", next_core_prompt)
        self.assertIn("keep the question anchored to it", next_core_prompt)
        self.assertIn("HR answer must not turn the next role-focused slot", next_core_prompt)

    @patch("assessments.services._complete")
    def test_hr_behavioral_turn_is_not_replaced_by_a_model_question(self, complete):
        session = InterviewSession.objects.create(
            role="Customer Support Specialist",
            job_description="Resolve customer concerns and work with the support team.",
            question_limit=6,
            interview_focus="Complete the interview.",
        )
        for question in ("Opening question.", "Core role question."):
            InterviewMessage.objects.create(
                session=session,
                speaker=InterviewMessage.Speaker.INTERVIEWER,
                content=question,
            )

        question = get_interview_reply(session)

        self.assertIn("worked with others", question)
        self.assertIn("outcome", question)
        complete.assert_not_called()

    @patch("assessments.services._complete")
    def test_assigned_interview_hr_turn_does_not_call_the_model(self, complete):
        session = InterviewSession.objects.create(
            role="Software Engineer",
            job_description="Build reliable services and collaborate with stakeholders.",
            question_limit=5,
            interview_focus="Complete the interview.",
        )
        for content in ("Opening question.", "Role-specific question."):
            InterviewMessage.objects.create(
                session=session,
                speaker=InterviewMessage.Speaker.INTERVIEWER,
                content=content,
            )

        question, monitor_alert = get_assigned_interview_reply(session)

        self.assertIn("worked with others", question)
        self.assertIsNone(monitor_alert)
        complete.assert_not_called()

    @override_settings(GROQ_API_KEY="test-groq-key")
    @patch("assessments.services.Groq")
    def test_groq_rate_limit_returns_a_safe_retry_delay(self, groq_client):
        response = Response(
            429,
            headers={"retry-after": "33"},
            request=Request("POST", "https://api.groq.com"),
        )
        groq_client.return_value.chat.completions.create.side_effect = RateLimitError(
            "rate limited",
            response=response,
            body={"error": {"message": "Token limit reached"}},
        )

        with self.assertRaises(AIServiceError) as raised:
            _complete([{"role": "user", "content": "Generate one question."}])

        self.assertEqual(raised.exception.retry_after_seconds, 33)
        self.assertIn("Retry in 33 seconds", str(raised.exception))
        self.assertNotIn("org_", str(raised.exception))
        groq_client.assert_called_once_with(
            api_key="test-groq-key",
            timeout=30,
            max_retries=0,
        )

    @patch("assessments.services._complete")
    def test_voice_response_evaluator_returns_rubric_evidence(self, complete):
        complete.return_value = json.dumps({
            "rationale": "The answer covers the required point.",
            "feedback": "Add a specific example.",
            "competency_profile": _not_assessed_voice_competencies(),
            "criteria": [
                {
                    "id": 0,
                    "score": 3,
                    "evidence": "The process means",
                    "feedback": "Accurate explanation.",
                },
                {
                    "id": 1,
                    "score": 2,
                    "evidence": "One limitation is cost",
                    "feedback": "One supporting point is missing.",
                },
                {
                    "id": 2,
                    "score": 3,
                    "evidence": "it works this way",
                    "feedback": "The explanation is easy to follow.",
                },
            ],
        })

        from .services import evaluate_voice_response

        evaluation = evaluate_voice_response(
            "Explain the process.",
            "Cover the main concept.\nMention a limitation.",
            "The process means it works this way. One limitation is cost.",
            "en-IN",
        )

        self.assertEqual(evaluation["score"], 90)
        self.assertEqual(evaluation["human_answer_rating"], 2.7)
        self.assertEqual(
            evaluation["matched_points"],
            ["Core accuracy", "Completeness", "Coherence & clarity"],
        )
        self.assertEqual(evaluation["missing_points"], [])
        self.assertEqual(evaluation["criteria"][0]["score"], 3)
        self.assertEqual(evaluation["criteria"][0]["weight_percent"], 40)
        self.assertEqual(
            evaluation["stt_accuracy_status"],
            "unavailable_audio_not_saved",
        )
        self.assertEqual(
            evaluation["combined_decision"],
            "skipped_stt_unavailable",
        )
        messages = complete.call_args.args[0]
        self.assertIn("Cover the main concept.", messages[1]["content"])
        self.assertIn("40", messages[1]["content"])
        self.assertEqual(complete.call_args.kwargs["temperature"], 0.1)

    @patch("assessments.services._complete")
    def test_voice_response_returns_separate_evidence_based_competencies(self, complete):
        complete.return_value = json.dumps({
            "rationale": "The answer meets the instructor criteria.",
            "feedback": "Good answer.",
            "criteria": [
                {
                    "id": index,
                    "score": 3,
                    "evidence": "compared the options",
                    "feedback": "The point is supported.",
                }
                for index in range(3)
            ],
            "competency_profile": [
                {
                    "id": "problem_solving",
                    "status": "assessed",
                    "score": 3,
                    "evidence": "compared the options",
                    "feedback": "The answer describes a specific decision process.",
                },
                *_not_assessed_voice_competencies()[1:],
            ],
        })

        from .services import evaluate_voice_response

        evaluation = evaluate_voice_response(
            "How did you decide which fix to use?",
            "Explain the decision and supporting reasons.",
            "I checked the logs and compared the options before choosing a fix.",
        )

        self.assertEqual(evaluation["score"], 100)
        self.assertEqual(
            evaluation["competency_profile"][0]["competency"],
            "Problem solving",
        )
        self.assertEqual(evaluation["competency_profile"][0]["score"], 3)
        self.assertEqual(
            evaluation["competency_profile"][0]["evidence"],
            "compared the options",
        )
        self.assertEqual(
            evaluation["competency_profile"][1]["status"],
            "not_assessed",
        )
        self.assertIsNone(evaluation["competency_profile"][1]["score"])
        self.assertIn("not a validated", evaluation["competency_profile_note"])
        prompt = complete.call_args.args[0][0]["content"]
        self.assertIn("not a validated psychometric or personality test", prompt)
        self.assertIn("Do not infer", prompt)

    @patch("assessments.services._complete")
    def test_voice_response_ignores_markdown_rubric_heading(self, complete):
        complete.return_value = json.dumps({
            "rationale": "The answer covers all five criteria.",
            "feedback": "Strong response.",
            "competency_profile": _not_assessed_voice_competencies(),
            "criteria": [
                {
                    "id": index,
                    "score": 3,
                    "evidence": "Students face anxiety",
                    "feedback": "Complete.",
                }
                for index in range(3)
            ],
        })

        from .services import evaluate_voice_response

        rubric = """### **AI Grading Criteria (0–5 each)**
1. **Identifies challenges:** Mentions multiple interview challenges.
2. **Technical preparation:** Explains how AI supports technical practice.
3. **Communication improvement:** Explains how AI improves communication.
4. **Confidence building:** Describes how practice can improve confidence.
5. **Placement opportunities:** Explains how preparation can improve placement.
"""
        evaluation = evaluate_voice_response(
            "How can AI help students prepare for interviews?",
            rubric,
            "Students face anxiety. AI provides coding practice, feedback, "
            "mock interviews, and can improve placement opportunities.",
        )

        self.assertEqual(evaluation["score"], 100)
        self.assertEqual(len(evaluation["criteria"]), 3)
        self.assertEqual(evaluation["missing_points"], [])
        self.assertEqual(
            evaluation["criteria"][0]["criterion"],
            "Core accuracy",
        )
        self.assertNotIn("AI Grading Criteria", str(evaluation["criteria"]))

    @patch("assessments.services._complete")
    def test_voice_response_accepts_overall_feedback_aliases(self, complete):
        complete.return_value = json.dumps({
            "overall_rationale": "The answer supports the criterion.",
            "overall_feedback": "Good response.",
            "competency_profile": _not_assessed_voice_competencies(),
            "criterion_scores": [
                {
                    "id": 0,
                    "score": 3,
                    "evidence": "The idea is useful",
                    "feedback": "Accurate.",
                },
                {
                    "id": 1,
                    "score": 2,
                    "evidence": "in practice",
                    "feedback": "Some detail is missing.",
                },
                {
                    "id": 2,
                    "score": 2,
                    "evidence": "The idea is useful in practice",
                    "feedback": "Clear enough.",
                },
            ],
        })

        from .services import evaluate_voice_response

        evaluation = evaluate_voice_response(
            "Explain the idea.",
            "Explain why the idea is useful.",
            "The idea is useful in practice.",
        )

        self.assertEqual(evaluation["score"], 80)
        self.assertEqual(evaluation["human_answer_rating"], 2.4)
        self.assertEqual(evaluation["feedback"], "Good response.")
        self.assertEqual(evaluation["rationale"], "The answer supports the criterion.")

    @patch("assessments.services._complete")
    def test_voice_response_retries_incomplete_criterion_list(self, complete):
        complete.side_effect = [
            json.dumps({
                "criteria": [],
                "competency_profile": _not_assessed_voice_competencies(),
                "feedback": "Incomplete.",
                "rationale": "Missing criterion results.",
            }),
            json.dumps({
                "criteria": [
                    {
                        "id": 0,
                        "score": 2,
                        "evidence": "The example works",
                        "feedback": "Partially complete.",
                    },
                    {
                        "id": 1,
                        "score": 2,
                        "evidence": "The example works",
                        "feedback": "Some detail is missing.",
                    },
                    {
                        "id": 2,
                        "score": 2,
                        "evidence": "The example works",
                        "feedback": "The meaning is clear.",
                    },
                ],
                "competency_profile": _not_assessed_voice_competencies(),
                "feedback": "One criterion is partially met.",
                "rationale": "Three of five points.",
            }),
        ]

        from .services import evaluate_voice_response

        evaluation = evaluate_voice_response(
            "Explain the example.",
            "Describes how the example works.",
            "The example works in this case.",
        )

        self.assertEqual(evaluation["score"], 67)
        self.assertEqual(complete.call_count, 2)

    @patch("assessments.services._complete")
    def test_voice_response_evaluator_rejects_invalid_scores(self, complete):
        complete.return_value = json.dumps({
            "rationale": "Bad response shape.",
            "feedback": "Invalid criterion score.",
            "competency_profile": _not_assessed_voice_competencies(),
            "criteria": [
                {
                    "id": 0,
                    "score": True,
                    "evidence": "Answer",
                    "feedback": "",
                },
                {
                    "id": 1,
                    "score": 2,
                    "evidence": "Answer",
                    "feedback": "",
                },
                {
                    "id": 2,
                    "score": 2,
                    "evidence": "Answer",
                    "feedback": "",
                },
            ],
        })

        from .services import AIServiceError, evaluate_voice_response

        with self.assertRaises(AIServiceError):
            evaluate_voice_response("Question", "Criteria", "Answer")

    @patch("assessments.services._complete")
    def test_voice_response_accepts_transcript_quote_as_evidence(self, complete):
        complete.return_value = json.dumps({
            "rationale": "The answer addresses the criterion.",
            "feedback": "Good answer.",
            "competency_profile": _not_assessed_voice_competencies(),
            "criteria": [
                {
                    "id": 0,
                    "score": 3,
                    "evidence": "A clear label helps screen readers",
                    "feedback": "Complete.",
                },
                {
                    "id": 1,
                    "score": 3,
                    "evidence": "understand the control",
                    "feedback": "Complete.",
                },
                {
                    "id": 2,
                    "score": 3,
                    "evidence": "A clear label helps screen readers understand the control",
                    "feedback": "Complete.",
                },
            ],
        })

        from .services import evaluate_voice_response

        evaluation = evaluate_voice_response(
            "What is one accessibility improvement?",
            "Explains how a label helps screen-reader users.",
            "A clear label helps screen readers understand the control.",
        )

        self.assertEqual(evaluation["score"], 100)
        self.assertEqual(
            evaluation["criteria"][0]["evidence"],
            "A clear label helps screen readers",
        )
        self.assertEqual(complete.call_count, 1)

    @patch("assessments.services._complete")
    def test_voice_response_retries_evidence_not_found_in_transcript(self, complete):
        complete.side_effect = [
            json.dumps({
                "rationale": "The answer addresses the criterion.",
                "feedback": "Good answer.",
                "competency_profile": _not_assessed_voice_competencies(),
                "criteria": [
                    {
                        "id": 0,
                        "score": 3,
                        "evidence": "The approach improves access to information",
                        "feedback": "Accurate.",
                    },
                    {
                        "id": 1,
                        "score": 3,
                        "evidence": "The approach improves access to information",
                        "feedback": "Complete.",
                    },
                    {
                        "id": 2,
                        "score": 3,
                        "evidence": "The approach improves access to information",
                        "feedback": "Clear.",
                    },
                ],
            }),
            json.dumps({
                "rationale": "The answer addresses the criterion.",
                "feedback": "Good answer.",
                "competency_profile": _not_assessed_voice_competencies(),
                "criteria": [
                    {
                        "id": 0,
                        "score": 2,
                        "evidence": "This approach helps people find information",
                        "feedback": "Partially accurate.",
                    },
                    {
                        "id": 1,
                        "score": 2,
                        "evidence": "This approach helps people find information",
                        "feedback": "More detail is needed.",
                    },
                    {
                        "id": 2,
                        "score": 2,
                        "evidence": "This approach helps people find information",
                        "feedback": "Understandable.",
                    },
                ],
            }),
        ]

        from .services import evaluate_voice_response

        evaluation = evaluate_voice_response(
            "Explain the concept.",
            "Explains how the approach improves access to information.",
            "This approach helps people find information.",
        )

        self.assertEqual(evaluation["score"], 67)
        self.assertEqual(
            evaluation["criteria"][0]["evidence"],
            "This approach helps people find information",
        )
        self.assertEqual(complete.call_count, 2)

    @patch("assessments.services._complete")
    def test_voice_response_discards_unmatched_evidence_for_inadequate_score(self, complete):
        complete.return_value = json.dumps({
            "rationale": "The answer lacks the required detail.",
            "feedback": "Add relevant detail.",
            "competency_profile": _not_assessed_voice_competencies(),
            "criteria": [
                {
                    "id": 0,
                    "score": 1,
                    "evidence": "The answer does not mention the required detail.",
                    "feedback": "The required detail is absent.",
                },
                {
                    "id": 1,
                    "score": 1,
                    "evidence": "",
                    "feedback": "The response is incomplete.",
                },
                {
                    "id": 2,
                    "score": 1,
                    "evidence": "",
                    "feedback": "The response is unclear.",
                },
            ],
        })

        from .services import evaluate_voice_response

        evaluation = evaluate_voice_response(
            "Explain the concept.",
            "Mentions the required detail.",
            "The answer explains the concept.",
        )

        self.assertEqual(evaluation["score"], 33)
        self.assertEqual(evaluation["criteria"][0]["evidence"], "")

    @patch("assessments.services._complete")
    def test_interview_overall_score_uses_weighted_role_requirements(self, complete):
        complete.return_value = json.dumps({
            "summary": "Relevant examples with some gaps.",
            "criteria": [
                {
                    "key": key,
                    "name": name,
                    "score": 3,
                    "evidence": "Candidate described a related example.",
                    "feedback": "Add more detail.",
                }
                for key, name in (
                    ("job_alignment", "Role and job alignment"),
                    ("technical_knowledge", "Role-specific knowledge"),
                    ("problem_solving", "Problem solving and judgment"),
                    ("communication", "Communication and clarity"),
                    ("evidence", "Evidence from the candidate's examples"),
                )
            ],
            "strengths": [],
            "improvements": [],
            "next_step": "Practice with a concrete example.",
            "score_rationale": "The examples partially match the role.",
            "role_requirements": [
                {
                    "requirement": "Build web applications",
                    "importance": "high",
                    "score": 4,
                    "evidence": "Candidate described a web application.",
                    "feedback": "Good alignment.",
                },
                {
                    "requirement": "Collaborate with stakeholders",
                    "importance": "medium",
                    "score": 2,
                    "evidence": "Candidate mentioned one team meeting.",
                    "feedback": "Needs more evidence.",
                },
            ],
            "overall_score": 99,
            "monitor_alert": None,
        })
        student = self.create_user("weighted-interview@example.com", "student")
        session = InterviewSession.objects.create(
            user=student,
            role="Software Engineer",
            job_description="Build web applications and collaborate with stakeholders.",
            resume_text="Web developer",
        )
        InterviewMessage.objects.create(
            session=session,
            speaker=InterviewMessage.Speaker.INTERVIEWER,
            content="How would you design a REST API?",
        )
        InterviewMessage.objects.create(
            session=session,
            speaker=InterviewMessage.Speaker.CANDIDATE,
            content="[Question skipped by candidate.]",
        )

        from .services import generate_interview_feedback

        evaluation = generate_interview_feedback(session)

        self.assertEqual(evaluation["overall_score"], 64)
        self.assertIn("high=3, medium=2, and low=1", evaluation["score_rationale"])
        self.assertNotEqual(evaluation["overall_score"], 99)
        self.assertNotIn(
            "[Question skipped by candidate.]",
            complete.call_args.args[0][1]["content"],
        )

    @patch("assessments.views.get_interview_reply")
    def test_candidate_can_skip_question_without_scoring_skip_as_answer(self, get_reply):
        student = self.create_user("skip-interview@example.com", "student")
        session = InterviewSession.objects.create(
            user=student,
            role="Engineer",
            job_description="Build software",
            resume_text="Software developer",
            question_limit=2,
        )
        InterviewMessage.objects.create(
            session=session,
            speaker=InterviewMessage.Speaker.INTERVIEWER,
            content="Describe a project.",
        )
        get_reply.return_value = "How do you test an API?"
        self.client.force_login(student)

        response = self.client.post(
            reverse("assessments:interview_detail", args=[session.pk]),
            {"action": "skip"},
        )

        self.assertRedirects(
            response,
            reverse("assessments:interview_detail", args=[session.pk]),
        )
        messages = list(session.messages.order_by("created_at", "pk"))
        self.assertEqual(messages[1].content, "[Question skipped by candidate.]")
        self.assertEqual(messages[2].content, "How do you test an API?")
        get_reply.assert_called_once_with(session)

    def test_rate_limited_interview_reply_keeps_the_candidate_answer(self):
        student = self.create_user("rate-limit@example.com", "student")
        session = InterviewSession.objects.create(
            user=student,
            role="Engineer",
            job_description="Build software",
            resume_text="Software developer",
        )
        self.client.force_login(student)

        with patch(
            "assessments.views.get_interview_reply",
            side_effect=AIServiceError(
                "The AI interviewer is temporarily rate-limited. Retry in 33 seconds.",
                retry_after_seconds=33,
            ),
        ):
            response = self.client.post(
                reverse("assessments:interview_detail", args=[session.pk]),
                {"action": "answer", "answer": "I built an API."},
            )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(
            session.messages.filter(
                speaker=InterviewMessage.Speaker.CANDIDATE,
                content="I built an API.",
            ).exists()
        )
        self.assertEqual(response.context["retry_after_seconds"], 33)
        self.assertContains(response, 'data-retry-after="33"')
        self.assertContains(response, "Retry in 33 seconds")

    def test_student_uses_existing_lms_auth_on_prepwise_home(self):
        student = self.create_user("student@example.com", "student")
        self.client.force_login(student)

        response = self.client.get(reverse("assessments:home"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "assessments/base.html")
        self.assertTemplateUsed(response, "student_base.html")
        self.assertNotContains(response, "Company exams")
        self.assertNotContains(response, "Exam attempts")
        self.assertContains(response, "AI Interview Prep")
        self.assertContains(response, "assessments/lms-theme.css")
        self.assertNotContains(response, 'target="_blank"')

    def test_admin_role_can_access_console_without_separate_login(self):
        admin = self.create_user("admin@example.com", "admin")
        exam = Exam.objects.create(company="Example Co", title="Screening")
        assignment = InterviewAssignment.objects.create(
            title="Engineer interview",
            role="Engineer",
            job_description="Build software",
        )
        self.assertFalse(admin.is_staff)
        self.client.force_login(admin)

        response = self.client.get(reverse("assessments:interview_console"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "admin_base.html")
        self.assertContains(response, "Interview assignments")
        self.assertContains(response, "Prepwise Dashboard")
        self.assertContains(response, "assessments/lms-theme.css")
        self.assertNotContains(
            response,
            reverse("assessments:exam_questions_edit", args=[exam.pk]),
        )
        self.assertNotContains(response, "Company exams")
        self.assertNotContains(response, "Create exam")
        self.assertContains(
            response,
            reverse("assessments:interview_assignment_delete", args=[assignment.pk]),
        )
        self.assertContains(response, "Delete assignment")
        self.assertContains(
            response,
            reverse("assessments:interview_live_monitor", args=[assignment.pk]),
        )
        self.assertContains(response, "Live monitor")
        self.assertNotContains(response, "Delete exam")
        self.assertNotContains(response, "Django Admin")
        self.assertNotContains(response, 'target="_blank"')

    def test_admin_assignment_form_loads_student_picker_script(self):
        admin = self.create_user("admin@example.com", "admin")
        self.client.force_login(admin)

        response = self.client.get(reverse("assessments:exam_assignment_new"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "admin_base.html")
        self.assertContains(response, "assessments/student-picker.js")
        self.assertContains(response, "Select matching")
        self.assertContains(response, "Clear selection")

    def test_interview_assignment_picker_has_search_and_bulk_selection(self):
        admin = self.create_user("admin@example.com", "admin")
        self.client.force_login(admin)

        response = self.client.get(reverse("assessments:interview_assignment_new"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'aria-label="Active students"')
        self.assertContains(response, "assessments/student-picker.js")
        self.assertContains(response, "Select matching")
        self.assertContains(response, "Clear selection")
        self.assertContains(response, "student-picker-count")

    def test_interview_room_offers_fullscreen_and_discloses_focus_monitoring(self):
        student = self.create_user("student@example.com", "student")
        assignment = InterviewAssignment.objects.create(
            title="Engineer interview",
            role="Engineer",
            job_description="Build software",
        )
        assignment.students.add(student)
        session = InterviewSession.objects.create(
            user=student,
            assignment=assignment,
            role="Engineer",
            job_description="Build software",
            resume_text="Software developer",
        )
        InterviewMessage.objects.create(
            session=session,
            speaker=InterviewMessage.Speaker.INTERVIEWER,
            content="Tell me about a project.",
        )
        self.client.force_login(student)

        response = self.client.get(
            reverse("assessments:interview_detail", args=[session.pk])
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'id="interview-fullscreen"')
        self.assertContains(response, "browsers cannot prevent tab switching")
        self.assertContains(response, "staff may see when this tab is hidden")
        self.assertContains(response, "assessments/interview_room.js")

    def test_admin_can_monitor_only_assigned_students_and_transcripts(self):
        admin = self.create_user("admin@example.com", "admin")
        student = self.create_user("student@example.com", "student")
        pending_student = self.create_user("pending@example.com", "student")
        unassigned_student = self.create_user("other@example.com", "student")
        assignment = InterviewAssignment.objects.create(
            title="Engineer interview",
            role="Engineer",
            job_description="Build software",
        )
        assignment.students.add(student, pending_student)
        session = InterviewSession.objects.create(
            user=student,
            assignment=assignment,
            role="Engineer",
            job_description="Build software",
            resume_text="Software developer",
            tab_switch_count=2,
            fullscreen_exit_count=1,
        )
        InterviewMessage.objects.create(
            session=session,
            speaker=InterviewMessage.Speaker.INTERVIEWER,
            content="Tell me about a project.",
        )
        candidate_message = InterviewMessage.objects.create(
            session=session,
            speaker=InterviewMessage.Speaker.CANDIDATE,
            content="I built a service.",
        )
        alert = InterviewAlert.objects.create(
            session=session,
            candidate_message=candidate_message,
            category=InterviewAlert.Category.FOLLOW_UP,
            message="Ask how the candidate measured the service's impact.",
        )
        self.client.force_login(admin)

        page = self.client.get(
            reverse("assessments:interview_live_monitor", args=[assignment.pk])
        )
        self.assertEqual(page.status_code, 200)
        self.assertTemplateUsed(page, "admin_base.html")
        self.assertContains(page, "Live interview dashboard")
        self.assertContains(page, "Assigned interviews require students")
        self.assertContains(page, "assessments/interview_monitor.js")

        response = self.client.get(
            reverse(
                "assessments:interview_live_monitor_data",
                args=[assignment.pk],
            )
        )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["assignment"], assignment.title)
        self.assertEqual(len(payload["participants"]), 2)
        participants_by_email = {
            participant["email"]: participant
            for participant in payload["participants"]
        }
        participant = participants_by_email[student.email]
        self.assertEqual(participant["email"], student.email)
        self.assertEqual(participant["status"], "ai_pending")
        self.assertEqual(participant["questions_asked"], 1)
        self.assertEqual(participant["answers_submitted"], 1)
        self.assertEqual(participant["tab_switch_count"], 2)
        self.assertEqual(participant["fullscreen_exit_count"], 1)
        self.assertEqual(participant["messages"][-1]["content"], "I built a service.")
        self.assertEqual(
            participant["participant_identity"],
            f"candidate-{session.pk}",
        )
        self.assertEqual(participant["alerts"][0]["message"], alert.message)
        self.assertFalse(participant["camera_sharing_consented"])
        self.assertEqual(participants_by_email[pending_student.email]["status"], "not_started")
        self.assertNotIn(unassigned_student.email, participants_by_email)

    def test_student_cannot_open_interview_live_monitor(self):
        student = self.create_user("student@example.com", "student")
        assignment = InterviewAssignment.objects.create(
            title="Engineer interview",
            role="Engineer",
            job_description="Build software",
        )
        self.client.force_login(student)

        response = self.client.get(
            reverse("assessments:interview_live_monitor", args=[assignment.pk]),
            follow=True,
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.request["PATH_INFO"], reverse("login"))
        data_response = self.client.get(
            reverse("assessments:interview_live_monitor_data", args=[assignment.pk])
        )
        self.assertEqual(data_response.status_code, 403)

    @override_settings(
        LIVEKIT_CONFIGURED=True,
        LIVEKIT_URL="ws://localhost:7880",
        LIVEKIT_API_KEY="test-livekit-key",
        LIVEKIT_API_SECRET="test-livekit-secret-with-more-than-32-characters",
    )
    def test_assigned_student_must_opt_in_for_camera_only_token(self):
        student = self.create_user("student@example.com", "student")
        assignment = InterviewAssignment.objects.create(
            title="Engineer interview",
            role="Engineer",
            job_description="Build software",
        )
        assignment.students.add(student)
        session = InterviewSession.objects.create(
            user=student,
            assignment=assignment,
            role="Engineer",
            job_description="Build software",
        )
        token_url = reverse(
            "assessments:interview_session_livekit_token",
            args=[session.pk],
        )
        self.client.force_login(student)

        missing_consent = self.client.post(token_url)
        self.assertEqual(missing_consent.status_code, 400)
        session.refresh_from_db()
        self.assertIsNone(session.camera_sharing_consented_at)

        response = self.client.post(token_url, {"consent": "share_camera"})
        self.assertEqual(response.status_code, 200)
        claims = jwt.decode(
            response.json()["token"],
            options={"verify_signature": False},
        )
        self.assertEqual(claims["video"]["room"], f"prepwise-assignment-{assignment.pk}")
        self.assertTrue(claims["video"]["canPublish"])
        self.assertFalse(claims["video"]["canSubscribe"])
        self.assertEqual(claims["video"]["canPublishSources"], ["camera"])
        self.assertFalse(claims["video"]["canPublishData"])
        self.assertEqual(claims["sub"], f"candidate-{session.pk}")
        session.refresh_from_db()
        self.assertIsNotNone(session.camera_sharing_consented_at)

    @override_settings(
        LIVEKIT_CONFIGURED=True,
        LIVEKIT_URL="ws://localhost:7880",
        LIVEKIT_API_KEY="test-livekit-key",
        LIVEKIT_API_SECRET="test-livekit-secret-with-more-than-32-characters",
    )
    def test_monitor_token_is_subscribe_only_and_college_scoped(self):
        admin = self.create_user("admin@example.com", "admin")
        assignment = InterviewAssignment.objects.create(
            title="South interview",
            role="Engineer",
            job_description="Build software",
            college=self.other_college,
        )
        url = reverse(
            "assessments:interview_monitor_livekit_token",
            args=[assignment.pk],
        )

        college_admin = self.create_college_admin("college-admin@example.com")
        self.client.force_login(college_admin)
        self.assertEqual(self.client.get(url).status_code, 404)

        self.client.force_login(admin)
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        claims = jwt.decode(
            response.json()["token"],
            options={"verify_signature": False},
        )
        self.assertEqual(claims["video"]["room"], f"prepwise-assignment-{assignment.pk}")
        self.assertFalse(claims["video"]["canPublish"])
        self.assertTrue(claims["video"]["canSubscribe"])
        self.assertFalse(claims["video"]["canPublishData"])
        self.assertTrue(response["Cache-Control"].startswith("no-store"))

    @patch("assessments.services._complete")
    def test_assigned_interviewer_returns_validated_advisory_alert(self, complete):
        student = self.create_user("student@example.com", "student")
        assignment = InterviewAssignment.objects.create(
            title="Engineer interview",
            role="Engineer",
            job_description="Build software",
        )
        session = InterviewSession.objects.create(
            user=student,
            assignment=assignment,
            role="Engineer",
            job_description="Build software",
        )
        InterviewMessage.objects.create(
            session=session,
            speaker=InterviewMessage.Speaker.INTERVIEWER,
            content="How did you measure the result?",
        )
        InterviewMessage.objects.create(
            session=session,
            speaker=InterviewMessage.Speaker.CANDIDATE,
            content="I improved it.",
        )
        complete.return_value = json.dumps(
            {
                "question": "What metric improved?",
                "monitor_alert": {
                    "category": "clarification",
                    "message": "Ask which metric improved and by how much.",
                },
            }
        )

        question, alert = get_assigned_interview_reply(session)

        self.assertEqual(question, "What metric improved?")
        self.assertEqual(alert["category"], "clarification")
        self.assertIn("which metric", alert["message"])
        self.assertIn("JSON", complete.call_args.args[0][0]["content"])

    @patch("assessments.services._complete")
    def test_assigned_interview_uses_hr_question_and_keeps_monitor_alert(self, complete):
        student = self.create_user("hr-slot-student@example.com", "student")
        assignment = InterviewAssignment.objects.create(
            title="Support interview",
            role="Customer Support Specialist",
            job_description="Resolve customer concerns and work with the support team.",
        )
        session = InterviewSession.objects.create(
            user=student,
            assignment=assignment,
            role=assignment.role,
            job_description=assignment.job_description,
            question_limit=6,
        )
        for speaker, content in (
            (InterviewMessage.Speaker.INTERVIEWER, "Opening question."),
            (InterviewMessage.Speaker.CANDIDATE, "I am interested in the role."),
            (InterviewMessage.Speaker.INTERVIEWER, "Core role question."),
            (InterviewMessage.Speaker.CANDIDATE, "I would resolve the issue."),
        ):
            InterviewMessage.objects.create(
                session=session,
                speaker=speaker,
                content=content,
            )
        complete.return_value = json.dumps(
            {
                "question": "How would you debug a service?",
                "monitor_alert": {
                    "category": "clarification",
                    "message": "Ask for a specific example.",
                },
            }
        )

        question, alert = get_assigned_interview_reply(session)

        self.assertIn("worked with others", question)
        self.assertEqual(alert["category"], "clarification")

    @patch("assessments.views.get_assigned_interview_reply")
    def test_assigned_answer_saves_monitor_alert(self, get_reply):
        student = self.create_user("student@example.com", "student")
        assignment = InterviewAssignment.objects.create(
            title="Engineer interview",
            role="Engineer",
            job_description="Build software",
        )
        assignment.students.add(student)
        session = InterviewSession.objects.create(
            user=student,
            assignment=assignment,
            role="Engineer",
            job_description="Build software",
        )
        InterviewMessage.objects.create(
            session=session,
            speaker=InterviewMessage.Speaker.INTERVIEWER,
            content="How did you measure the result?",
        )
        get_reply.return_value = (
            "What metric improved?",
            {
                "category": "clarification",
                "message": "Ask which metric improved and by how much.",
            },
        )
        self.client.force_login(student)

        response = self.client.post(
            reverse("assessments:interview_detail", args=[session.pk]),
            {"action": "answer", "answer": "I improved it."},
        )

        self.assertRedirects(
            response,
            reverse("assessments:interview_detail", args=[session.pk]),
        )
        alert = InterviewAlert.objects.get(session=session)
        self.assertEqual(
            alert.candidate_message.content,
            "I improved it.",
        )
        self.assertEqual(alert.category, InterviewAlert.Category.CLARIFICATION)
        self.assertEqual(
            alert.message,
            "Ask which metric improved and by how much.",
        )

    @patch("assessments.views.generate_interview_feedback")
    def test_final_assigned_answer_saves_monitor_alert(self, generate_feedback):
        student = self.create_user("student@example.com", "student")
        assignment = InterviewAssignment.objects.create(
            title="Engineer interview",
            role="Engineer",
            job_description="Build software",
        )
        assignment.students.add(student)
        session = InterviewSession.objects.create(
            user=student,
            assignment=assignment,
            role="Engineer",
            job_description="Build software",
            question_limit=1,
        )
        InterviewMessage.objects.create(
            session=session,
            speaker=InterviewMessage.Speaker.INTERVIEWER,
            content="How did you measure the result?",
        )
        generate_feedback.return_value = {
            "summary": "A useful practice session.",
            "criteria": [],
            "strengths": [],
            "improvements": [],
            "next_step": "Add specific evidence.",
            "overall_score": 70,
            "monitor_alert": {
                "category": "follow_up",
                "message": "Ask for a concrete measure of the result.",
            },
        }
        self.client.force_login(student)

        response = self.client.post(
            reverse("assessments:interview_detail", args=[session.pk]),
            {"action": "answer", "answer": "I improved it."},
        )

        self.assertRedirects(
            response,
            reverse("assessments:interview_detail", args=[session.pk]),
        )
        alert = InterviewAlert.objects.get(session=session)
        self.assertEqual(alert.category, InterviewAlert.Category.FOLLOW_UP)
        self.assertEqual(
            alert.candidate_message.content,
            "I improved it.",
        )
        session.refresh_from_db()
        self.assertTrue(session.is_completed)

    def test_interview_activity_events_are_owner_scoped_and_counted(self):
        student = self.create_user("student@example.com", "student")
        other_student = self.create_user("other@example.com", "student")
        session = InterviewSession.objects.create(
            user=student,
            role="Engineer",
            job_description="Build software",
            resume_text="Software developer",
        )
        other_session = InterviewSession.objects.create(
            user=other_student,
            role="Engineer",
            job_description="Build software",
            resume_text="Software developer",
        )
        self.client.force_login(student)
        activity_url = reverse(
            "assessments:interview_session_activity", args=[session.pk]
        )

        for event in (
            "tab_hidden",
            "tab_visible",
            "fullscreen_enter",
            "fullscreen_exit",
            "multi_face",
            "face_status",
        ):
            response = self.client.post(
                activity_url,
                {"event": event, "status": "multiple_faces"},
            )
            self.assertEqual(response.status_code, 200)

        session.refresh_from_db()
        other_session.refresh_from_db()
        self.assertEqual(session.tab_switch_count, 1)
        self.assertEqual(session.fullscreen_exit_count, 1)
        self.assertFalse(session.is_tab_hidden)
        self.assertFalse(session.is_fullscreen)
        self.assertEqual(session.face_violation_count, 1)
        self.assertEqual(session.face_status, "multiple_faces")
        self.assertEqual(other_session.tab_switch_count, 0)

        response = self.client.post(
            reverse("assessments:interview_session_activity", args=[other_session.pk]),
            {"event": "tab_hidden"},
        )
        self.assertEqual(response.status_code, 404)

    def test_admin_role_can_edit_question_bank_without_django_staff_flag(self):
        admin = self.create_user("admin@example.com", "admin")
        exam = Exam.objects.create(company="Example Co", title="Screening")
        self.client.force_login(admin)

        response = self.client.get(
            reverse("assessments:exam_questions_edit", args=[exam.pk])
        )

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "admin_base.html")
        self.assertContains(response, "question-edit-list")
        self.assertNotContains(response, 'target="_blank"')

    def test_student_cannot_access_admin_console(self):
        student = self.create_user("student@example.com", "student")
        self.client.force_login(student)

        response = self.client.get(reverse("assessments:interview_console"))

        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("login"), response["Location"])

    def test_question_bank_uses_existing_lms_login(self):
        exam = Exam.objects.create(company="Example Co", title="Screening")

        response = self.client.get(
            reverse("assessments:exam_questions_edit", args=[exam.pk]),
            follow=True,
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.request["PATH_INFO"], reverse("login"))

    def test_student_cannot_manage_question_bank(self):
        student = self.create_user("student@example.com", "student")
        exam = Exam.objects.create(company="Example Co", title="Screening")
        self.client.force_login(student)

        response = self.client.get(
            reverse("assessments:exam_questions_edit", args=[exam.pk]),
            follow=True,
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.request["PATH_INFO"], reverse("login"))

    def test_exam_delete_route_and_console_option_are_removed(self):
        admin = self.create_user("admin@example.com", "admin")
        exam = Exam.objects.create(company="Example Co", title="Screening")
        self.client.force_login(admin)

        response = self.client.get(reverse("assessments:interview_console"))
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "Delete exam")

        response = self.client.get(
            reverse("assessments:exam_assignment_edit", args=[exam.pk])
        )
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "Delete exam")

        with self.assertRaises(Resolver404):
            resolve(f"/prepwise/manage/exams/{exam.pk}/delete/")

    def test_admin_can_delete_assignment_and_keep_sessions_for_review(self):
        admin = self.create_user("admin@example.com", "admin")
        student = self.create_user("student@example.com", "student")
        assignment = InterviewAssignment.objects.create(
            title="Engineer interview",
            role="Engineer",
            job_description="Build software",
        )
        session = InterviewSession.objects.create(
            user=student,
            assignment=assignment,
            role="Engineer",
            job_description="Build software",
            resume_text="Software developer",
        )
        InterviewMessage.objects.create(
            session=session,
            speaker=InterviewMessage.Speaker.INTERVIEWER,
            content="Tell me about a project.",
        )
        self.client.force_login(admin)
        delete_url = reverse(
            "assessments:interview_assignment_delete", args=[assignment.pk]
        )

        confirm_response = self.client.get(delete_url)
        self.assertEqual(confirm_response.status_code, 200)
        self.assertTrue(InterviewAssignment.objects.filter(pk=assignment.pk).exists())
        self.assertContains(confirm_response, "1 existing interview session")

        unconfirmed_response = self.client.post(delete_url, {"confirm": "delete"})
        self.assertRedirects(unconfirmed_response, delete_url)
        self.assertTrue(InterviewAssignment.objects.filter(pk=assignment.pk).exists())

        response = self.client.post(
            delete_url,
            {"confirm": "delete", "confirm_understood": "yes"},
        )

        self.assertRedirects(response, reverse("assessments:interview_console"))
        self.assertFalse(InterviewAssignment.objects.filter(pk=assignment.pk).exists())
        session.refresh_from_db()
        self.assertIsNone(session.assignment)
        self.assertEqual(session.assignment_title_snapshot, "Engineer interview")

        dashboard_response = self.client.get(reverse("assessments:home"))
        self.assertContains(
            dashboard_response,
            "Engineer interview (assignment deleted)",
        )
        review_response = self.client.get(
            reverse("assessments:interview_admin_review", args=[session.pk])
        )
        self.assertEqual(review_response.status_code, 200)
        self.assertContains(review_response, "Engineer interview (assignment deleted)")

        self.client.force_login(student)
        student_response = self.client.get(
            reverse("assessments:interview_detail", args=[session.pk])
        )
        self.assertEqual(student_response.status_code, 200)
        self.assertContains(student_response, "Tell me about a project.")

    def test_student_cannot_delete_interview_assignment(self):
        student = self.create_user("student@example.com", "student")
        assignment = InterviewAssignment.objects.create(
            title="Engineer interview",
            role="Engineer",
            job_description="Build software",
        )
        self.client.force_login(student)

        response = self.client.get(
            reverse(
                "assessments:interview_assignment_delete", args=[assignment.pk]
            ),
            follow=True,
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.request["PATH_INFO"], reverse("login"))
        self.assertTrue(InterviewAssignment.objects.filter(pk=assignment.pk).exists())

    def test_admin_can_save_question_bank_from_lms_editor(self):
        admin = self.create_user("admin@example.com", "admin")
        exam = Exam.objects.create(company="Example Co", title="Screening")
        self.client.force_login(admin)
        formset_prefix = "questions"
        data = {
            f"{formset_prefix}-TOTAL_FORMS": "1",
            f"{formset_prefix}-INITIAL_FORMS": "0",
            f"{formset_prefix}-MIN_NUM_FORMS": "0",
            f"{formset_prefix}-MAX_NUM_FORMS": "1000",
            f"{formset_prefix}-0-text": "Which approach is best?",
            f"{formset_prefix}-0-option_a": "First",
            f"{formset_prefix}-0-option_b": "Second",
            f"{formset_prefix}-0-option_c": "Third",
            f"{formset_prefix}-0-option_d": "Fourth",
            f"{formset_prefix}-0-correct_option": "A",
            f"{formset_prefix}-0-explanation": "Reason",
            f"{formset_prefix}-0-order": "0",
        }

        response = self.client.post(
            reverse("assessments:exam_questions_edit", args=[exam.pk]),
            data,
        )

        self.assertRedirects(
            response,
            reverse("assessments:exam_questions_edit", args=[exam.pk]),
        )
        self.assertEqual(exam.questions.count(), 1)

    def test_assignment_forms_only_offer_active_lms_students(self):
        student = self.create_user("student@example.com", "student")
        self.create_user("trainer@example.com", "trainer")
        admin = self.create_user("admin@example.com", "admin")

        for form_class, field_name in (
            (InterviewAssignmentForm, "students"),
            (ExamAssignmentForm, "assigned_students"),
        ):
            with self.subTest(form=form_class.__name__):
                choices = form_class(
                    user=admin,
                    college_id=self.college.pk,
                ).fields[field_name].queryset
                self.assertEqual(list(choices.values_list("pk", flat=True)), [student.pk])

    def test_college_admin_dashboard_and_picker_are_tenant_scoped(self):
        admin = self.create_college_admin("college-admin@example.com")
        own_student = self.create_user("own-student@example.com", "student")
        other_student = self.create_user(
            "other-student@example.com",
            "student",
            college=self.other_college,
        )
        own_assignment = InterviewAssignment.objects.create(
            title="North interview",
            role="Engineer",
            job_description="North role",
            college=self.college,
        )
        other_assignment = InterviewAssignment.objects.create(
            title="South interview",
            role="Engineer",
            job_description="South role",
            college=self.other_college,
        )
        own_assignment.students.add(own_student)
        other_assignment.students.add(other_student)
        Exam.objects.create(
            company="North Co",
            title="North exam",
            college=self.college,
        )
        Exam.objects.create(
            company="South Co",
            title="South exam",
            college=self.other_college,
        )
        self.client.force_login(admin)

        dashboard = self.client.get(reverse("assessments:interview_console"))
        self.assertEqual(dashboard.status_code, 200)
        self.assertContains(dashboard, own_assignment.title)
        self.assertNotContains(dashboard, other_assignment.title)
        self.assertNotContains(dashboard, "Company exams")
        self.assertNotContains(dashboard, "North exam")
        self.assertNotContains(dashboard, "South exam")
        self.assertNotContains(dashboard, "Create company exam")

        form_page = self.client.get(
            reverse("assessments:interview_assignment_new")
        )
        self.assertContains(form_page, own_student.email)
        self.assertNotContains(form_page, other_student.email)

    def test_college_admin_cannot_open_another_colleges_management_pages(self):
        admin = self.create_college_admin("college-admin@example.com")
        assignment = InterviewAssignment.objects.create(
            title="South interview",
            role="Engineer",
            job_description="South role",
            college=self.other_college,
        )
        student = self.create_user(
            "south-student@example.com",
            "student",
            college=self.other_college,
        )
        session = InterviewSession.objects.create(
            user=student,
            assignment=assignment,
            college=self.other_college,
            role="Engineer",
        )
        exam = Exam.objects.create(
            company="South Co",
            title="South exam",
            college=self.other_college,
        )
        self.client.force_login(admin)

        monitor = self.client.get(
            reverse("assessments:interview_live_monitor", args=[assignment.pk])
        )
        question_bank = self.client.get(
            reverse("assessments:exam_questions_edit", args=[exam.pk])
        )
        review = self.client.get(
            reverse("assessments:interview_admin_review", args=[session.pk])
        )
        self.assertEqual(monitor.status_code, 404)
        self.assertEqual(question_bank.status_code, 404)
        self.assertEqual(review.status_code, 404)

    def test_global_admin_can_filter_dashboard_to_a_college(self):
        admin = self.create_user("admin@example.com", "admin")
        InterviewAssignment.objects.create(
            title="North interview",
            role="Engineer",
            job_description="North role",
            college=self.college,
        )
        InterviewAssignment.objects.create(
            title="South interview",
            role="Engineer",
            job_description="South role",
            college=self.other_college,
        )
        self.client.force_login(admin)

        response = self.client.get(
            reverse("assessments:interview_console"),
            {"college": self.college.pk},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "North interview")
        self.assertNotContains(response, "South interview")

    def test_global_admin_can_create_an_assignment_for_a_selected_college(self):
        admin = self.create_user("admin@example.com", "admin")
        student = self.create_user("student@example.com", "student")
        self.client.force_login(admin)

        response = self.client.post(
            reverse("assessments:interview_assignment_new"),
            {
                "title": "North screening",
                "role": "Engineer",
                "job_description": "Build software",
                "college": str(self.college.pk),
                "question_limit": "5",
                "students": [str(student.pk)],
                "is_active": "True",
            },
        )

        assignment = InterviewAssignment.objects.get(title="North screening")
        self.assertRedirects(
            response,
            f"{reverse('assessments:interview_console')}?college={self.college.pk}",
        )
        self.assertEqual(assignment.college, self.college)
        self.assertEqual(list(assignment.students.all()), [student])
        self.assertTrue(assignment.is_active)

    def test_student_dashboard_shows_interviews_without_company_exams(self):
        student = self.create_user("student@example.com", "student")
        own_assignment = InterviewAssignment.objects.create(
            title="North interview",
            role="Engineer",
            job_description="North role",
            college=self.college,
        )
        other_assignment = InterviewAssignment.objects.create(
            title="South interview",
            role="Engineer",
            job_description="South role",
            college=self.other_college,
        )
        own_assignment.students.add(student)
        other_assignment.students.add(student)
        own_exam = Exam.objects.create(
            company="North Co",
            title="North exam",
            college=self.college,
        )
        other_exam = Exam.objects.create(
            company="South Co",
            title="South exam",
            college=self.other_college,
        )
        self.client.force_login(student)

        dashboard = self.client.get(reverse("assessments:home"))
        self.assertContains(dashboard, own_assignment.title)
        self.assertNotContains(dashboard, other_assignment.title)
        self.assertNotContains(dashboard, own_exam.title)
        self.assertNotContains(dashboard, other_exam.title)
        self.assertEqual(
            self.client.get(
                reverse("assessments:assigned_interview_start", args=[other_assignment.pk])
            ).status_code,
            404,
        )
        self.assertEqual(
            self.client.get(reverse("assessments:exam_detail", args=[other_exam.pk])).status_code,
            404,
        )

    def test_college_admin_cannot_assign_another_colleges_student(self):
        admin = self.create_college_admin("college-admin@example.com")
        other_student = self.create_user(
            "other-student@example.com",
            "student",
            college=self.other_college,
        )
        self.client.force_login(admin)

        response = self.client.post(
            reverse("assessments:interview_assignment_new"),
            {
                "title": "Cross-college interview",
                "role": "Engineer",
                "job_description": "Build software",
                "college": str(self.other_college.pk),
                "question_limit": "5",
                "students": [str(other_student.pk)],
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(
            InterviewAssignment.objects.filter(
                title="Cross-college interview"
            ).exists()
        )

    def test_student_cannot_start_an_exam_assigned_to_another_student(self):
        first_student = self.create_user("first@example.com", "student")
        second_student = self.create_user("second@example.com", "student")
        exam = Exam.objects.create(
            company="Example Co",
            title="Restricted exam",
            access_mode=Exam.AccessMode.SELECTED_STUDENTS,
        )
        exam.assigned_students.add(first_student)
        Question.objects.create(
            exam=exam,
            text="Question",
            option_a="A",
            option_b="B",
            option_c="C",
            option_d="D",
            correct_option="A",
        )
        self.client.force_login(second_student)

        response = self.client.get(reverse("assessments:exam_detail", args=[exam.pk]))

        self.assertEqual(response.status_code, 404)

    def test_student_cannot_view_another_students_interview(self):
        first_student = self.create_user("first@example.com", "student")
        second_student = self.create_user("second@example.com", "student")
        session = InterviewSession.objects.create(
            user=first_student,
            role="Engineer",
            job_description="Build software",
            resume_text="Software developer",
        )
        self.client.force_login(second_student)

        response = self.client.get(
            reverse("assessments:interview_detail", args=[session.pk])
        )

        self.assertEqual(response.status_code, 404)

    def test_admin_cannot_review_a_mock_interview_as_assigned_history(self):
        admin = self.create_user("admin@example.com", "admin")
        student = self.create_user("student@example.com", "student")
        session = InterviewSession.objects.create(
            user=student,
            role="Engineer",
            job_description="Build software",
            resume_text="Software developer",
        )
        self.client.force_login(admin)

        response = self.client.get(
            reverse("assessments:interview_admin_review", args=[session.pk])
        )

        self.assertEqual(response.status_code, 404)

    def test_superuser_can_manage_exam_question_bank_in_django_admin(self):
        admin = get_user_model().objects.create_superuser(
            email="superuser@example.com",
            password="Secure-test-password-9173",
            first_name="Admin",
            mobile_number="+919876543210",
            gender="NA",
        )
        exam = Exam.objects.create(company="Example Co", title="Screening")
        self.client.force_login(admin)

        response = self.client.get(
            reverse("admin:assessments_exam_change", args=[exam.pk])
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Questions")

    def test_admin_assessment_api_creates_and_deletes_ai_interview(self):
        admin = self.create_user("admin@example.com", "admin")
        student = self.create_user("student@example.com", "student", self.college)
        self.client.force_login(admin)

        create_response = self.client.post(
            reverse("admin_ai_interviews_api"),
            data=json.dumps({
                "title": "Operations interview",
                "role": "Operations Executive",
                "job_description": "Coordinate operations and explain decisions.",
                "college_id": str(self.college.pk),
                "question_limit": 6,
                "student_ids": [str(student.pk)],
            }),
            content_type="application/json",
        )
        self.assertEqual(create_response.status_code, 200)
        assignment = InterviewAssignment.objects.get(title="Operations interview")
        self.assertEqual(assignment.college, self.college)
        self.assertEqual(list(assignment.students.all()), [student])

        delete_response = self.client.delete(
            reverse("admin_ai_interview_detail_api", args=[assignment.pk]),
        )
        self.assertEqual(delete_response.status_code, 200)
        self.assertFalse(
            InterviewAssignment.objects.filter(pk=assignment.pk).exists()
        )

    @patch("assessments.views.start_interview_question")
    def test_assigned_interview_accepts_uploaded_resume(self, opening_question):
        opening_question.return_value = "Tell me about a recent project."
        student = self.create_user("resume-student@example.com", "student", self.college)
        assignment = InterviewAssignment.objects.create(
            title="Python interview",
            role="Python Developer",
            job_description="Build Python applications",
            college=self.college,
            question_limit=5,
        )
        assignment.students.add(student)
        self.client.force_login(student)

        response = self.client.post(
            reverse("assessments:assigned_interview_start", args=[assignment.pk]),
            {
                "resume_file": SimpleUploadedFile(
                    "resume.txt",
                    b"Python developer with Django experience.",
                    content_type="text/plain",
                ),
                "experience": "Two years",
                "camera_consent": "yes",
            },
        )

        session = InterviewSession.objects.get(user=student, assignment=assignment)
        self.assertEqual(session.resume_text, "Python developer with Django experience.")
        self.assertIsNotNone(session.camera_sharing_consented_at)
        self.assertRedirects(
            response,
            reverse("assessments:interview_detail", args=[session.pk]),
        )

    @patch("assessments.views.start_interview_question")
    def test_exam_ai_interview_starts_from_active_selected_question(self, opening_question):
        opening_question.return_value = "Tell me about a project."
        student = self.create_user("exam-interview@example.com", "student", self.college)
        course = Course.objects.create(name="Interview CSE")
        domain = Domain.objects.create(domain_name="Interview Technical")
        exam = LmsExam.objects.create(
            title="Technical screening",
            passing_marks=5,
            max_marks=10,
            domain=domain,
            duration_minutes=60,
        )
        question = LmsExamQuestion.objects.create(
            exam=exam,
            question_text="Complete the interview.",
            type="AI_INTERVIEW",
            marks=10,
            ai_interview_role="Software Engineer",
            ai_interview_job_description="Build reliable web applications.",
            ai_interview_question_limit=5,
        )
        scheduled_exam = ScheduledExam.objects.create(
            exam=exam,
            college=self.college,
            course=course,
            semester=1,
            year=1,
            start_datetime=timezone.now() - timezone.timedelta(minutes=1),
            end_datetime=timezone.now() + timezone.timedelta(hours=1),
            status="started",
        )
        student_profile = StudentProfile.objects.get(user=student, is_current=True)
        student_profile.course = course
        student_profile.save(update_fields=["course"])
        LmsExamResult.objects.create(
            student=student_profile,
            exam=exam,
            scheduled_exam=scheduled_exam,
            exam_title=exam.title,
            total_marks=10,
            marks_obtained=0,
            question_wise_breakdown=[],
            submission_status="active",
            selected_question_ids=[question.pk],
        )
        self.client.force_login(student)

        start_url = reverse(
            "assessments:exam_ai_interview_start",
            args=[scheduled_exam.pk, question.pk],
        )
        regular_start_page = self.client.get(start_url)
        self.assertEqual(regular_start_page["X-Frame-Options"], "DENY")

        start_page = self.client.get(f"{start_url}?embed=1")
        self.assertEqual(start_page.status_code, 200)
        self.assertEqual(start_page["X-Frame-Options"], "SAMEORIGIN")
        self.assertIn(
            "frame-ancestors 'self'",
            start_page["Content-Security-Policy"],
        )
        self.assertNotIn(
            "frame-ancestors 'none'",
            start_page["Content-Security-Policy"],
        )
        self.assertContains(start_page, 'class="interview-embed-body"')
        self.assertContains(start_page, "interview-setup-page")
        self.assertContains(start_page, "data-exam-ai-interview-file-picker")
        self.assertContains(start_page, 'rows="4"')
        self.assertContains(start_page, "interview_setup.js")
        self.assertContains(start_page, "Build my interview")
        self.assertContains(start_page, "2 HR &amp; behavioral")
        self.assertContains(start_page, "3 role-focused")

        response = self.client.post(
            f"{start_url}?embed=1",
            {"resume_text": "Software engineer with Django experience."},
        )

        session = InterviewSession.objects.get(
            user=student,
            scheduled_exam=scheduled_exam,
            exam_question=question,
        )
        self.assertEqual(session.role, "Software Engineer")
        self.assertEqual(session.interview_focus, "Complete the interview.")
        self.assertEqual(session.question_limit, 5)
        self.assertIsNone(session.camera_sharing_consented_at)
        detail_url = reverse("assessments:interview_detail", args=[session.pk])
        self.assertRedirects(
            response,
            f"{detail_url}?embed=1",
        )
        regular_detail = self.client.get(detail_url)
        self.assertEqual(regular_detail["X-Frame-Options"], "DENY")

        embedded_detail = self.client.get(f"{detail_url}?embed=1")
        self.assertEqual(embedded_detail["X-Frame-Options"], "SAMEORIGIN")
        self.assertIn(
            "frame-ancestors 'self'",
            embedded_detail["Content-Security-Policy"],
        )
        self.assertContains(embedded_detail, 'data-embedded-exam="true"')
        self.assertContains(embedded_detail, "data-return-to-exam")
        self.assertContains(embedded_detail, 'class="interview-console"')
        self.assertContains(embedded_detail, 'id="interview-word-count"')
        self.assertContains(embedded_detail, "Submit &amp; Next")
        self.assertContains(embedded_detail, 'id="current-question"')
        self.assertContains(embedded_detail, 'id="candidate-video"')
        self.assertContains(embedded_detail, 'id="camera-toggle"')
        self.assertNotContains(embedded_detail, 'class="interview-console-actions"')
        self.assertContains(embedded_detail, 'id="interview-pace-signal"')
        self.assertContains(embedded_detail, 'id="interview-filler-signal"')
        self.assertContains(embedded_detail, 'id="interview-camera-signal"')
        self.assertContains(embedded_detail, "LIVE SIGNALS")
        self.assertContains(embedded_detail, "Confidence, eye contact, emotion")
        self.assertContains(embedded_detail, "Pause interview")
        self.assertContains(embedded_detail, "Turn on camera")
        self.assertContains(
            embedded_detail,
            "Camera is optional. Video remains on this device and is not uploaded.",
        )
        self.assertNotContains(embedded_detail, 'class="studio-sidebar"')

        with patch(
            "assessments.views.get_interview_reply",
            return_value="What was the result?",
        ):
            answer_response = self.client.post(
                f"{detail_url}?embed=1",
                {"action": "answer", "answer": "I built a reliable service."},
            )
        self.assertRedirects(answer_response, f"{detail_url}?embed=1")

        opening_question.assert_called_once_with(
            "Software Engineer",
            "",
            "Build reliable web applications.",
            "Software engineer with Django experience.",
            interview_focus="Complete the interview.",
        )
        session.completed_at = timezone.now()
        session.evaluation_score = 80
        session.evaluation = {
            "summary": "**A clear summary**\n\n# Details",
            "criteria": [
                {
                    "name": "**Communication**",
                    "score": 4,
                    "evidence": "**Clear evidence**",
                    "feedback": "Use `specific` examples.",
                },
            ],
            "score_rationale": "**Relevant answers** supported the score.",
            "strengths": ["**Clear communication**"],
            "improvements": ["Add concrete results."],
            "next_step": "Practice **API design**.",
        }
        session.save(
            update_fields=["completed_at", "evaluation_score", "evaluation"]
        )
        completed_response = self.client.get(
            f"{detail_url}?embed=1"
        )
        self.assertContains(
            completed_response,
            'class="studio-complete interview-report-page"',
        )
        self.assertContains(completed_response, "INTERVIEW FEEDBACK REPORT")
        self.assertContains(completed_response, "Return to exam")
        self.assertContains(completed_response, 'data-completed="true"')
        self.assertContains(completed_response, 'data-evaluation-score="80"')
        self.assertContains(completed_response, "A clear summary")
        self.assertContains(completed_response, "Clear evidence")
        self.assertContains(completed_response, "Practice API design.")
        self.assertNotContains(completed_response, "**")
        self.assertNotContains(completed_response, "# Details")
        self.assertNotContains(completed_response, "voice_interview.js")

        LmsExamResult.objects.filter(
            student=student_profile,
            scheduled_exam=scheduled_exam,
        ).update(submission_status="submitted")
        review_response = self.client.get(f"{start_url}?embed=1")
        self.assertEqual(review_response["X-Frame-Options"], "SAMEORIGIN")
        self.assertRedirects(review_response, f"{detail_url}?embed=1")
        review_page = self.client.get(f"{detail_url}?embed=1")
        self.assertEqual(review_page["X-Frame-Options"], "SAMEORIGIN")
        self.assertIn(
            "frame-ancestors 'self'",
            review_page["Content-Security-Policy"],
        )
        self.assertContains(
            review_page,
            'class="studio-complete interview-report-page"',
        )

        standalone_report = self.client.get(detail_url)
        self.assertContains(
            standalone_report,
            'class="studio-complete interview-report-page"',
        )
        self.assertContains(standalone_report, "INTERVIEW FEEDBACK REPORT")
        self.assertNotContains(standalone_report, "exam-interview-layout")

    @patch("assessments.views.start_interview_question")
    def test_global_admin_can_preview_exam_interview_without_student_attempt(
        self, opening_question
    ):
        opening_question.return_value = "Tell me about a project."
        admin = self.create_user("admin-preview@example.com", "admin")
        course = Course.objects.create(name="Admin preview CSE")
        domain = Domain.objects.create(domain_name="Admin preview Technical")
        exam = LmsExam.objects.create(
            title="Admin preview screening",
            passing_marks=5,
            max_marks=10,
            domain=domain,
            duration_minutes=60,
        )
        question = LmsExamQuestion.objects.create(
            exam=exam,
            question_text="Complete the interview.",
            type="AI_INTERVIEW",
            marks=10,
            ai_interview_role="Software Engineer",
            ai_interview_job_description="Build reliable web applications.",
            ai_interview_question_limit=2,
        )
        scheduled_exam = ScheduledExam.objects.create(
            exam=exam,
            college=self.college,
            course=course,
            semester=1,
            year=1,
            start_datetime=timezone.now() - timezone.timedelta(minutes=1),
            end_datetime=timezone.now() + timezone.timedelta(hours=1),
            status="started",
        )
        self.client.force_login(admin)
        start_url = reverse(
            "assessments:exam_ai_interview_start",
            args=[scheduled_exam.pk, question.pk],
        )

        start_page = self.client.get(f"{start_url}?embed=1")
        self.assertEqual(start_page.status_code, 200)
        self.assertEqual(start_page["X-Frame-Options"], "SAMEORIGIN")
        self.assertContains(start_page, "Admin preview:")
        self.assertContains(start_page, "Start interview preview")

        response = self.client.post(
            f"{start_url}?embed=1",
            {"resume_text": "Software engineer with Django experience."},
        )
        session = InterviewSession.objects.get(
            user=admin,
            scheduled_exam=scheduled_exam,
            exam_question=question,
        )
        detail_url = reverse("assessments:interview_detail", args=[session.pk])
        self.assertRedirects(response, f"{detail_url}?embed=1")
        detail_page = self.client.get(f"{detail_url}?embed=1")
        self.assertEqual(detail_page["X-Frame-Options"], "SAMEORIGIN")
        self.assertContains(detail_page, "Admin preview:")
        self.assertFalse(LmsExamResult.objects.filter(scheduled_exam=scheduled_exam).exists())

        college_admin = self.create_college_admin(
            "college-admin-preview@example.com"
        )
        self.client.force_login(college_admin)
        denied_response = self.client.get(f"{start_url}?embed=1")
        self.assertRedirects(denied_response, reverse("assessments:home"))

    def test_exam_ai_interview_rejects_question_without_active_attempt(self):
        student = self.create_user("no-attempt@example.com", "student", self.college)
        course = Course.objects.create(name="No attempt CSE")
        domain = Domain.objects.create(domain_name="No attempt Technical")
        exam = LmsExam.objects.create(
            title="Technical screening",
            passing_marks=5,
            max_marks=10,
            domain=domain,
            duration_minutes=60,
        )
        question = LmsExamQuestion.objects.create(
            exam=exam,
            question_text="Complete the interview.",
            type="AI_INTERVIEW",
            marks=10,
            ai_interview_role="Software Engineer",
            ai_interview_job_description="Build reliable web applications.",
            ai_interview_question_limit=2,
        )
        scheduled_exam = ScheduledExam.objects.create(
            exam=exam,
            college=self.college,
            course=course,
            semester=1,
            year=1,
            start_datetime=timezone.now() - timezone.timedelta(minutes=1),
            end_datetime=timezone.now() + timezone.timedelta(hours=1),
            status="started",
        )
        student_profile = StudentProfile.objects.get(user=student, is_current=True)
        student_profile.course = course
        student_profile.save(update_fields=["course"])
        self.client.force_login(student)

        response = self.client.get(
            reverse(
                "assessments:exam_ai_interview_start",
                args=[scheduled_exam.pk, question.pk],
            )
        )

        self.assertRedirects(response, reverse("student_exam_page"))
        self.assertFalse(
            InterviewSession.objects.filter(
                user=student,
                scheduled_exam=scheduled_exam,
            ).exists()
        )

    @patch("assessments.views.start_interview_question")
    def test_global_admin_can_preview_pre_assessment_interview(
        self, opening_question
    ):
        opening_question.return_value = "Tell me about a project."
        admin = self.create_user("admin-preassessment-preview@example.com", "admin")
        domain = Domain.objects.create(domain_name="Pre-assessment preview")
        exam = LmsExam.objects.create(
            title="Pre-assessment interview preview",
            passing_marks=5,
            max_marks=10,
            domain=domain,
            duration_minutes=60,
        )
        pre_assessment = PreAssessmentExam.objects.create(
            exam=exam,
            code="ADMINPREVIEW",
        )
        question = LmsExamQuestion.objects.create(
            exam=exam,
            question_text="Complete the interview.",
            type="AI_INTERVIEW",
            marks=10,
            ai_interview_role="Software Engineer",
            ai_interview_job_description="Build reliable web applications.",
            ai_interview_question_limit=2,
        )
        self.client.force_login(admin)
        start_url = reverse(
            "assessments:exam_ai_interview_start",
            args=[pre_assessment.pk, question.pk],
        )

        start_page = self.client.get(f"{start_url}?embed=1")
        self.assertEqual(start_page.status_code, 200)
        self.assertEqual(start_page["X-Frame-Options"], "SAMEORIGIN")
        self.assertContains(start_page, "Admin preview:")

        response = self.client.post(
            f"{start_url}?embed=1",
            {"resume_text": "Software engineer with Django experience."},
        )
        session = InterviewSession.objects.get(
            user=admin,
            pre_assessment=pre_assessment,
            exam_question=question,
        )
        detail_url = reverse("assessments:interview_detail", args=[session.pk])
        self.assertRedirects(response, f"{detail_url}?embed=1")

        detail_page = self.client.get(f"{detail_url}?embed=1")
        self.assertEqual(detail_page["X-Frame-Options"], "SAMEORIGIN")
        self.assertContains(
            detail_page,
            f'data-scheduled-exam-id="{pre_assessment.pk}"',
        )
        self.assertContains(detail_page, "Admin preview:")
        self.assertFalse(
            LmsExamResult.objects.filter(pre_assessment=pre_assessment).exists()
        )

    def create_pre_assessment_interview_attempt(self, code):
        domain = Domain.objects.create(domain_name=f"{code} domain")
        exam = LmsExam.objects.create(
            title=f"{code} interview exam",
            passing_marks=5,
            max_marks=10,
            domain=domain,
            duration_minutes=60,
        )
        pre_assessment = PreAssessmentExam.objects.create(
            exam=exam,
            code=code,
        )
        question = LmsExamQuestion.objects.create(
            exam=exam,
            question_text="Complete the interview.",
            type="AI_INTERVIEW",
            marks=10,
            ai_interview_role="Software Engineer",
            ai_interview_job_description="Build reliable web applications.",
            ai_interview_question_limit=1,
        )
        candidate = {
            "name": "Pre-assessment candidate",
            "email": f"{code.lower()}@example.com",
            "usn": code,
            "phone": "",
            "code": code,
        }
        client_session = self.client.session
        client_session["pre_assessment_candidate"] = candidate
        client_session.save()
        questions_response = self.client.get(
            reverse("pre_assessment_get_questions_api", args=[code])
        )
        self.assertEqual(questions_response.status_code, 200)
        result = LmsExamResult.objects.get(pre_assessment=pre_assessment)
        return pre_assessment, question, result

    @patch("assessments.views.start_interview_question")
    def test_candidate_attempt_takes_precedence_over_admin_preview(
        self,
        opening_question,
    ):
        pre_assessment, question, result = self.create_pre_assessment_interview_attempt(
            "ADMINCANDIDATE"
        )
        admin = self.create_user("candidate-admin@example.com", "admin")
        preview_session = InterviewSession.objects.create(
            user=admin,
            pre_assessment=pre_assessment,
            exam_question=question,
            role=question.ai_interview_role,
            question_limit=1,
        )
        InterviewMessage.objects.create(
            session=preview_session,
            speaker=InterviewMessage.Speaker.INTERVIEWER,
            content="Tell me about a project.",
        )
        self.client.force_login(admin)

        detail_url = reverse(
            "assessments:interview_detail",
            args=[preview_session.pk],
        )
        detail_page = self.client.get(f"{detail_url}?embed=1")
        preview_session.refresh_from_db()
        self.assertEqual(detail_page.status_code, 200)
        self.assertEqual(detail_page["X-Frame-Options"], "SAMEORIGIN")
        self.assertNotContains(detail_page, "Admin preview:")
        self.assertIsNone(preview_session.user_id)
        self.assertEqual(
            preview_session.pre_assessment_result_id,
            result.pk,
        )

        response = self.client.get(
            reverse(
                "assessments:exam_ai_interview_start",
                args=[pre_assessment.pk, question.pk],
            )
            + "?embed=1"
        )
        self.assertRedirects(response, f"{detail_url}?embed=1")

        opening_question.assert_not_called()

    @patch("assessments.views.start_interview_question", return_value="Tell me about a project.")
    @patch("assessments.views.generate_interview_feedback")
    def test_pre_assessment_candidate_can_complete_interview_and_submit_exam(
        self,
        generate_feedback,
        opening_question,
    ):
        pre_assessment, question, result = self.create_pre_assessment_interview_attempt(
            "CANDINTERVIEW"
        )
        start_url = reverse(
            "assessments:exam_ai_interview_start",
            args=[pre_assessment.pk, question.pk],
        )
        start_page = self.client.get(f"{start_url}?embed=1")
        self.assertEqual(start_page.status_code, 200)
        self.assertEqual(start_page["X-Frame-Options"], "SAMEORIGIN")
        csp_directives = [
            directive.strip()
            for directive in start_page["Content-Security-Policy"].split(";")
        ]
        self.assertIn("frame-ancestors 'self'", csp_directives)
        self.assertTrue(any(item.startswith("frame-src ") for item in csp_directives))

        start_response = self.client.post(f"{start_url}?embed=1", {})
        session = InterviewSession.objects.get(
            user=None,
            pre_assessment=pre_assessment,
            pre_assessment_result=result,
            exam_question=question,
        )
        detail_url = reverse("assessments:interview_detail", args=[session.pk])
        self.assertRedirects(start_response, f"{detail_url}?embed=1")

        generate_feedback.return_value = {
            "summary": "The candidate gave a clear answer.",
            "criteria": [],
            "strengths": [],
            "improvements": [],
            "next_step": "Continue practicing.",
            "score_rationale": "The answer demonstrated the required skills.",
            "role_requirements": [],
            "monitor_alert": None,
            "overall_score": 80,
        }
        answer_response = self.client.post(
            f"{detail_url}?embed=1",
            {"action": "answer", "answer": "I built and deployed a Django application."},
        )
        self.assertRedirects(answer_response, f"{detail_url}?embed=1")
        session.refresh_from_db()
        self.assertTrue(session.is_completed)
        self.assertEqual(session.evaluation_score, 80)

        questions_response = self.client.get(
            reverse(
                "pre_assessment_get_questions_api",
                args=[pre_assessment.code],
            )
        )
        interview_question = next(
            item
            for item in questions_response.json()["questions"]
            if item["id"] == question.pk
        )
        self.assertTrue(interview_question["ai_interview_completed"])
        self.assertEqual(interview_question["ai_interview_score"], 80)

        submit_response = self.client.post(
            reverse("pre_assessment_submit_api", args=[pre_assessment.code]),
            data=json.dumps({"answers": []}),
            content_type="application/json",
        )
        self.assertEqual(submit_response.status_code, 200)
        result.refresh_from_db()
        self.assertEqual(result.submission_status, "submitted")
        self.assertEqual(result.total_marks, 10)
        self.assertEqual(result.marks_obtained, 8)
        self.assertEqual(result.question_wise_breakdown[0]["interview_score"], 80)
        opening_question.assert_called_once()
        generate_feedback.assert_called_once_with(session)

    @patch("assessments.views.start_interview_question", return_value="Tell me about a project.")
    @patch("assessments.views.generate_interview_feedback")
    def test_pre_assessment_candidate_can_end_empty_interview_and_submit(
        self,
        generate_feedback,
        opening_question,
    ):
        pre_assessment, question, result = self.create_pre_assessment_interview_attempt(
            "EMPTYINTERVIEW"
        )
        start_url = reverse(
            "assessments:exam_ai_interview_start",
            args=[pre_assessment.pk, question.pk],
        )
        start_response = self.client.post(f"{start_url}?embed=1", {})
        session = InterviewSession.objects.get(
            user=None,
            pre_assessment_result=result,
            exam_question=question,
        )
        detail_url = reverse("assessments:interview_detail", args=[session.pk])
        self.assertRedirects(start_response, f"{detail_url}?embed=1")

        finish_response = self.client.post(
            f"{detail_url}?embed=1",
            {"action": "finish"},
        )
        self.assertRedirects(finish_response, f"{detail_url}?embed=1")
        session.refresh_from_db()
        self.assertTrue(session.is_completed)
        self.assertEqual(session.evaluation_score, 0)
        generate_feedback.assert_not_called()

        submit_response = self.client.post(
            reverse("pre_assessment_submit_api", args=[pre_assessment.code]),
            data=json.dumps({"answers": []}),
            content_type="application/json",
        )
        self.assertEqual(submit_response.status_code, 200)
        result.refresh_from_db()
        self.assertEqual(result.submission_status, "submitted")
        self.assertEqual(result.marks_obtained, 0)
        self.assertEqual(result.question_wise_breakdown[0]["interview_score"], 0)
        opening_question.assert_called_once()

    def test_assigned_interviews_are_separate_from_student_exam_page(self):
        student = self.create_user("exam-page@example.com", "student", self.college)
        assignment = InterviewAssignment.objects.create(
            title="Python coding interview",
            role="Python Developer",
            job_description=(
                "# **Job Description: Python Developer**\n\n"
                "**Department:** Software Engineering"
            ),
            college=self.college,
            question_limit=6,
        )
        assignment.students.add(student)
        self.client.force_login(student)

        response = self.client.get(reverse("student_exam_page"))

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "Assigned AI Interviews")
        self.assertNotContains(response, "Python coding interview")

        interviews_response = self.client.get(
            reverse("student_interviews_page")
        )
        self.assertEqual(interviews_response.status_code, 200)
        self.assertContains(interviews_response, "My Interviews")
        self.assertContains(interviews_response, "Python coding interview")
        self.assertContains(interviews_response, "Job Description: Python Developer")
        self.assertNotContains(interviews_response, "**")
        self.assertContains(interviews_response, "Start interview")

    def test_empty_my_interviews_page_has_a_clear_empty_state(self):
        student = self.create_user("exam-page-empty@example.com", "student", self.college)
        self.client.force_login(student)

        exam_response = self.client.get(reverse("student_exam_page"))
        interviews_response = self.client.get(
            reverse("student_interviews_page")
        )

        self.assertEqual(exam_response.status_code, 200)
        self.assertNotContains(exam_response, "Assigned AI Interviews")
        self.assertEqual(interviews_response.status_code, 200)
        self.assertContains(interviews_response, "No interviews assigned yet")

    def test_lms_login_remains_the_only_prepwise_login(self):
        response = self.client.get(reverse("login"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(reverse("assessments:home"), "/prepwise/")
