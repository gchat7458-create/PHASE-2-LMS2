import json
import random
from django.shortcuts import render, get_object_or_404, redirect
from django.http import JsonResponse, HttpResponse
from django.contrib.auth.decorators import login_required, user_passes_test
from django.views.decorators.http import require_POST, require_GET
from django.utils import timezone
from django.db.models import Count, Q

from exam.models import AIQuestionBank, AIGeneratedTestSession


def is_student_or_learner(user):
    return user.is_authenticated


@login_required
@user_passes_test(is_student_or_learner)
def student_ai_assessment_page(request):
    """
    Landing page for AI Assessment Generator.
    Feature removed from student portal; redirects to practice tests.
    """
    return redirect('student_practice_test_page')


@require_POST
@login_required
@user_passes_test(is_student_or_learner)
def student_ai_generate_test_api(request):
    """
    API called by student when clicking 'Generate Test with AI'.
    Randomly samples questions from the bank matching topic & difficulty.
    """
    try:
        data = json.loads(request.body.decode('utf-8'))
    except Exception:
        data = request.POST

    topic = (data.get('topic') or 'General').strip()
    difficulty = (data.get('difficulty') or 'adaptive').strip().lower()
    try:
        q_count = max(3, min(30, int(data.get('count', 10))))
    except ValueError:
        q_count = 10

    try:
        duration = max(5, min(60, int(data.get('duration', 15))))
    except ValueError:
        duration = 15

    # Base queryset
    qs = AIQuestionBank.objects.all()
    if topic and topic.lower() != 'all' and topic.lower() != 'mixed':
        qs = qs.filter(topic__iexact=topic)

    total_matching = qs.count()
    if total_matching == 0:
        # Fallback to general pool if requested topic has no questions
        qs = AIQuestionBank.objects.all()
        if qs.count() == 0:
            return JsonResponse({
                'status': 'error',
                'message': 'No questions available in AI Question Bank yet. Please ask Administrator to upload questions.'
            }, status=400)

    selected_questions = []

    if difficulty == 'adaptive':
        # 30% Easy, 50% Medium, 20% Hard
        easy_needed = max(1, int(q_count * 0.3))
        hard_needed = max(1, int(q_count * 0.2))
        medium_needed = max(1, q_count - (easy_needed + hard_needed))

        easy_pool = list(qs.filter(difficulty='easy').order_by('?')[:easy_needed])
        medium_pool = list(qs.filter(difficulty='medium').order_by('?')[:medium_needed])
        hard_pool = list(qs.filter(difficulty='hard').order_by('?')[:hard_needed])

        selected_questions = easy_pool + medium_pool + hard_pool
        # If not enough with strict difficulty, fill from overall matching pool
        if len(selected_questions) < q_count:
            existing_ids = {q.id for q in selected_questions}
            filler = list(qs.exclude(id__in=existing_ids).order_by('?')[:q_count - len(selected_questions)])
            selected_questions.extend(filler)
    else:
        # Specific difficulty
        pool = list(qs.filter(difficulty=difficulty).order_by('?')[:q_count])
        if len(pool) < q_count:
            # fill with any available
            existing_ids = {q.id for q in pool}
            filler = list(qs.exclude(id__in=existing_ids).order_by('?')[:q_count - len(pool)])
            selected_questions = pool + filler
        else:
            selected_questions = pool

    # Shuffle selected questions
    random.shuffle(selected_questions)

    if not selected_questions:
        return JsonResponse({'status': 'error', 'message': 'Could not synthesize questions for this selection.'}, status=400)

    # Build snapshot
    questions_snapshot = []
    total_marks = 0.0

    for idx, q in enumerate(selected_questions, start=1):
        m = float(q.marks or 1.0)
        total_marks += m
        questions_snapshot.append({
            'index': idx,
            'id': str(q.id),
            'topic': q.topic,
            'subtopic': q.subtopic or '',
            'difficulty': q.difficulty,
            'type': q.type,
            'question_text': q.question_text,
            'options': q.options or [],
            'marks': m,
            'negative_mark': float(q.negative_mark or 0.0),
            'correct_answer': q.correct_answer,  # stored securely on backend session
            'explanation': q.explanation or '',
        })

    session = AIGeneratedTestSession.objects.create(
        user=request.user,
        topic=topic,
        difficulty=difficulty,
        question_count=len(questions_snapshot),
        duration_minutes=duration,
        questions_data=questions_snapshot,
        total_marks=total_marks,
        status='in_progress',
    )

    return JsonResponse({
        'status': 'success',
        'session_id': str(session.id),
        'redirect_url': f'/student/ai-assessment/take/{session.id}/',
        'message': f'Atom AI synthesized {len(questions_snapshot)} questions successfully!',
    })


@login_required
@user_passes_test(is_student_or_learner)
def student_ai_test_session_page(request, session_id):
    """
    Live test environment for the AI-generated assessment.
    """
    session = get_object_or_404(AIGeneratedTestSession, id=session_id, user=request.user)
    if session.status == 'submitted':
        return redirect('student_ai_result_page', session_id=session.id)

    # Client questions payload (without correct_answer to prevent client-side inspection)
    client_questions = []
    for q in session.questions_data:
        client_questions.append({
            'index': q['index'],
            'id': q['id'],
            'topic': q['topic'],
            'difficulty': q['difficulty'],
            'type': q['type'],
            'question_text': q['question_text'],
            'options': q['options'],
            'marks': q['marks'],
        })

    return render(request, 'student_ai_test_live.html', {
        'session': session,
        'questions_json': json.dumps(client_questions),
        'duration_seconds': session.duration_minutes * 60,
    })


@require_POST
@login_required
@user_passes_test(is_student_or_learner)
def student_ai_submit_test_api(request, session_id):
    """
    Submit and auto-evaluate student's AI assessment attempt.
    """
    session = get_object_or_404(AIGeneratedTestSession, id=session_id, user=request.user)
    if session.status == 'submitted':
        return JsonResponse({
            'status': 'success',
            'redirect_url': f'/student/ai-assessment/result/{session.id}/',
        })

    try:
        payload = json.loads(request.body.decode('utf-8'))
    except Exception:
        payload = request.POST

    answers = payload.get('answers', {})
    time_taken = int(payload.get('time_taken_seconds', 0))

    marks_obtained = 0.0
    correct_count = 0
    wrong_count = 0
    unattempted_count = 0

    evaluated_breakdown = []

    for q in session.questions_data:
        q_id = str(q['id'])
        stud_ans = answers.get(q_id, '')
        corr_ans = str(q.get('correct_answer') or '').strip()
        q_marks = float(q.get('marks', 1.0))
        neg_marks = float(q.get('negative_mark', 0.0))

        is_correct = False
        is_attempted = bool(stud_ans and str(stud_ans).strip())

        if is_attempted:
            if str(stud_ans).strip().lower() == corr_ans.lower():
                is_correct = True
                correct_count += 1
                marks_obtained += q_marks
            else:
                wrong_count += 1
                marks_obtained -= neg_marks
        else:
            unattempted_count += 1

        evaluated_breakdown.append({
            'id': q_id,
            'index': q['index'],
            'topic': q['topic'],
            'difficulty': q['difficulty'],
            'question_text': q['question_text'],
            'options': q['options'],
            'student_answer': stud_ans,
            'correct_answer': corr_ans,
            'is_correct': is_correct,
            'is_attempted': is_attempted,
            'marks_awarded': q_marks if is_correct else (-neg_marks if is_attempted and neg_marks else 0.0),
            'explanation': q.get('explanation') or 'Correct answer validated by Atom AI Engine.',
        })

    marks_obtained = max(0.0, round(marks_obtained, 2))
    total_marks = float(session.total_marks or 1.0)
    pct = round((marks_obtained / total_marks) * 100.0, 2) if total_marks > 0 else 0.0

    # Dynamic AI Learning Feedback synthesis
    if pct >= 85:
        ai_diag = f"Mastery Level: Advanced. Demonstrates exceptional comprehension of {session.topic} core fundamentals and edge-case reasoning. Recommended next step: Attempt higher-difficulty adaptive coding or timed speed assessments."
    elif pct >= 60:
        ai_diag = f"Proficiency Level: Competent. Good grasp of key {session.topic} principles with consistent problem solving. Targeted focus areas: Review incorrect answer explanations to reinforce missed theoretical nuances."
    else:
        ai_diag = f"Foundational Review Recommended. Solid effort on {session.topic}, but needs strengthening in foundational logic and option analysis. Recommended next step: Re-take practice questions in Easy/Medium mode."

    session.answers_submitted = {
        'answers': answers,
        'breakdown': evaluated_breakdown,
        'correct_count': correct_count,
        'wrong_count': wrong_count,
        'unattempted_count': unattempted_count,
    }
    session.marks_obtained = marks_obtained
    session.percentage = pct
    session.ai_feedback = ai_diag
    session.time_taken_seconds = time_taken
    session.status = 'submitted'
    session.submitted_at = timezone.now()
    session.save()

    return JsonResponse({
        'status': 'success',
        'score': marks_obtained,
        'percentage': pct,
        'redirect_url': f'/student/ai-assessment/result/{session.id}/',
    })


@login_required
@user_passes_test(is_student_or_learner)
def student_ai_result_page(request, session_id):
    """
    Detailed AI Performance report card with question review and AI explanations.
    """
    session = get_object_or_404(AIGeneratedTestSession, id=session_id, user=request.user)
    answers_meta = session.answers_submitted or {}
    breakdown = answers_meta.get('breakdown', [])

    mins = session.time_taken_seconds // 60
    secs = session.time_taken_seconds % 60
    time_taken_formatted = f"{mins}m {secs}s"

    return render(request, 'student_ai_result.html', {
        'session': session,
        'breakdown': breakdown,
        'correct_count': answers_meta.get('correct_count', 0),
        'wrong_count': answers_meta.get('wrong_count', 0),
        'unattempted_count': answers_meta.get('unattempted_count', 0),
        'time_taken_formatted': time_taken_formatted,
    })


@require_GET
@login_required
@user_passes_test(is_student_or_learner)
def student_ai_get_hint_api(request, session_id, question_id):
    """
    Returns contextual AI hint without giving away the direct answer.
    """
    session = get_object_or_404(AIGeneratedTestSession, id=session_id, user=request.user)
    target_q = next((q for q in session.questions_data if str(q['id']) == str(question_id)), None)
    if not target_q:
        return JsonResponse({'status': 'error', 'hint': 'Hint not available for this question.'})

    exp = target_q.get('explanation') or ''
    # Synthesize hint
    if exp:
        hint = f"💡 Atom AI Hint: Consider the underlying principles of {target_q.get('topic')}. Think about why typical distractors fail."
    else:
        hint = f"💡 Atom AI Hint: Review key definitions relating to {target_q.get('topic')}."

    return JsonResponse({'status': 'success', 'hint': hint})

