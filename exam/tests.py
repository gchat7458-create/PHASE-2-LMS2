import json
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from datetime import timedelta

from college.models import College, Course
from material.models import Domain
from student.models import StudentProfile
from assessments.models import InterviewMessage, InterviewSession
from .forms import ExamQuestionForm
from .models import Exam, ExamQuestion, ExamResult, ScheduledExam


class ScheduleExamBulkSchedulingTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            email='trainer@example.com',
            password='secret123',
            first_name='Test',
            last_name='Trainer',
            role='trainer',
            mobile_number='+919999999999',
            gender='Male',
        )
        self.domain = Domain.objects.create(domain_name='Technical')
        self.exam = Exam.objects.create(
            title='Sample Exam',
            passing_marks=30,
            max_marks=100,
            domain=self.domain,
            duration_minutes=60,
            created_by=self.user,
        )
        self.college_1 = College.objects.create(name='College One')
        self.college_2 = College.objects.create(name='College Two')
        self.course_1 = Course.objects.create(name='CSE')
        self.course_2 = Course.objects.create(name='ECE')

    def test_bulk_schedule_exam_creates_one_schedule_per_combination(self):
        self.client.force_login(self.user)
        start_datetime = timezone.localtime(timezone.now() + timedelta(days=30)).replace(
            second=0,
            microsecond=0,
        )
        end_datetime = start_datetime + timedelta(hours=2)
        payload = {
            'college': [str(self.college_1.id), str(self.college_2.id)],
            'course': [str(self.course_1.id), str(self.course_2.id)],
            'semester': [1, 2],
            'year': [1, 2],
            'section': ['A', 'B'],
            'start_datetime': start_datetime.strftime('%Y-%m-%dT%H:%M'),
            'end_datetime': end_datetime.strftime('%Y-%m-%dT%H:%M'),
            'status': 'pending',
            'allowed_tab_switches': 3,
            'result_released': True,
            'require_attendance': True,
            'live_exam_monitor': False,
        }

        url = reverse('admin_schedule_exam', kwargs={'exam_id': self.exam.id})
        response = self.client.post(
            url,
            data=payload,
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data['status'], 'success')
        self.assertEqual(ScheduledExam.objects.count(), 16)

        schedule = ScheduledExam.objects.order_by('college__name', 'course__name', 'semester', 'year').first()
        self.assertEqual(schedule.section, 'A,B')
        self.assertTrue(schedule.result_released)
        self.assertTrue(schedule.require_attendance)
        self.assertFalse(schedule.live_exam_monitor)


class ExamInterviewScoringTests(TestCase):
    def setUp(self):
        self.student_user = get_user_model().objects.create_user(
            email="interview-student@example.com",
            password="secret123",
            first_name="Test",
            role="student",
            mobile_number="+919999999998",
            gender="Female",
        )
        self.college = College.objects.create(name="Interview College")
        self.course = Course.objects.create(name="Interview Course")
        self.student = StudentProfile.objects.create(
            user=self.student_user,
            usn="INTERVIEW1",
            college=self.college,
            course=self.course,
            semester=1,
            year=1,
        )
        domain = Domain.objects.create(domain_name="Interview Domain")
        self.exam = Exam.objects.create(
            title="Interview Exam",
            passing_marks=5,
            max_marks=10,
            domain=domain,
            duration_minutes=60,
        )
        self.question = ExamQuestion.objects.create(
            exam=self.exam,
            question_text="Complete the AI interview.",
            type="AI_INTERVIEW",
            marks=10,
            ai_interview_role="Software Engineer",
            ai_interview_job_description="Build reliable web applications.",
            ai_interview_question_limit=2,
        )
        now = timezone.now()
        self.scheduled_exam = ScheduledExam.objects.create(
            exam=self.exam,
            college=self.college,
            course=self.course,
            semester=1,
            year=1,
            start_datetime=now - timedelta(minutes=1),
            end_datetime=now + timedelta(hours=1),
            status="started",
        )
        self.result = ExamResult.objects.create(
            student=self.student,
            exam=self.exam,
            scheduled_exam=self.scheduled_exam,
            exam_title=self.exam.title,
            total_marks=10,
            marks_obtained=0,
            question_wise_breakdown=[],
            submission_status="active",
            selected_question_ids=[self.question.pk],
        )

    def test_completed_attempt_for_another_schedule_does_not_hide_or_block_exam(self):
        now = timezone.now()
        previous_schedule = ScheduledExam.objects.create(
            exam=self.exam,
            college=self.college,
            course=self.course,
            semester=1,
            year=1,
            start_datetime=now - timedelta(hours=2),
            end_datetime=now - timedelta(hours=1),
            status="completed",
        )
        ExamResult.objects.create(
            student=self.student,
            exam=self.exam,
            scheduled_exam=previous_schedule,
            exam_title=self.exam.title,
            total_marks=10,
            marks_obtained=5,
            question_wise_breakdown=[],
            submission_status="submitted",
        )
        self.client.force_login(self.student_user)

        exam_list = self.client.get(reverse("student_get_exam"))

        self.assertEqual(exam_list.status_code, 200)
        self.assertEqual(
            [item["scheduled_exam_id"] for item in exam_list.json()["exams"]],
            [str(self.scheduled_exam.pk)],
        )

        questions = self.client.get(
            reverse("student_get_exam_questions", args=[self.scheduled_exam.pk])
        )
        self.assertEqual(questions.status_code, 200)

        submitted = self.client.post(
            reverse("submit_exam", args=[self.scheduled_exam.pk]),
            data="{}",
            content_type="application/json",
        )
        self.assertEqual(submitted.status_code, 200)
        self.result.refresh_from_db()
        self.assertEqual(self.result.submission_status, "submitted")

    def test_completed_ai_interview_score_is_applied_to_exam_marks(self):
        interview = InterviewSession.objects.create(
            user=self.student_user,
            scheduled_exam=self.scheduled_exam,
            exam_question=self.question,
            role=self.question.ai_interview_role,
            job_description=self.question.ai_interview_job_description,
            completed_at=timezone.now(),
            evaluation_score=80,
            evaluation={
                "overall_score": 80,
                "summary": "Strong evidence.",
                "criteria": [],
                "strengths": [],
                "improvements": [],
            },
            feedback="Strong evidence from the answer.",
        )
        InterviewMessage.objects.create(
            session=interview,
            speaker=InterviewMessage.Speaker.CANDIDATE,
            content="I designed a reliable service.",
        )
        self.client.force_login(self.student_user)

        questions_response = self.client.get(
            reverse(
                "student_get_exam_questions",
                args=[self.scheduled_exam.pk],
            )
        )
        question_data = questions_response.json()["questions"][0]
        self.assertTrue(question_data["ai_interview_completed"])
        self.assertEqual(question_data["ai_interview_score"], 80)

        response = self.client.post(
            reverse("submit_exam", args=[self.scheduled_exam.pk]),
            data="{}",
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 200)
        self.result.refresh_from_db()
        self.assertEqual(self.result.marks_obtained, 8)
        self.assertEqual(self.result.attempted_questions, 1)
        self.assertEqual(
            self.result.question_wise_breakdown[0]["interview_score"],
            80,
        )
        self.assertIn(
            "I designed a reliable service.",
            self.result.question_wise_breakdown[0]["student_answer"],
        )
        self.assertEqual(
            self.result.question_wise_breakdown[0]["interview_evaluation"]["summary"],
            "Strong evidence.",
        )

    @patch("exam.views._evaluate_exam_voice_response")
    def test_voice_response_question_exposes_language_and_scores_transcript(
        self,
        evaluate_voice_response,
    ):
        question = ExamQuestion.objects.create(
            exam=self.exam,
            question_text="Explain one way to improve accessibility.",
            type="VOICE",
            marks=5,
            min_characters=10,
            voice_response_language="en-IN",
            voice_response_rubric="Award credit for practical accessibility measures.",
        )
        short_question = ExamQuestion.objects.create(
            exam=self.exam,
            question_text="State one accessibility improvement.",
            type="VOICE",
            marks=3,
            min_characters=10,
            voice_response_rubric="Name an accessibility improvement.",
        )
        evaluate_voice_response.side_effect = lambda q, _: {
            "score": 80 if q.pk == question.pk else 33,
            "human_answer_rating": 2.4 if q.pk == question.pk else 1.0,
            "stt_accuracy_score": None,
            "stt_accuracy_status": "unavailable_audio_not_saved",
            "stt_accuracy_rationale": "Audio is not saved.",
            "combined_decision": "skipped_stt_unavailable",
            "combined_decision_rationale": "STT accuracy is unavailable.",
            "feedback": "Good relevant response." if q.pk == question.pk else "Incomplete answer.",
            "rationale": "Rubric match." if q.pk == question.pk else "The answer is brief.",
            "criteria": [],
            "competency_profile": [{
                "id": "problem_solving",
                "competency": "Problem solving",
                "status": "not_assessed",
                "score": None,
                "evidence": "",
                "feedback": "Not assessed by this answer.",
            }],
            "competency_profile_note": "Practice feedback only.",
            "matched_points": ["Practical accessibility measure"] if q.pk == question.pk else [],
            "missing_points": [],
            "status": "evaluated",
        }
        self.result.selected_question_ids = [
            self.question.pk,
            question.pk,
            short_question.pk,
        ]
        self.result.save(update_fields=["selected_question_ids"])
        self.client.force_login(self.student_user)

        questions_response = self.client.get(
            reverse(
                "student_get_exam_questions",
                args=[self.scheduled_exam.pk],
            )
        )
        voice_question = next(
            item
            for item in questions_response.json()["questions"]
            if item["id"] == question.pk
        )
        self.assertEqual(voice_question["type"], "VOICE")
        self.assertEqual(voice_question["voice_response_language"], "en-IN")
        self.assertEqual(voice_question["min_characters"], 10)
        self.assertNotIn("voice_response_rubric", voice_question)

        response = self.client.post(
            reverse("submit_exam", args=[self.scheduled_exam.pk]),
            data=json.dumps({
                "answers": [{
                    "question_id": question.pk,
                    "answer": "Use clear labels and keyboard navigation.",
                }, {
                    "question_id": short_question.pk,
                    "answer": "Too short",
                }]
            }),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 200)
        self.result.refresh_from_db()
        voice_result = next(
            item
            for item in self.result.question_wise_breakdown
            if item["question_id"] == str(question.pk)
        )
        self.assertEqual(voice_result["student_answer"], "Use clear labels and keyboard navigation.")
        self.assertEqual(voice_result["marks_awarded"], 4)
        self.assertEqual(voice_result["voice_response_score"], 80)
        self.assertEqual(voice_result["voice_response_human_rating"], 2.4)
        self.assertEqual(
            voice_result["voice_response_stt_accuracy_status"],
            "unavailable_audio_not_saved",
        )
        self.assertEqual(
            voice_result["voice_response_combined_decision"],
            "skipped_stt_unavailable",
        )
        self.assertEqual(
            voice_result["voice_response_matched_points"],
            ["Practical accessibility measure"],
        )
        self.assertEqual(
            voice_result["voice_response_competency_profile"][0]["competency"],
            "Problem solving",
        )
        self.assertEqual(
            voice_result["voice_response_competency_profile_note"],
            "Practice feedback only.",
        )
        short_result = next(
            item
            for item in self.result.question_wise_breakdown
            if item["question_id"] == str(short_question.pk)
        )
        self.assertEqual(short_result["marks_awarded"], 0.99)
        self.assertEqual(short_result["voice_response_evaluation_status"], "evaluated")

    def test_voice_response_submission_returns_specific_evaluation_error(self):
        from assessments.services import AIServiceError

        question = ExamQuestion.objects.create(
            exam=self.exam,
            question_text="Explain one accessibility improvement.",
            type="VOICE",
            marks=5,
            min_characters=10,
            voice_response_rubric="Mention one practical measure.",
        )
        self.result.selected_question_ids = [question.pk]
        self.result.save(update_fields=["selected_question_ids"])
        self.client.force_login(self.student_user)

        with patch(
            "exam.views._evaluate_exam_voice_response",
            side_effect=AIServiceError("The configured AI model is unavailable."),
        ):
            response = self.client.post(
                reverse("submit_exam", args=[self.scheduled_exam.pk]),
                data=json.dumps({
                    "answers": [{
                        "question_id": question.pk,
                        "answer": "Use keyboard navigation.",
                    }]
                }),
                content_type="application/json",
            )

        self.assertEqual(response.status_code, 503)
        self.assertIn("The configured AI model is unavailable.", response.json()["error"])
        self.result.refresh_from_db()
        self.assertEqual(self.result.submission_status, "active")

    def test_voice_response_requires_rubric_but_scores_short_transcripts(self):
        from .views import _evaluate_exam_voice_response

        question = ExamQuestion.objects.create(
            exam=self.exam,
            question_text="Explain one accessibility improvement.",
            type="VOICE",
            marks=5,
            min_characters=10,
        )

        missing_rubric = _evaluate_exam_voice_response(question, "A long enough answer.")
        self.assertEqual(missing_rubric["status"], "needs_rubric")
        self.assertEqual(missing_rubric["score"], 0)

        question.voice_response_rubric = "Mention a practical measure."
        with patch(
            "assessments.services.evaluate_voice_response",
            return_value={"score": 33},
        ) as evaluate_voice_response:
            short = _evaluate_exam_voice_response(question, "Short")
        self.assertEqual(short["status"], "evaluated")
        self.assertEqual(short["score"], 33)
        evaluate_voice_response.assert_called_once_with(
            question.question_text,
            question.voice_response_rubric,
            "Short",
            question.voice_response_language,
        )

    def test_auto_finalize_awards_completed_ai_interview_score(self):
        from .views import evaluate_and_finalize_scheduled_exam_result

        InterviewSession.objects.create(
            user=self.student_user,
            scheduled_exam=self.scheduled_exam,
            exam_question=self.question,
            role=self.question.ai_interview_role,
            job_description=self.question.ai_interview_job_description,
            completed_at=timezone.now(),
            evaluation_score=75,
        )

        finalized = evaluate_and_finalize_scheduled_exam_result(self.result)

        self.assertEqual(finalized.marks_obtained, 7.5)
        self.assertEqual(finalized.attempted_questions, 1)

    @patch(
        "exam.views._evaluate_exam_voice_response",
        return_value={
            "score": 60,
            "feedback": "Partially addresses the criteria.",
            "rationale": "One required point is supported.",
            "criteria": [],
            "matched_points": ["Required point"],
            "missing_points": ["Additional point"],
            "status": "evaluated",
        },
    )
    def test_auto_finalize_uses_voice_rubric_score(self, evaluate_voice_response):
        from .views import evaluate_and_finalize_scheduled_exam_result

        question = ExamQuestion.objects.create(
            exam=self.exam,
            question_text="Explain one accessibility improvement.",
            type="VOICE",
            marks=5,
            min_characters=10,
            voice_response_rubric="Mention a practical accessibility measure.",
        )
        self.result.selected_question_ids = [question.pk]
        self.result.save(update_fields=["selected_question_ids"])

        finalized = evaluate_and_finalize_scheduled_exam_result(
            self.result,
            answers_override=[{
                "question_id": str(question.pk),
                "answer": "Use keyboard navigation and readable labels.",
            }],
        )

        self.assertEqual(finalized.marks_obtained, 3)
        voice_result = finalized.question_wise_breakdown[0]
        self.assertEqual(voice_result["voice_response_score"], 60)
        self.assertEqual(
            voice_result["voice_response_evaluation_status"],
            "evaluated",
        )
        evaluate_voice_response.assert_called_once()

    def test_ai_interview_question_requires_focus_and_clears_negative_marks(self):
        form = ExamQuestionForm(data={
            "question_text": "Focus on practical problem-solving.",
            "type": "AI_INTERVIEW",
            "marks": 10,
            "negative_mark": 2,
            "options": "[]",
            "test_cases": "[]",
            "expected_keywords": "[]",
            "ai_interview_role": "Software Engineer",
            "ai_interview_job_description": "Build reliable web applications.",
            "ai_interview_question_limit": 6,
        })

        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(
            form.cleaned_data["question_text"],
            "Focus on practical problem-solving.",
        )
        self.assertEqual(form.cleaned_data["negative_mark"], 0)

    def test_voice_response_requires_minimum_length_and_disables_negative_marks(self):
        form = ExamQuestionForm(data={
            "question_text": "Explain your answer.",
            "type": "VOICE",
            "marks": 5,
            "negative_mark": 2,
            "min_characters": 10,
            "voice_response_language": "ta-IN",
            "voice_response_rubric": "Mention two required concepts.",
            "options": "[]",
            "test_cases": "[]",
            "expected_keywords": "[]",
        })

        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["negative_mark"], 0)
        self.assertEqual(form.cleaned_data["voice_response_language"], "ta-IN")
        self.assertEqual(form.cleaned_data["voice_response_rubric"], "Mention two required concepts.")

        invalid_form = ExamQuestionForm(data={
            "question_text": "Explain your answer.",
            "type": "VOICE",
            "marks": 5,
            "negative_mark": 0,
            "min_characters": 0,
            "voice_response_language": "ta-IN",
            "voice_response_rubric": "Mention two required concepts.",
            "options": "[]",
            "test_cases": "[]",
            "expected_keywords": "[]",
        })
        self.assertFalse(invalid_form.is_valid())

        missing_rubric_form = ExamQuestionForm(data={
            "question_text": "Explain your answer.",
            "type": "VOICE",
            "marks": 5,
            "negative_mark": 0,
            "min_characters": 10,
            "voice_response_language": "en-IN",
            "options": "[]",
            "test_cases": "[]",
            "expected_keywords": "[]",
        })
        self.assertFalse(missing_rubric_form.is_valid())
        self.assertIn("grading criteria", str(missing_rubric_form.errors))
