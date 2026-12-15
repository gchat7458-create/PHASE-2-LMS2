import csv
import io
import json
import uuid
from decimal import Decimal
from django.shortcuts import render, get_object_or_404
from django.http import JsonResponse, HttpResponse
from django.contrib.auth.decorators import login_required, user_passes_test
from django.views.decorators.http import require_POST, require_GET
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.db import transaction

from exam.models import AIQuestionBank, AIGeneratedTestSession

try:
    import openpyxl
except ImportError:
    openpyxl = None


def is_super_admin(user):
    return user.is_authenticated and (user.role in ('admin', 'college_admin', 'super_admin') or user.is_superuser or user.is_staff)


@login_required
@user_passes_test(is_super_admin)
def admin_ai_questions_dashboard(request):
    """Super Admin AI Question Bank dashboard."""
    total_count = AIQuestionBank.objects.count()
    topics_list = list(
        AIQuestionBank.objects.values('topic')
        .annotate(cnt=Count('id'))
        .order_by('-cnt')
    )
    diff_stats = {
        'easy': AIQuestionBank.objects.filter(difficulty='easy').count(),
        'medium': AIQuestionBank.objects.filter(difficulty='medium').count(),
        'hard': AIQuestionBank.objects.filter(difficulty='hard').count(),
    }
    total_sessions = AIGeneratedTestSession.objects.count()

    return render(request, 'admin_ai_questions.html', {
        'total_count': total_count,
        'topics_list': topics_list,
        'diff_stats': diff_stats,
        'total_sessions': total_sessions,
    })


@require_GET
@login_required
@user_passes_test(is_super_admin)
def admin_ai_questions_list_api(request):
    """API for searching and paginating questions in the AI Question Bank."""
    q = request.GET.get('q', '').strip()
    topic = request.GET.get('topic', '').strip()
    difficulty = request.GET.get('difficulty', '').strip()
    page_num = int(request.GET.get('page', 1))
    page_size = int(request.GET.get('page_size', 20))

    qs = AIQuestionBank.objects.all()
    if q:
        qs = qs.filter(Q(question_text__icontains=q) | Q(topic__icontains=q) | Q(explanation__icontains=q))
    if topic and topic.lower() != 'all':
        qs = qs.filter(topic__iexact=topic)
    if difficulty and difficulty.lower() != 'all':
        qs = qs.filter(difficulty__iexact=difficulty)

    paginator = Paginator(qs, page_size)
    page_obj = paginator.get_page(page_num)

    items = []
    for q_obj in page_obj:
        items.append({
            'id': str(q_obj.id),
            'topic': q_obj.topic,
            'subtopic': q_obj.subtopic or '',
            'difficulty': q_obj.difficulty,
            'type': q_obj.type,
            'question_text': q_obj.question_text,
            'options': q_obj.options or [],
            'correct_answer': q_obj.correct_answer or '',
            'explanation': q_obj.explanation or '',
            'marks': q_obj.marks,
            'created_at': q_obj.created_at.strftime('%Y-%m-%d %H:%M') if q_obj.created_at else '',
        })

    return JsonResponse({
        'total_count': paginator.count,
        'num_pages': paginator.num_pages,
        'current_page': page_obj.number,
        'has_next': page_obj.has_next(),
        'has_previous': page_obj.has_previous(),
        'items': items,
    })


@require_POST
@login_required
@user_passes_test(is_super_admin)
def admin_ai_questions_bulk_upload_api(request):
    """
    Bulk upload questions (up to 5,000+ rows) via CSV or Excel (.xlsx).
    High speed bulk_create insertion in chunks.
    """
    if 'file' not in request.FILES:
        return JsonResponse({'status': 'error', 'message': 'No file uploaded.'}, status=400)

    upload_file = request.FILES['file']
    file_name = upload_file.name.lower()

    rows = []
    try:
        if file_name.endswith('.csv'):
            content = upload_file.read().decode('utf-8-sig', errors='ignore')
            reader = csv.DictReader(io.StringIO(content))
            rows = list(reader)
        elif file_name.endswith(('.xlsx', '.xls')):
            if openpyxl is None:
                return JsonResponse({'status': 'error', 'message': 'openpyxl library not installed.'}, status=400)
            wb = openpyxl.load_workbook(upload_file, data_only=True)
            ws = wb.active
            header_row = next(ws.iter_rows(min_row=1, max_row=1, values_only=True), None)
            if not header_row:
                return JsonResponse({'status': 'error', 'message': 'Spreadsheet is empty.'}, status=400)
            headers = [str(h).strip() if h is not None else '' for h in header_row]
            for r in ws.iter_rows(min_row=2, values_only=True):
                if any(v is not None for v in r):
                    row_dict = {headers[i]: ('' if i >= len(r) or r[i] is None else str(r[i]).strip()) for i in range(len(headers)) if headers[i]}
                    rows.append(row_dict)
        else:
            return JsonResponse({'status': 'error', 'message': 'Unsupported file format. Please upload .xlsx or .csv.'}, status=400)
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': f'Failed to parse file: {str(e)}'}, status=400)

    if not rows:
        return JsonResponse({'status': 'error', 'message': 'No data rows found in uploaded file.'}, status=400)

    def get_val(row, *aliases):
        for k, v in row.items():
            k_clean = k.strip().lower().replace('_', ' ').replace('-', ' ')
            for a in aliases:
                a_clean = a.lower().replace('_', ' ').replace('-', ' ')
                if k_clean == a_clean:
                    return str(v).strip()
        return ''

    created_objects = []
    skipped_count = 0

    for idx, row in enumerate(rows, start=2):
        q_text = get_val(row, 'question text', 'question', 'question_text', 'problem')
        if not q_text:
            skipped_count += 1
            continue

        topic = get_val(row, 'topic', 'category', 'subject', 'domain') or 'General'
        subtopic = get_val(row, 'subtopic', 'sub topic', 'module') or ''
        difficulty = get_val(row, 'difficulty', 'level').lower()
        if difficulty not in ('easy', 'medium', 'hard'):
            difficulty = 'medium'

        qtype = get_val(row, 'type', 'question type', 'question_type').upper()
        if qtype not in ('MCQ', 'TF', 'CODE', 'DESC'):
            qtype = 'MCQ'

        # Parse options
        options = []
        raw_options = get_val(row, 'options', 'choices')
        if raw_options:
            if raw_options.startswith('[') and raw_options.endswith(']'):
                try:
                    options = json.loads(raw_options)
                except Exception:
                    options = [o.strip() for o in raw_options.strip('[]').split('|') if o.strip()]
            elif '|' in raw_options:
                options = [o.strip() for o in raw_options.split('|') if o.strip()]
            elif ',' in raw_options:
                options = [o.strip() for o in raw_options.split(',') if o.strip()]

        if not options:
            # Check opt1, opt2, opt3, opt4 or option_a, option_b...
            for opt_key in ('opt1', 'opt2', 'opt3', 'opt4', 'opt5', 'opt6', 'option a', 'option b', 'option c', 'option d'):
                val = get_val(row, opt_key)
                if val:
                    options.append(val)

        correct_ans = get_val(row, 'correct answer', 'correct_answer', 'answer', 'correct')
        if qtype == 'MCQ' and correct_ans and options:
            # Map 'A', 'B', 'C', 'D' to the corresponding option text if provided as letter
            c_upper = correct_ans.strip().upper()
            letter_map = {'A': 0, 'B': 1, 'C': 2, 'D': 3, 'E': 4, 'F': 5}
            if c_upper in letter_map and letter_map[c_upper] < len(options):
                correct_ans = options[letter_map[c_upper]]

        explanation = get_val(row, 'explanation', 'ai explanation', 'ai_explanation', 'solution', 'hint')
        if not explanation:
            explanation = f"Atom AI Explanation: The correct answer is '{correct_ans}'. Review key principles of {topic} for deeper understanding."

        marks_raw = get_val(row, 'marks', 'mark', 'points')
        try:
            marks = float(marks_raw) if marks_raw else 1.0
        except ValueError:
            marks = 1.0

        neg_raw = get_val(row, 'negative mark', 'negative_mark', 'penalty')
        try:
            negative_mark = float(neg_raw) if neg_raw else 0.0
        except ValueError:
            negative_mark = 0.0

        created_objects.append(AIQuestionBank(
            topic=topic,
            subtopic=subtopic,
            difficulty=difficulty,
            type=qtype,
            question_text=q_text,
            options=options if options else None,
            correct_answer=correct_ans,
            explanation=explanation,
            marks=marks,
            negative_mark=negative_mark,
        ))

    if not created_objects:
        return JsonResponse({'status': 'error', 'message': 'No valid questions could be extracted from file.'}, status=400)

    # Fast batch creation (chunks of 1000)
    with transaction.atomic():
        AIQuestionBank.objects.bulk_create(created_objects, batch_size=1000)

    return JsonResponse({
        'status': 'success',
        'message': f'Successfully uploaded {len(created_objects)} questions into the AI Question Bank! ({skipped_count} invalid rows skipped).',
        'count': len(created_objects),
        'skipped': skipped_count,
    })


@require_GET
@login_required
@user_passes_test(is_super_admin)
def admin_ai_questions_download_template(request):
    """Download pre-formatted sample Excel template for bulk upload."""
    fmt = request.GET.get('format', 'csv').lower()

    headers = [
        'topic', 'subtopic', 'difficulty', 'type', 'question_text',
        'opt1', 'opt2', 'opt3', 'opt4', 'correct_answer', 'explanation', 'marks'
    ]
    sample_rows = [
        [
            'Python', 'Basics', 'easy', 'MCQ',
            'What is the output of print(2 ** 3) in Python?',
            '6', '8', '9', 'Error',
            '8',
            'The ** operator in Python computes exponentiation: 2 raised to power 3 is 8.',
            '1.0'
        ],
        [
            'Python', 'Data Structures', 'medium', 'MCQ',
            'Which of the following data structures is immutable in Python?',
            'List', 'Dictionary', 'Tuple', 'Set',
            'Tuple',
            'Tuples are immutable sequences in Python; their elements cannot be modified after assignment.',
            '1.0'
        ],
        [
            'Aptitude', 'Percentages', 'easy', 'MCQ',
            'If a price of $100 is increased by 20% and then decreased by 20%, what is the final price?',
            '$100', '$96', '$98', '$104',
            '$96',
            '100 * 1.20 = 120; 120 * 0.80 = 96. Successive percentage change formula: 20 - 20 - (20*20)/100 = -4%.',
            '1.0'
        ],
        [
            'Java', 'OOP', 'medium', 'MCQ',
            'Which keyword is used to inherit a class in Java?',
            'implements', 'inherits', 'extends', 'instanceof',
            'extends',
            'In Java, the extends keyword is used by child classes to inherit attributes and methods from a parent class.',
            '1.0'
        ],
        [
            'Logical Reasoning', 'Series', 'medium', 'MCQ',
            'Find the next number in sequence: 2, 6, 12, 20, 30, ?',
            '40', '42', '44', '48',
            '42',
            'The differences are 4, 6, 8, 10, so next difference is 12: 30 + 12 = 42.',
            '1.0'
        ],
        [
            'Data Structures', 'Arrays', 'hard', 'MCQ',
            'What is the worst-case time complexity of QuickSort?',
            'O(N log N)', 'O(N)', 'O(N^2)', 'O(log N)',
            'O(N^2)',
            'When the chosen pivot is always the extreme element (e.g. sorted array), QuickSort degrades to O(N^2).',
            '1.0'
        ],
    ]

    if fmt == 'xlsx' and openpyxl:
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = 'AI_Questions'
        ws.append(headers)
        for row in sample_rows:
            ws.append(row)

        output = io.BytesIO()
        wb.save(output)
        output.seek(0)
        resp = HttpResponse(
            output.getvalue(),
            content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        )
        resp['Content-Disposition'] = 'attachment; filename="AI_Questions_Template.xlsx"'
        return resp
    else:
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(headers)
        writer.writerows(sample_rows)
        resp = HttpResponse(output.getvalue(), content_type='text/csv')
        resp['Content-Disposition'] = 'attachment; filename="AI_Questions_Template.csv"'
        return resp


@require_POST
@login_required
@user_passes_test(is_super_admin)
def admin_ai_questions_seed_api(request):
    """Seed initial set of diverse high quality questions across multiple domains."""
    sample_pool = [
        # Python
        ('Python', 'Syntax', 'easy', 'What is the correct file extension for Python files?', ['p', 'py', 'python', 'pt'], 'py', 'Python source code files use the .py file extension.', 1.0),
        ('Python', 'Syntax', 'easy', 'Which keyword is used to create a function in Python?', ['function', 'def', 'fun', 'define'], 'def', 'def is the official keyword used to declare a function in Python.', 1.0),
        ('Python', 'Memory', 'medium', 'What is the purpose of Python is operator?', ['Checks equality of values', 'Checks memory identity/reference', 'Checks type', 'Assigns variable'], 'Checks memory identity/reference', 'The is keyword tests whether two variables point to the exact same object in memory.', 1.0),
        ('Python', 'Functions', 'medium', 'What does *args signify in a Python function definition?', ['Keyword arguments', 'Variable positional arguments', 'Pointer parameter', 'Type hint'], 'Variable positional arguments', '*args allows a function to accept any number of positional arguments as a tuple.', 1.0),
        ('Python', 'Advanced', 'hard', 'What is a closure in Python?', ['A syntax error', 'A function retaining bindings to free variables in its enclosing scope', 'A method to close files', 'A private class'], 'A function retaining bindings to free variables in its enclosing scope', 'A closure is a nested function that remembers and accesses variables from its enclosing scope even after outer execution completes.', 1.0),
        ('Python', 'Generators', 'hard', 'Which keyword turns a regular function into a generator in Python?', ['return', 'yield', 'generate', 'next'], 'yield', 'yield returns an item and suspends execution state, creating an iterable generator object.', 1.0),

        # Java
        ('Java', 'Basics', 'easy', 'Which data type is used to store true/false values in Java?', ['bool', 'BooleanValue', 'boolean', 'bit'], 'boolean', 'In Java, the primitive type boolean stores true or false.', 1.0),
        ('Java', 'Memory', 'medium', 'Where are objects allocated in Java memory?', ['Stack', 'Heap', 'CPU Cache', 'Metaspace'], 'Heap', 'In the Java Virtual Machine (JVM), all class instances and objects are allocated in the Heap.', 1.0),
        ('Java', 'OOP', 'medium', 'Can an interface in Java 8+ have concrete methods?', ['No, never', 'Yes, using default or static keywords', 'Only if private', 'Only with abstract keyword'], 'Yes, using default or static keywords', 'Java 8 introduced default and static interface methods with concrete bodies.', 1.0),
        ('Java', 'Threads', 'hard', 'Which interface must a class implement to execute as a task in an ExecutorService returning a value?', ['Runnable', 'Callable', 'Thread', 'Process'], 'Callable', 'Callable<V> has a call() method that can return a value and throw checked exceptions.', 1.0),

        # Aptitude
        ('Aptitude', 'Percentages', 'easy', 'What is 15% of 200?', ['25', '30', '35', '40'], '30', '(15 / 100) * 200 = 30.', 1.0),
        ('Aptitude', 'Speed & Distance', 'medium', 'A train running at 72 km/h crosses a pole in 10 seconds. What is the length of the train?', ['150 m', '200 m', '250 m', '180 m'], '200 m', 'Speed in m/s = 72 * (5/18) = 20 m/s. Length = Speed * Time = 20 * 10 = 200 meters.', 1.0),
        ('Aptitude', 'Time & Work', 'medium', 'A can do a work in 6 days and B in 12 days. In how many days can they complete it together?', ['4 days', '5 days', '3 days', '6 days'], '4 days', '1/6 + 1/12 = 3/12 = 1/4. So 4 days.', 1.0),
        ('Aptitude', 'Probability', 'hard', 'Two dice are rolled simultaneously. What is the probability that the sum is 8?', ['5/36', '1/6', '7/36', '1/9'], '5/36', 'Favorable pairs: (2,6), (3,5), (4,4), (5,3), (6,2) -> 5 outcomes out of 36. Probability = 5/36.', 1.0),

        # Data Structures
        ('Data Structures', 'Linear', 'easy', 'Which data structure operates on LIFO (Last In First Out) principle?', ['Queue', 'Stack', 'Array', 'Linked List'], 'Stack', 'Stack uses LIFO order for push and pop operations.', 1.0),
        ('Data Structures', 'Trees', 'medium', 'What is the maximum number of children a node can have in a Binary Tree?', ['1', '2', '3', 'Unlimited'], '2', 'A binary tree node has at most two child nodes (left and right).', 1.0),
        ('Data Structures', 'Graphs', 'hard', 'Which algorithm finds the shortest path in a graph with non-negative edge weights?', ['Kruskal', 'Prim', 'Dijkstra', 'Floyd-Warshall'], 'Dijkstra', 'Dijkstra algorithm calculates the single-source shortest path on weighted graphs with non-negative edge weights.', 1.0),

        # Web Development
        ('Web Development', 'HTML/CSS', 'easy', 'Which HTML tag is used to create an unordered bulleted list?', ['<ol>', '<ul>', '<li>', '<list>'], '<ul>', '<ul> denotes an Unordered List in HTML.', 1.0),
        ('Web Development', 'JavaScript', 'medium', 'What does Array.prototype.map() return in JavaScript?', ['A mutated original array', 'A new array with callback results', 'A boolean', 'Undefined'], 'A new array with callback results', 'map() creates a brand new array populated with the results of calling the provided function on every element.', 1.0),
        ('Web Development', 'Security', 'hard', 'What security vulnerability is mitigated by implementing CSRF tokens?', ['SQL Injection', 'Cross-Site Request Forgery', 'Cross-Site Scripting', 'DDoS'], 'Cross-Site Request Forgery', 'CSRF tokens ensure that the request originated from an authentic form rendered by the legitimate user session.', 1.0),
    ]

    created = []
    for topic, subtopic, diff, text, opts, ans, exp, marks in sample_pool:
        created.append(AIQuestionBank(
            topic=topic,
            subtopic=subtopic,
            difficulty=diff,
            type='MCQ',
            question_text=text,
            options=opts,
            correct_answer=ans,
            explanation=exp,
            marks=marks,
        ))

    AIQuestionBank.objects.bulk_create(created)
    return JsonResponse({'status': 'success', 'message': f'Successfully seeded {len(created)} verified AI questions across Python, Java, Aptitude, Web Dev & Data Structures!'})


@require_POST
@login_required
@user_passes_test(is_super_admin)
def admin_ai_questions_delete_api(request, question_id):
    """Delete a question from the AI question bank."""
    q_obj = get_object_or_404(AIQuestionBank, id=question_id)
    q_obj.delete()
    return JsonResponse({'status': 'success', 'message': 'Question deleted.'})


@require_POST
@login_required
@user_passes_test(is_super_admin)
def admin_ai_questions_clear_all_api(request):
    """Clear all questions from the AI question bank."""
    count = AIQuestionBank.objects.count()
    AIQuestionBank.objects.all().delete()
    return JsonResponse({'status': 'success', 'message': f'Cleared {count} questions from AI Question Bank.'})

