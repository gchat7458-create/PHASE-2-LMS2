// static/js/admin_practice_test.js
// Complete admin practice test JS: sections, create/schedule forms (AJAX),
// manage questions by name, single + bulk question add, and Scheduled Tests edit/delete.
// Added: client-side search for tests table and scheduled tests table, with debounce
// and row-highlighting. Works with both search inputs present in template.

document.addEventListener("DOMContentLoaded", () => {
  const csrfToken = document.querySelector('[name=csrfmiddlewaretoken]')?.value || "";
  const urls = document.getElementById('practice-test-api-urls')?.dataset || {};

  // current selected test (id, title, domain)
  let currentTest = { id: "", title: "", domain: "" };

  // ---------- Toast helpers ----------
  const createToastContainer = () => {
    const container = document.createElement('div');
    container.className = 'toast-container';
    document.body.appendChild(container);
    return container;
  };
  const showToast = (message, type = 'success') => {
    const container = document.querySelector('.toast-container') || createToastContainer();
    const toast = document.createElement('div');
    toast.className = `toast ${type}`;
    toast.textContent = message;
    container.appendChild(toast);
    setTimeout(() => {
      toast.classList.add('fadeout');
      setTimeout(() => toast.remove(), 400);
    }, 3000);
  };

  // ---------- Utility helpers ----------
  const q = (sel, root = document) => root.querySelector(sel);
  const qa = (sel, root = document) => Array.from((root || document).querySelectorAll(sel));

  const parseFormErrors = (data) => {
    if (!data) return '';
    if (typeof data.error === 'string') {
      try {
        const parsed = JSON.parse(data.error);
        if (parsed && typeof parsed === 'object') {
          return Object.entries(parsed)
            .map(([k, arr]) => {
              const msgs = (arr || []).map(e => (e && e.message) ? e.message : JSON.stringify(e)).join(', ');
              return `${k}: ${msgs}`;
            })
            .join(' | ');
        }
      } catch (e) {
        return data.error;
      }
    }
    if (typeof data.error === 'object') {
      return JSON.stringify(data.error);
    }
    return data.error || '';
  };

  // OK FIX: match the single-underscore placeholder used in Django template
const fromTemplateWithTitle = (tmpl, title) =>
    (tmpl || "").replace('_TEST_TITLE_', encodeURIComponent(title));



  // ---------- Section toggles ----------
  const sections = {
    list: q('#list-section'),
    create: q('#create-section'),
    schedule: q('#schedule-section'),
    questions: q('#questions-section'),
  };

  const setActiveSection = (key) => {
    Object.entries(sections).forEach(([k, el]) => {
      if (!el) return;
      el.hidden = k !== key;
    });
    qa('.toggle-btn').forEach(btn => {
      if (btn.dataset.section === key) btn.classList.add('btn-active');
      else btn.classList.remove('btn-active');
    });
  };

  qa('.toggle-btn').forEach(btn => {
    btn.addEventListener('click', () => {
      if (btn.id === 'questions-tab' && btn.disabled) return;
      setActiveSection(btn.dataset.section);
      if (btn.dataset.section === 'questions' && currentTest.title) loadQuestions();
    });
  });

  // ---------- Select test ----------
  qa('.select-test-btn').forEach(btn => {
    btn.addEventListener('click', () => {
      currentTest.id = btn.dataset.id || '';
      currentTest.title = btn.dataset.testTitle || '';
      currentTest.domain = btn.dataset.domain || '';
      q('#q-title').textContent = `Questions for: ${currentTest.title}`;
      q('#q-subtitle').textContent = `Title: ${currentTest.title}`;
      const bulkTestNameInput = q('#bulk-test-name');
      if (bulkTestNameInput) bulkTestNameInput.value = currentTest.title;

      const qTab = q('#questions-tab');
      if (qTab) qTab.disabled = false;
      setActiveSection('questions');
      loadQuestions();
    });
  });

  // ---------- AJAX form helper ----------
  const wireAjaxForm = (selector, submitName) => {
    const form = q(selector);
    if (!form) return;
    form.addEventListener('submit', async (e) => {
      e.preventDefault();
      const formData = new FormData(form);
      if (submitName) formData.append(submitName, '1');
      try {
        const res = await fetch(form.action, {
          method: 'POST',
          headers: { 'X-CSRFToken': csrfToken },
          body: formData
        });
        const data = await res.json();
        if (res.ok) {
          showToast(data.message || 'OK Saved successfully!');
          form.reset();
          setTimeout(() => location.reload(), 600);
        } else {
          showToast(parseFormErrors(data) || data.error || 'ERROR Error occurred', 'error');
        }
      } catch (err) {
        console.error(err);
        showToast('ERROR Network error', 'error');
      }
    });
  };
  wireAjaxForm('#create-test-form', 'create_test');
  wireAjaxForm('#schedule-test-form', 'schedule_test');

  // ---------- QUESTIONS: load/list by NAME ----------
  const questionsTableBody = q('#questions-table tbody');

  async function loadQuestions() {
    if (!currentTest.title) return;
    if (!questionsTableBody) return;
    questionsTableBody.innerHTML = '<tr><td colspan="8">Loading…</td></tr>';
    try {
      const url = fromTemplateWithTitle(urls.questionsListUrlTemplate, currentTest.title);
      const res = await fetch(url, { headers: { 'X-Requested-With': 'XMLHttpRequest' } });

      let data;
      try {
        data = await res.json();
      } catch {
        data = { error: "Invalid JSON response." };
      }

      if (!res.ok) {
        const msg =
          data?.error ||
          (res.status === 400
            ? "WARNING Invalid or missing test name. Please ensure your test exists."
            : "WARNING Failed to load questions. Try again.");
        showToast(msg, "error");
        questionsTableBody.innerHTML =
          `<tr><td colspan="8">${escapeHtml(msg)}</td></tr>`;
        return;
      }

      if (!data.questions || data.questions.length === 0) {
        questionsTableBody.innerHTML = '<tr><td colspan="8">No questions yet.</td></tr>';
        return;
      }

      const rows = data.questions.map(qobj => {
        const td = v => `<td>${v == null ? '' : escapeHtml(String(v))}</td>`;
        const safeJSON = (obj) => {
          if (obj == null) return '';
          try { return escapeHtml(JSON.stringify(obj)); } catch { return escapeHtml(String(obj)); }
        };
        return `<tr data-qid="${qobj.id}">
  ${td(qobj.type)}
  ${td(qobj.question_text)}
  ${td(qobj.marks)}
  ${td(qobj.negative_mark)}
  ${td(safeJSON(qobj.options))}
  ${td(qobj.correct_answer)}
  ${td(safeJSON(qobj.expected_keywords))}
  ${td(qobj.min_characters)}
  <td>
    <button type="button" class="btn-small btn-edit-question" data-id="${qobj.id}">Edit</button>
    <button type="button" class="btn-small btn-delete-question" data-id="${qobj.id}">Delete</button>
  </td>
</tr>`;

      }).join('');
      questionsTableBody.innerHTML = rows;
    } catch (err) {
      console.error("LoadQuestions error:", err);
      showToast("ERROR Network or server error while loading questions.", "error");
      questionsTableBody.innerHTML =
        '<tr><td colspan="8">ERROR Network or server error.</td></tr>';
    }
  }

  // ---------- ADD single question ----------
  const singleForm = q('#single-question-form');
  if (singleForm) {
    singleForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      if (!currentTest.title) {
        showToast('Select a test first.', 'error');
        return;
      }

      const qType = singleForm.querySelector('select[name="type"]')?.value;
      const finalOptionsInput = q('#final-options');
      const finalCorrectInput = q('#final-correct-answer');

      if (qType === 'MCQ') {
        const optionInputs = Array.from(singleForm.querySelectorAll('.mcq-option-input'));
        const optionsList = optionInputs.map(inp => inp.value.trim()).filter(v => v.length > 0);

        if (optionsList.length < 2) {
          showToast('Please provide at least 2 non-empty options for MCQ.', 'error');
          return;
        }

        const checkedRadio = singleForm.querySelector('input[name="mcq_correct_option"]:checked');
        if (!checkedRadio) {
          showToast('Please select the correct option using the radio button.', 'error');
          return;
        }

        const correctRow = checkedRadio.closest('.mcq-opt-row');
        const correctVal = correctRow ? correctRow.querySelector('.mcq-option-input')?.value.trim() : '';

        if (!correctVal) {
          showToast('The selected correct option text cannot be empty.', 'error');
          return;
        }

        if (finalOptionsInput) finalOptionsInput.value = JSON.stringify(optionsList);
        if (finalCorrectInput) finalCorrectInput.value = correctVal;
      } else if (qType === 'TF') {
        if (finalOptionsInput) finalOptionsInput.value = JSON.stringify(["True", "False"]);
        const tfSel = q('#tf-correct-select');
        if (finalCorrectInput) finalCorrectInput.value = tfSel ? tfSel.value : "True";
      } else {
        if (finalOptionsInput) finalOptionsInput.value = "";
        if (finalCorrectInput) finalCorrectInput.value = "";
      }

      const formData = new FormData(singleForm);
      try {
        const url = fromTemplateWithTitle(urls.questionsAddUrlTemplate, currentTest.title);
        const res = await fetch(url, {
          method: 'POST',
          headers: { 'X-CSRFToken': csrfToken, 'X-Requested-With': 'XMLHttpRequest' },
          body: formData
        });
        const data = await res.json();
        if (res.ok) {
          showToast(data.message || 'OK Question added');
          singleForm.reset();
          loadQuestions();
        } else {
          showToast(parseFormErrors(data) || data.error || 'ERROR Failed to add', 'error');
        }
      } catch (err) {
        console.error(err);
        showToast('ERROR Network error', 'error');
      }
    });
  }

  // ---------- DYNAMIC QUESTION FORM (CODE/DESC/MCQ/TF fields) ----------
  const typeSelect = document.querySelector('#single-question-form select[name="type"]');
  const codingSection = document.querySelector('#coding-section');
  const descSection = document.querySelector('#desc-section');
  const mcqSection = document.querySelector('#mcq-section');
  const tfSection = document.querySelector('#tf-section');
  const addTestCaseBtn = document.querySelector('#add-test-case');
  const testCaseContainer = document.querySelector('#test-cases-container');
  const addMcqOptBtn = document.querySelector('#add-mcq-option');
  const mcqContainer = document.querySelector('#mcq-options-container');
  const removeImageBtn = document.querySelector('#remove-selected-image');
  const imageInput = document.querySelector('input[name="image"]');

  if (removeImageBtn && imageInput) {
    removeImageBtn.addEventListener('click', () => { imageInput.value = ''; });
  }

  if (typeSelect) {
    typeSelect.addEventListener('change', () => {
      const val = typeSelect.value;
      if (codingSection) codingSection.hidden = val !== 'CODE';
      if (descSection) descSection.hidden = val !== 'DESC';
      if (mcqSection) mcqSection.hidden = val !== 'MCQ';
      if (tfSection) tfSection.hidden = val !== 'TF';
    });
  }

  if (addMcqOptBtn && mcqContainer) {
    addMcqOptBtn.addEventListener('click', () => {
      const optionCount = mcqContainer.querySelectorAll('.mcq-opt-row').length + 1;
      const div = document.createElement('div');
      div.className = 'mcq-opt-row';
      div.innerHTML = `
        <input type="text" class="mcq-option-input" placeholder="Option ${optionCount}" />
        <label class="radio-label"><input type="radio" name="mcq_correct_option" /> Correct</label>
        <button type="button" class="action-btn delete btn-small remove-mcq-opt" title="Remove Option">×</button>
      `;
      mcqContainer.appendChild(div);
    });

    mcqContainer.addEventListener('click', (e) => {
      if (e.target.classList.contains('remove-mcq-opt')) {
        const row = e.target.closest('.mcq-opt-row');
        if (mcqContainer.querySelectorAll('.mcq-opt-row').length > 2) {
          row?.remove();
        } else {
          showToast('MCQ must have at least 2 options.', 'error');
        }
      }
    });
  }

  if (addTestCaseBtn && testCaseContainer) {
    let caseIndex = 1;
    addTestCaseBtn.addEventListener('click', () => {
      const div = document.createElement('div');
      div.className = 'test-case-row';
      div.innerHTML = `
        <input type="text" name="test_input_${caseIndex}" placeholder="Input" />
        <input type="text" name="test_output_${caseIndex}" placeholder="Expected Output" />
        <button type="button" class="btn-small remove-test-case">Remove</button>
      `;
      testCaseContainer.appendChild(div);
      caseIndex++;
    });

    testCaseContainer.addEventListener('click', (e) => {
      if (e.target.classList.contains('remove-test-case')) {
        e.target.closest('.test-case-row')?.remove();
      }
    });
  }

  // ---------- BULK upload ----------
  const bulkForm = q('#bulk-upload-form');
  const bulkProgress = q('#bulk-progress');
  if (bulkForm) {
    bulkForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      if (!currentTest.title) { showToast('Select a test first.', 'error'); return; }

      if (bulkProgress) bulkProgress.textContent = 'Uploading…';
      try {
        const formData = new FormData(bulkForm);
        if (!formData.get('test_name')) formData.set('test_name', currentTest.title);

        const res = await fetch(bulkForm.action, {
          method: 'POST',
          headers: { 'X-Requested-With': 'XMLHttpRequest', 'X-CSRFToken': csrfToken },
          body: formData
        });
        const data = await res.json();
        if (res.ok) {
          const msg = `OK Uploaded ${data.created || 0} rows. Skipped ${data.skipped || 0}.`;
          showToast(msg);
          if (bulkProgress) bulkProgress.textContent = msg;
          loadQuestions();
          bulkForm.reset();
        } else {
          const err = parseFormErrors(data) || data.error || 'Upload failed';
          showToast(err, 'error');
          if (bulkProgress) bulkProgress.textContent = err;
        }
      } catch (err) {
        console.error(err);
        showToast('ERROR Network error', 'error');
        if (bulkProgress) bulkProgress.textContent = 'Network error.';
      }
    });
  }

  // ---------- Format help modal ----------
  const formatModal = q('#formatHelpModal');
  const modalBackdrop = q('#modalBackdrop');
  const openFormat = () => { if (formatModal && modalBackdrop) { formatModal.hidden = false; modalBackdrop.hidden = false; } };
  const closeFormat = () => {
    qa('.modal').forEach(m => m.hidden = true);
    if (modalBackdrop) modalBackdrop.hidden = true;
  };
  q('#open-format-help')?.addEventListener('click', openFormat);
  q('#open-format-help-2')?.addEventListener('click', openFormat);
  qa('[data-close]').forEach(el => el.addEventListener('click', closeFormat));
  if (modalBackdrop) modalBackdrop.addEventListener('click', closeFormat);

  // ---------- UTIL: escape HTML ----------
  function escapeHtml(unsafe) {
    if (unsafe == null) return '';
    return String(unsafe)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#039;");
  }

  // ---------- PRACTICE TESTS: Edit (fetch detail / prefill), Update, Delete ----------
  const testDetailBase = urls.testDetailBase || "/practicetest/admin/practice-tests/";
  const testUpdateBase = urls.testUpdateBase || "/practicetest/admin/practice-tests/";
  const testDeleteBase = urls.testDeleteBase || "/practicetest/admin/practice-tests/";

  // Open Edit Practice Test Modal
  document.addEventListener('click', async (ev) => {
    const editBtn = ev.target.closest('.btn-edit-test');
    if (!editBtn) return;
    const testId = editBtn.dataset.id;
    if (!testId) { showToast('Missing test ID', 'error'); return; }

    // Pre-fill from data attributes immediately for instant responsiveness
    if (q('#edit-test-id')) q('#edit-test-id').value = testId;
    if (q('#edit-test-title')) q('#edit-test-title').value = editBtn.dataset.title || '';
    if (q('#edit-test-domain')) q('#edit-test-domain').value = editBtn.dataset.domainId || '';
    if (q('#edit-test-max-marks')) q('#edit-test-max-marks').value = editBtn.dataset.maxMarks || '';
    if (q('#edit-test-passing-marks')) q('#edit-test-passing-marks').value = editBtn.dataset.passingMarks || '';
    if (q('#edit-test-duration')) q('#edit-test-duration').value = editBtn.dataset.duration || '';

    const editTestModal = q('#editPracticeTestModal');
    if (editTestModal && modalBackdrop) {
      editTestModal.hidden = false;
      modalBackdrop.hidden = false;
    }

    // Also fetch fresh detail from server
    try {
      const res = await fetch(`${testDetailBase}${testId}/detail/`, {
        method: 'GET',
        headers: { 'Accept': 'application/json' }
      });
      if (res.ok) {
        const data = await res.json();
        if (data && data.test) {
          const t = data.test;
          if (q('#edit-test-title')) q('#edit-test-title').value = t.title || '';
          if (q('#edit-test-domain')) q('#edit-test-domain').value = t.domain_id || '';
          if (q('#edit-test-max-marks')) q('#edit-test-max-marks').value = t.max_marks ?? '';
          if (q('#edit-test-passing-marks')) q('#edit-test-passing-marks').value = t.passing_marks ?? '';
          if (q('#edit-test-duration')) q('#edit-test-duration').value = t.duration_minutes ?? '';
        }
      }
    } catch (err) {
      console.warn('Could not refresh test details from server:', err);
    }
  });

  // Submit Edit Practice Test Form
  const editPracticeTestForm = q('#edit-practice-test-form');
  if (editPracticeTestForm) {
    editPracticeTestForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      const testId = q('#edit-test-id')?.value;
      if (!testId) { showToast('Missing test ID', 'error'); return; }

      const formData = new FormData(editPracticeTestForm);
      try {
        const res = await fetch(`${testUpdateBase}${testId}/update/`, {
          method: 'POST',
          headers: { 'X-CSRFToken': csrfToken, 'Accept': 'application/json' },
          body: formData
        });
        const data = await res.json();
        if (!res.ok) {
          const errMsg = parseFormErrors(data) || data.error || 'Failed to update practice test';
          showToast(errMsg, 'error');
          return;
        }

        const t = data.test;
        if (t) {
          // Update row in table
          const row = document.getElementById(`test-row-${testId}`) || document.querySelector(`tr[data-test-id="${testId}"]`);
          if (row) {
            const titleEl = row.querySelector('.col-title strong') || row.querySelector('td:nth-child(1) strong') || row.querySelector('td:nth-child(1)');
            if (titleEl) titleEl.textContent = t.title;

            const domainEl = row.querySelector('.col-domain') || row.querySelector('td:nth-child(2)');
            if (domainEl) domainEl.textContent = t.domain_name;

            const maxMarksEl = row.querySelector('.col-max-marks') || row.querySelector('td:nth-child(3)');
            if (maxMarksEl) maxMarksEl.textContent = t.max_marks;

            const passMarksEl = row.querySelector('.col-passing-marks') || row.querySelector('td:nth-child(4)');
            if (passMarksEl) passMarksEl.textContent = t.passing_marks;

            const durationEl = row.querySelector('.col-duration') || row.querySelector('td:nth-child(5)');
            if (durationEl) durationEl.textContent = `${t.duration_minutes} mins`;

            // Update buttons datasets
            const manageBtn = row.querySelector('.select-test-btn');
            if (manageBtn) manageBtn.dataset.testTitle = t.title;

            const editBtn = row.querySelector('.btn-edit-test');
            if (editBtn) {
              editBtn.dataset.title = t.title;
              editBtn.dataset.domainId = t.domain_id;
              editBtn.dataset.domainName = t.domain_name;
              editBtn.dataset.maxMarks = t.max_marks;
              editBtn.dataset.passingMarks = t.passing_marks;
              editBtn.dataset.duration = t.duration_minutes;
            }

            const delBtn = row.querySelector('.btn-delete-test');
            if (delBtn) delBtn.dataset.title = t.title;
          }

          // If current test was selected, keep title in sync
          if (currentTest && currentTest.title === t.old_title) {
            currentTest.title = t.title;
            const qTitle = q('#q-title');
            if (qTitle) qTitle.textContent = `Questions for: ${currentTest.title}`;
            const qSubtitle = q('#q-subtitle');
            if (qSubtitle) qSubtitle.textContent = `Title: ${currentTest.title}`;
          }

          // Update any schedule dropdowns containing this test
          qa(`select[name="practice_test"] option[value="${testId}"]`).forEach(opt => {
            opt.textContent = t.title;
          });
        }

        const editModal = q('#editPracticeTestModal');
        if (editModal && modalBackdrop) {
          editModal.hidden = true;
          modalBackdrop.hidden = true;
        }

        showToast(data.message || 'Practice test updated successfully');
      } catch (err) {
        console.error(err);
        showToast('Network error while updating test', 'error');
      }
    });
  }

  // Delete Practice Test
  document.addEventListener('click', async (ev) => {
    const delBtn = ev.target.closest('.btn-delete-test');
    if (!delBtn) return;
    const testId = delBtn.dataset.id;
    const testTitle = delBtn.dataset.title || 'this test';
    if (!testId) { showToast('Missing test ID', 'error'); return; }

    if (!confirm(`Are you sure you want to delete practice test "${testTitle}"? This will delete associated questions and schedules.`)) {
      return;
    }

    try {
      const res = await fetch(`${testDeleteBase}${testId}/delete/`, {
        method: 'POST',
        headers: { 'X-CSRFToken': csrfToken, 'Accept': 'application/json' },
      });
      const data = await res.json();
      if (!res.ok) {
        showToast(data.error || 'Failed to delete practice test', 'error');
        return;
      }

      const row = document.getElementById(`test-row-${testId}`) || document.querySelector(`tr[data-test-id="${testId}"]`);
      if (row) row.remove();

      qa(`select[name="practice_test"] option[value="${testId}"]`).forEach(opt => opt.remove());

      showToast(data.message || 'Practice test deleted successfully');
    } catch (err) {
      console.error(err);
      showToast('Network error while deleting test', 'error');
    }
  });

  // ─── AI QUESTION GENERATOR FOR PRACTICE TESTS ─────────────────────────────
  const importAiQuestionsUrlTemplate = urls.importAiQuestions || '/practicetest/admin/practice-tests/_TEST_ID_/import-ai-questions/';
  const aiBankSummaryUrl = urls.aiBankSummary || '/exam/admin/ai-bank-summary/';

  let aiSummaryCache = null;

  async function openAIFetchModal(testId, testTitle = '', testDomain = '') {
    const modal = q('#aiQuestionModal');
    const viewContainer = q('#ai-modal-view-container');
    if (!modal || !viewContainer) return;

    // Show modal and backdrop
    modal.hidden = false;
    if (modalBackdrop) modalBackdrop.hidden = false;

    // Fetch AI bank summary if not cached
    let summary = aiSummaryCache || { total_questions: 0, topics: [], global_difficulty: {}, topic_breakdown: {} };
    if (!aiSummaryCache && aiBankSummaryUrl) {
      try {
        const sr = await fetch(aiBankSummaryUrl, { credentials: 'same-origin' });
        if (sr.ok) {
          const sd = await sr.json();
          if (sd.status === 'success') {
            summary = sd;
            aiSummaryCache = sd;
          }
        }
      } catch (e) {
        console.warn('Failed to fetch AI bank summary:', e);
      }
    }

    // Modal state
    const currentConfig = {
      topic: 'all',
      easy_count: 3,
      medium_count: 5,
      hard_count: 2,
    };
    let generatedQuestions = [];
    let selectedQuestionIds = new Set();

    // ─────────────────────────────────────────────────────────────
    // View 1: Configuration (Easy, Medium, Hard Counts & Topic)
    // ─────────────────────────────────────────────────────────────
    function renderConfigView() {
      viewContainer.innerHTML = '';

      const titleWrap = document.createElement('div');
      titleWrap.style.marginBottom = '18px';
      titleWrap.innerHTML = `
        <div style="display:flex; align-items:center; gap:12px; margin-bottom:8px;">
          <div style="background:linear-gradient(135deg, #008037 0%, #00a847 100%); color:#fff; width:40px; height:40px; border-radius:10px; display:flex; align-items:center; justify-content:center; font-size:20px; box-shadow:0 3px 10px rgba(0,128,55,0.25);">✨</div>
          <div>
            <h3 style="margin:0; font-size:1.25rem; font-weight:700; color:var(--text-main, #1e293b);">Generate AI Questions</h3>
            <p style="margin:2px 0 0; font-size:0.85rem; color:#64748b;">Target Practice Test: <strong style="color:#008037;">${escapeHtml(testTitle || 'Practice Test')}</strong> &bull; Domain: <span>${escapeHtml(testDomain || 'General')}</span></p>
          </div>
        </div>
        <div style="background:linear-gradient(135deg, rgba(0,128,55,0.06) 0%, rgba(99,102,241,0.06) 100%); border:1px solid rgba(0,128,55,0.18); border-radius:10px; padding:10px 14px; display:flex; justify-content:space-between; align-items:center; font-size:13px; color:#006028;">
          <span style="display:flex; align-items:center; gap:8px;">
            <span style="font-size:16px;">⚡</span>
            <span><strong>Atom Cognitive AI Engine</strong> &bull; Real-Time Question Generation</span>
          </span>
          <span style="background:#dcfce7; color:#15803d; padding:2px 10px; border-radius:999px; font-weight:700; font-size:11px;">GPT-4o Synthesis</span>
        </div>
      `;
      viewContainer.appendChild(titleWrap);

      const form = document.createElement('form');
      form.id = 'aiConfigForm';
      form.autocomplete = 'off';

      // 1. Topic Dropdown
      const topicGroup = document.createElement('div');
      topicGroup.style.marginBottom = '16px';
      const topicLabel = document.createElement('label');
      topicLabel.style.display = 'block';
      topicLabel.style.fontWeight = '700';
      topicLabel.style.marginBottom = '6px';
      topicLabel.style.fontSize = '13px';
      topicLabel.textContent = 'Topic / Question Bank Domain:';
      topicGroup.appendChild(topicLabel);

      const topicSelect = document.createElement('select');
      topicSelect.style.width = '100%';
      topicSelect.style.padding = '9px 12px';
      topicSelect.style.border = '1px solid var(--table-border, #e2e8f0)';
      topicSelect.style.borderRadius = '8px';
      topicSelect.style.fontSize = '14px';
      topicSelect.style.background = 'var(--card-bg, #fff)';
      topicSelect.style.fontWeight = '600';

      const optAll = document.createElement('option');
      optAll.value = 'all';
      optAll.textContent = 'All Topics (Comprehensive Synthesis)';
      topicSelect.appendChild(optAll);

      let topicMatched = false;
      const normDomain = (testDomain || '').trim().toLowerCase();

      (summary.topics || []).forEach(t => {
        const opt = document.createElement('option');
        opt.value = t.topic;
        opt.textContent = t.topic;
        if (normDomain && t.topic.toLowerCase().includes(normDomain) && !topicMatched) {
          opt.selected = true;
          topicMatched = true;
          currentConfig.topic = t.topic;
        }
        topicSelect.appendChild(opt);
      });

      if (currentConfig.topic && currentConfig.topic !== 'all') {
        topicSelect.value = currentConfig.topic;
      }
      topicGroup.appendChild(topicSelect);
      form.appendChild(topicGroup);

      // 2. Difficulty Breakdown Inputs (Easy, Medium, Hard)
      const diffSection = document.createElement('div');
      diffSection.style.marginBottom = '16px';

      const diffSecHeader = document.createElement('div');
      diffSecHeader.style.display = 'flex';
      diffSecHeader.style.justifyContent = 'space-between';
      diffSecHeader.style.alignItems = 'center';
      diffSecHeader.style.marginBottom = '8px';
      diffSecHeader.innerHTML = `
        <label style="font-weight:700; font-size:13px; margin:0;">Difficulty Breakdown (How many of each):</label>
        <span id="aiLiveTotal" style="font-size:12px; font-weight:700; background:#f1f5f9; padding:2px 8px; border-radius:12px; color:#008037;">Total: 10 Qs</span>
      `;
      diffSection.appendChild(diffSecHeader);

      const cardsRow = document.createElement('div');
      cardsRow.style.display = 'grid';
      cardsRow.style.gridTemplateColumns = 'repeat(3, 1fr)';
      cardsRow.style.gap = '12px';

      // Easy Card
      const easyCard = document.createElement('div');
      easyCard.style.cssText = 'background:#f0fdf4; border:1px solid #bbf7d0; border-radius:10px; padding:12px; text-align:center;';
      easyCard.innerHTML = `
        <div style="font-size:12px; font-weight:700; color:#15803d; margin-bottom:4px;">🟢 Easy</div>
        <div style="font-size:11px; color:#166534; font-weight:600; margin-bottom:6px;">Basic &amp; Fundamentals</div>
        <input type="number" id="easyCountInput" min="0" max="200" value="${currentConfig.easy_count}"
          style="width:100%; text-align:center; font-size:16px; font-weight:700; padding:6px; border:1.5px solid #86efac; border-radius:8px; background:#ffffff; color:#14532d;">
      `;
      cardsRow.appendChild(easyCard);

      // Medium Card
      const medCard = document.createElement('div');
      medCard.style.cssText = 'background:#fefce8; border:1px solid #fef08a; border-radius:10px; padding:12px; text-align:center;';
      medCard.innerHTML = `
        <div style="font-size:12px; font-weight:700; color:#a16207; margin-bottom:4px;">🟡 Medium</div>
        <div style="font-size:11px; color:#854d0e; font-weight:600; margin-bottom:6px;">Application &amp; Logic</div>
        <input type="number" id="medCountInput" min="0" max="200" value="${currentConfig.medium_count}"
          style="width:100%; text-align:center; font-size:16px; font-weight:700; padding:6px; border:1.5px solid #fde047; border-radius:8px; background:#ffffff; color:#713f12;">
      `;
      cardsRow.appendChild(medCard);

      // Hard Card
      const hardCard = document.createElement('div');
      hardCard.style.cssText = 'background:#fef2f2; border:1px solid #fecaca; border-radius:10px; padding:12px; text-align:center;';
      hardCard.innerHTML = `
        <div style="font-size:12px; font-weight:700; color:#b91c1c; margin-bottom:4px;">🔴 Hard</div>
        <div style="font-size:11px; color:#991b1b; font-weight:600; margin-bottom:6px;">Advanced &amp; Analysis</div>
        <input type="number" id="hardCountInput" min="0" max="200" value="${currentConfig.hard_count}"
          style="width:100%; text-align:center; font-size:16px; font-weight:700; padding:6px; border:1.5px solid #fca5a5; border-radius:8px; background:#ffffff; color:#7f1d1d;">
      `;
      cardsRow.appendChild(hardCard);
      diffSection.appendChild(cardsRow);
      form.appendChild(diffSection);

      const easyInp = form.querySelector('#easyCountInput');
      const medInp = form.querySelector('#medCountInput');
      const hardInp = form.querySelector('#hardCountInput');
      const totalBadge = diffSecHeader.querySelector('#aiLiveTotal');

      function updateLiveTotal() {
        const e = Math.max(0, parseInt(easyInp.value, 10) || 0);
        const m = Math.max(0, parseInt(medInp.value, 10) || 0);
        const h = Math.max(0, parseInt(hardInp.value, 10) || 0);
        const tot = e + m + h;
        totalBadge.textContent = `Total: ${tot} Qs`;
        if (tot === 0) {
          totalBadge.style.color = '#ef4444';
        } else {
          totalBadge.style.color = '#008037';
        }
      }

      easyInp.addEventListener('input', updateLiveTotal);
      medInp.addEventListener('input', updateLiveTotal);
      hardInp.addEventListener('input', updateLiveTotal);

      updateLiveTotal();

      // Submit Button: Generate & Preview
      const submitBtn = document.createElement('button');
      submitBtn.type = 'submit';
      submitBtn.className = 'add-btn';
      submitBtn.style.cssText = 'background:linear-gradient(135deg, #008037 0%, #00a847 100%); border:none; color:#fff; font-weight:700; font-size:14px; padding:12px 20px; border-radius:10px; box-shadow:0 3px 10px rgba(0,128,55,0.3); cursor:pointer; width:100%; margin-top:8px; display:flex; align-items:center; justify-content:center; gap:8px;';
      submitBtn.innerHTML = '✨ Generate AI Questions (Preview &amp; Approve)';
      form.appendChild(submitBtn);

      form.onsubmit = async (e) => {
        e.preventDefault();
        const topic = topicSelect.value;
        const eCount = Math.max(0, parseInt(easyInp.value, 10) || 0);
        const mCount = Math.max(0, parseInt(medInp.value, 10) || 0);
        const hCount = Math.max(0, parseInt(hardInp.value, 10) || 0);

        if (eCount + mCount + hCount === 0) {
          showToast('Please specify at least 1 question for Easy, Medium, or Hard.', 'error');
          return;
        }

        currentConfig.topic = topic;
        currentConfig.easy_count = eCount;
        currentConfig.medium_count = mCount;
        currentConfig.hard_count = hCount;

        await fetchAndPreviewQuestions(submitBtn);
      };

      viewContainer.appendChild(form);
    }

    // ─────────────────────────────────────────────────────────────
    // Fetch Preview API (Reusable for Generate and Regenerate)
    // ─────────────────────────────────────────────────────────────
    async function fetchAndPreviewQuestions(triggerBtn = null) {
      if (triggerBtn) {
        triggerBtn.disabled = true;
        triggerBtn.innerHTML = '✨ AI is synthesizing questions...';
      }

      try {
        const endpoint = importAiQuestionsUrlTemplate.replace('_TEST_ID_', encodeURIComponent(testId));
        const res = await fetch(endpoint, {
          method: 'POST',
          credentials: 'same-origin',
          headers: {
            'Content-Type': 'application/json',
            'X-CSRFToken': csrfToken,
          },
          body: JSON.stringify({
            action: 'preview',
            topic: currentConfig.topic,
            easy_count: currentConfig.easy_count,
            medium_count: currentConfig.medium_count,
            hard_count: currentConfig.hard_count,
          }),
        });

        const d = await res.json();
        if (d.status === 'success' && Array.isArray(d.questions) && d.questions.length > 0) {
          generatedQuestions = d.questions;
          selectedQuestionIds = new Set(d.questions.map(q => q.id));
          renderReviewView(d.counts || {});
        } else {
          showToast(d.message || 'No matching questions found in AI bank.', 'error');
          if (triggerBtn) {
            triggerBtn.disabled = false;
            triggerBtn.innerHTML = '✨ Generate AI Questions (Preview &amp; Approve)';
          }
        }
      } catch (err) {
        showToast('Network error while generating questions: ' + err.message, 'error');
        if (triggerBtn) {
          triggerBtn.disabled = false;
          triggerBtn.innerHTML = '✨ Generate AI Questions (Preview &amp; Approve)';
        }
      }
    }

    // ─────────────────────────────────────────────────────────────
    // View 2: Review, Approve & Regenerate View
    // ─────────────────────────────────────────────────────────────
    function renderReviewView(counts = {}) {
      viewContainer.innerHTML = '';

      const reviewHeader = document.createElement('div');
      reviewHeader.style.marginBottom = '14px';
      reviewHeader.innerHTML = `
        <div style="display:flex; justify-content:space-between; align-items:flex-start; gap:12px; margin-bottom:8px; flex-wrap:wrap;">
          <div>
            <h3 style="margin:0; font-size:1.25rem; font-weight:700; color:var(--text-main, #1e293b); display:flex; align-items:center; gap:8px;">
              <span>Review Generated AI Questions</span>
              <span style="font-size:12px; font-weight:700; background:#dcfce7; color:#15803d; padding:2px 8px; border-radius:12px;">${generatedQuestions.length} Generated</span>
            </h3>
            <p style="margin:3px 0 0; font-size:0.85rem; color:#64748b;">
              ✨ Synthesized custom questions for <strong style="color:#008037;">${escapeHtml(currentConfig.topic === 'all' ? 'Comprehensive Assessment' : currentConfig.topic)}</strong> &bull;
              Practice Test: <strong>${escapeHtml(testTitle || 'Practice Test')}</strong>
            </p>
          </div>
          <div style="display:flex; gap:6px;">
            <button type="button" id="aiRegenBtn"
              style="display:inline-flex; align-items:center; gap:6px; padding:6px 14px; font-size:12px; font-weight:700; background:#e0f2fe; color:#0369a1; border:1px solid #bae6fd; border-radius:8px; cursor:pointer; transition:background 0.15s;">
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><path d="M21.5 2v6h-6M21.34 15.57a10 10 0 1 1-.57-8.38l5.67-5.67"/></svg>
              Regenerate
            </button>
            <button type="button" id="aiBackConfigBtn"
              style="padding:6px 12px; font-size:12px; font-weight:700; background:#f1f5f9; color:#475569; border:1px solid #cbd5e1; border-radius:8px; cursor:pointer;">
              &larr; Adjust Counts
            </button>
          </div>
        </div>

        <div style="background:#f8fafc; border:1px solid #e2e8f0; border-radius:10px; padding:8px 12px; display:flex; justify-content:space-between; align-items:center; font-size:12px; color:#475569; flex-wrap:wrap; gap:8px;">
          <div style="display:flex; gap:12px; align-items:center;">
            <label style="display:flex; align-items:center; gap:6px; cursor:pointer; font-weight:700;">
              <input type="checkbox" id="aiSelectAll" checked style="width:16px; height:16px; accent-color:#008037; cursor:pointer;">
              Select All
            </label>
            <span id="aiSelectionCounter" style="color:#008037; font-weight:700;">${selectedQuestionIds.size} of ${generatedQuestions.length} selected</span>
          </div>
          <div style="display:flex; gap:8px;">
            <span style="font-size:11px; font-weight:700; background:#dcfce7; color:#15803d; padding:2px 8px; border-radius:10px;">🟢 ${counts.easy || 0} Easy</span>
            <span style="font-size:11px; font-weight:700; background:#fef3c7; color:#b45309; padding:2px 8px; border-radius:10px;">🟡 ${counts.medium || 0} Medium</span>
            <span style="font-size:11px; font-weight:700; background:#fee2e2; color:#b91c1c; padding:2px 8px; border-radius:10px;">🔴 ${counts.hard || 0} Hard</span>
          </div>
        </div>
      `;
      viewContainer.appendChild(reviewHeader);

      // Question Cards Scroll Area
      const questionsList = document.createElement('div');
      questionsList.style.cssText = 'max-height:50vh; overflow-y:auto; display:flex; flex-direction:column; gap:10px; margin-bottom:14px; padding-right:4px;';

      generatedQuestions.forEach((qItem, idx) => {
        const card = document.createElement('div');
        const isSelected = selectedQuestionIds.has(qItem.id);
        card.style.cssText = `background:#ffffff; border:1.5px solid ${isSelected ? '#86efac' : '#e2e8f0'}; border-radius:12px; padding:12px 16px; box-shadow:0 1px 4px rgba(0,0,0,0.04); transition:all 0.15s;`;

        const diffMeta = {
          easy: { bg: '#dcfce7', text: '#15803d', label: '🟢 Easy' },
          medium: { bg: '#fef3c7', text: '#b45309', label: '🟡 Medium' },
          hard: { bg: '#fee2e2', text: '#b91c1c', label: '🔴 Hard' },
        }[qItem.difficulty] || { bg: '#f1f5f9', text: '#475569', label: qItem.difficulty };

        // Options rendering
        let optsHtml = '';
        if (Array.isArray(qItem.options) && qItem.options.length > 0) {
          optsHtml = `
            <div style="display:grid; grid-template-columns:repeat(auto-fit, minmax(220px, 1fr)); gap:6px; margin-top:8px;">
              ${qItem.options.map(opt => {
                const optStr = String(opt);
                const isCorrect = String(qItem.correct_answer || '').trim().toLowerCase() === optStr.trim().toLowerCase();
                return `
                  <div style="font-size:12.5px; padding:6px 10px; border-radius:6px; border:1px solid ${isCorrect ? '#86efac' : '#e2e8f0'}; background:${isCorrect ? '#f0fdf4' : '#f8fafc'}; color:${isCorrect ? '#15803d' : '#334155'}; font-weight:${isCorrect ? '700' : '500'}; display:flex; justify-content:space-between; align-items:center;">
                    <span>${escapeHtml(optStr)}</span>
                    ${isCorrect ? '<span style="font-size:11px; background:#dcfce7; color:#15803d; padding:1px 6px; border-radius:999px;">✓ Correct</span>' : ''}
                  </div>
                `;
              }).join('')}
            </div>
          `;
        } else if (qItem.correct_answer) {
          optsHtml = `
            <div style="margin-top:6px; font-size:12.5px; color:#15803d; font-weight:700;">
              Correct Answer: <span style="background:#f0fdf4; border:1px solid #bbf7d0; padding:2px 8px; border-radius:6px;">${escapeHtml(String(qItem.correct_answer))}</span>
            </div>
          `;
        }

        card.innerHTML = `
          <div style="display:flex; justify-content:space-between; align-items:center; gap:8px;">
            <div style="display:flex; align-items:center; gap:8px;">
              <input type="checkbox" class="ai-q-checkbox" data-qid="${qItem.id}" ${isSelected ? 'checked' : ''}
                style="width:16px; height:16px; accent-color:#008037; cursor:pointer;">
              <span style="font-size:12px; font-weight:700; color:#64748b;">#${idx + 1}</span>
              <span style="font-size:11px; font-weight:700; background:${diffMeta.bg}; color:${diffMeta.text}; padding:2px 8px; border-radius:999px;">
                ${diffMeta.label}
              </span>
              <span style="font-size:11px; font-weight:600; background:#f1f5f9; color:#475569; padding:2px 6px; border-radius:4px;">
                ${qItem.type || 'MCQ'}
              </span>
            </div>
            <span style="font-size:11px; font-weight:700; color:#64748b;">${qItem.marks || 1} Mark</span>
          </div>

          <div style="font-size:13.5px; font-weight:600; color:#1e293b; margin:8px 0 4px 24px; line-height:1.45;">
            ${escapeHtml(qItem.question_text || '')}
          </div>

          <div style="margin-left:24px;">
            ${optsHtml}
          </div>

          ${qItem.explanation ? `
            <div style="margin:8px 0 0 24px; font-size:11.5px; color:#64748b; background:#f8fafc; border-left:3px solid #008037; padding:4px 8px; border-radius:0 6px 6px 0;">
              💡 <em>${escapeHtml(qItem.explanation)}</em>
            </div>
          ` : ''}
        `;

        const chk = card.querySelector('.ai-q-checkbox');
        chk.addEventListener('change', () => {
          if (chk.checked) {
            selectedQuestionIds.add(qItem.id);
            card.style.borderColor = '#86efac';
          } else {
            selectedQuestionIds.delete(qItem.id);
            card.style.borderColor = '#e2e8f0';
          }
          updateSelectionCounter();
        });

        questionsList.appendChild(card);
      });
      viewContainer.appendChild(questionsList);

      // Bottom Action Bar
      const bottomBar = document.createElement('div');
      bottomBar.style.cssText = 'border-top:1px solid #e2e8f0; padding-top:12px; display:flex; justify-content:space-between; align-items:center; gap:10px; flex-wrap:wrap;';
      bottomBar.innerHTML = `
        <div style="display:flex; gap:8px;">
          <button type="button" id="aiBackSettingsBottom"
            style="padding:8px 14px; font-size:13px; font-weight:700; background:#f1f5f9; color:#475569; border:1px solid #cbd5e1; border-radius:8px; cursor:pointer;">
            &larr; Back to Settings
          </button>
          <button type="button" id="aiRegenBottom"
            style="display:inline-flex; align-items:center; gap:6px; padding:8px 14px; font-size:13px; font-weight:700; background:#e0f2fe; color:#0369a1; border:1px solid #bae6fd; border-radius:8px; cursor:pointer;">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><path d="M21.5 2v6h-6M21.34 15.57a10 10 0 1 1-.57-8.38l5.67-5.67"/></svg>
            Regenerate
          </button>
        </div>
        <button type="button" id="aiApproveSubmitBtn"
          style="display:inline-flex; align-items:center; gap:8px; background:#008037; border:none; color:#ffffff; font-weight:700; font-size:14px; padding:10px 22px; border-radius:10px; box-shadow:0 3px 10px rgba(0,128,55,0.3); cursor:pointer;">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3"><polyline points="20 6 9 17 4 12"/></svg>
          <span id="aiApproveBtnText">Approve &amp; Add (${selectedQuestionIds.size}) Questions to Practice Test</span>
        </button>
      `;
      viewContainer.appendChild(bottomBar);

      // Event handlers
      const selectAllChk = reviewHeader.querySelector('#aiSelectAll');
      const counterEl = reviewHeader.querySelector('#aiSelectionCounter');
      const approveBtnText = bottomBar.querySelector('#aiApproveBtnText');
      const approveSubmitBtn = bottomBar.querySelector('#aiApproveSubmitBtn');

      function updateSelectionCounter() {
        const count = selectedQuestionIds.size;
        counterEl.textContent = `${count} of ${generatedQuestions.length} selected for approval`;
        approveBtnText.textContent = `Approve & Add (${count}) Questions to Practice Test`;
        selectAllChk.checked = (count === generatedQuestions.length && count > 0);
        if (count === 0) {
          approveSubmitBtn.style.opacity = '0.5';
        } else {
          approveSubmitBtn.style.opacity = '1';
        }
      }

      selectAllChk.addEventListener('change', () => {
        const checked = selectAllChk.checked;
        const allBoxes = questionsList.querySelectorAll('.ai-q-checkbox');
        allBoxes.forEach(b => {
          b.checked = checked;
          const qid = b.dataset.qid;
          const parentCard = b.closest('div[style*="border-radius"]');
          if (checked) {
            selectedQuestionIds.add(qid);
            if (parentCard) parentCard.style.borderColor = '#86efac';
          } else {
            selectedQuestionIds.delete(qid);
            if (parentCard) parentCard.style.borderColor = '#e2e8f0';
          }
        });
        updateSelectionCounter();
      });

      // Back buttons
      reviewHeader.querySelector('#aiBackConfigBtn').onclick = () => renderConfigView();
      bottomBar.querySelector('#aiBackSettingsBottom').onclick = () => renderConfigView();

      // Regenerate buttons
      const doRegen = async (btn) => {
        btn.disabled = true;
        btn.innerHTML = '⏳ Sampling...';
        await fetchAndPreviewQuestions(null);
      };
      reviewHeader.querySelector('#aiRegenBtn').onclick = (e) => doRegen(e.currentTarget);
      bottomBar.querySelector('#aiRegenBottom').onclick = (e) => doRegen(e.currentTarget);

      // Approve & Commit
      approveSubmitBtn.onclick = async () => {
        if (selectedQuestionIds.size === 0) {
          showToast('Please select at least one question to approve and import.', 'error');
          return;
        }

        approveSubmitBtn.disabled = true;
        approveSubmitBtn.innerHTML = '⏳ Adding questions to practice test...';

        try {
          const endpoint = importAiQuestionsUrlTemplate.replace('_TEST_ID_', encodeURIComponent(testId));
          const res = await fetch(endpoint, {
            method: 'POST',
            credentials: 'same-origin',
            headers: {
              'Content-Type': 'application/json',
              'X-CSRFToken': csrfToken,
            },
            body: JSON.stringify({
              action: 'import',
              question_ids: Array.from(selectedQuestionIds),
            }),
          });
          const d = await res.json();
          if (d.status === 'success') {
            showToast(d.message || 'Questions added successfully!');
            modal.hidden = true;
            if (modalBackdrop) modalBackdrop.hidden = true;

            // If we are currently on the questions section or list, refresh
            currentTest.id = testId;
            currentTest.title = testTitle;
            currentTest.domain = testDomain;
            q('#q-title').textContent = `Questions for: ${currentTest.title}`;
            q('#q-subtitle').textContent = `Title: ${currentTest.title}`;
            loadQuestions();
          } else {
            showToast(d.message || 'Failed to import approved questions', 'error');
            approveSubmitBtn.disabled = false;
            updateSelectionCounter();
          }
        } catch (err) {
          showToast('Network error while approving questions: ' + err.message, 'error');
          approveSubmitBtn.disabled = false;
          updateSelectionCounter();
        }
      };

      updateSelectionCounter();
    }

    // Start with Config view
    renderConfigView();
  }

  // Click handler for AI Question buttons
  document.addEventListener('click', (ev) => {
    const aiBtn = ev.target.closest('.btn-ai-questions');
    if (!aiBtn) return;

    let testId = aiBtn.dataset.id || currentTest.id;
    let testTitle = aiBtn.dataset.title || currentTest.title;
    let testDomain = aiBtn.dataset.domain || currentTest.domain;

    if (!testId && currentTest.id) {
      testId = currentTest.id;
      testTitle = currentTest.title;
      testDomain = currentTest.domain;
    }

    if (!testId) {
      showToast('Please select a practice test first.', 'error');
      return;
    }

    currentTest.id = testId;
    currentTest.title = testTitle;
    currentTest.domain = testDomain;

    openAIFetchModal(testId, testTitle, testDomain);
  });

  // ---------- SCHEDULED TESTS: Edit (fetch detail), Update, Delete ----------
  const scheduleDetailBase = urls.scheduleDetailBase || (urls.scheduleDetailBase === "" ? urls.scheduleDetailBase : "/practicetest/admin/practice-tests/schedules/");
  const scheduleUpdateBase = urls.scheduleUpdateBase || scheduleDetailBase;
  const scheduleDeleteBase = urls.scheduleDeleteBase || scheduleDetailBase;

  // Open edit modal
  document.addEventListener('click', async (ev) => {
    const editBtn = ev.target.closest('.btn-edit-schedule');
    if (!editBtn) return;
    const scheduleId = editBtn.dataset.id;
    if (!scheduleId) { showToast('Missing schedule id', 'error'); return; }

    try {
      const res = await fetch(`${scheduleDetailBase}${scheduleId}/`, { method: 'GET', headers: { 'Accept': 'application/json' } });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || 'Failed to fetch');

      const s = data.schedule;
      q('#edit-schedule-id').value = s.id || '';
      if (q('#edit-college-id')) q('#edit-college-id').value = s.college || '';
      if (q('#edit-course-id')) q('#edit-course-id').value = s.course || '';
      if (q('#id_practice_test_modal')) q('#id_practice_test_modal').value = s.practice_test || '';
      if (q('#id_college_modal_display')) q('#id_college_modal_display').textContent = s.college_name || '—';
      if (q('#id_course_modal_display')) q('#id_course_modal_display').textContent = s.course_name || '—';
      if (q('#id_semester_modal')) q('#id_semester_modal').value = s.semester || '';
      if (q('#id_year_modal')) q('#id_year_modal').value = s.year || '';
      if (q('#id_start_modal')) q('#id_start_modal').value = s.start_datetime || '';
      if (q('#id_end_modal')) q('#id_end_modal').value = s.end_datetime || '';

      const editModal = q('#scheduleEditModal');
      if (editModal && modalBackdrop) { editModal.hidden = false; modalBackdrop.hidden = false; }
    } catch (err) {
      console.error(err);
      showToast('ERROR Could not load schedule details.', 'error');
    }
  });


// ---------- DELETE QUESTION ----------
document.addEventListener('click', async (e) => {
  const delBtn = e.target.closest('.btn-delete-question');
  if (!delBtn) return;
  const qid = delBtn.dataset.id;
  if (!qid || !confirm("Delete this question?")) return;

  try {
    const res = await fetch(`/practicetest/admin/practice-tests/questions/${qid}/delete/`, {
      method: 'POST',
      headers: { 'X-CSRFToken': csrfToken, 'Accept': 'application/json' },
    });
    const data = await res.json();
    if (res.ok) {
      showToast(data.message || 'OK Question deleted');
      delBtn.closest('tr')?.remove();
    } else {
      showToast(data.error || 'ERROR Failed to delete', 'error');
    }
  } catch (err) {
    console.error(err);
    showToast('ERROR Network error', 'error');
  }
});

// ---------- EDIT QUESTION (open modal) ----------
document.addEventListener('click', (e) => {
  const editBtn = e.target.closest('.btn-edit-question');
  if (!editBtn) return;
  const row = editBtn.closest('tr');
  if (!row) return;

  q('#edit-qid').value = row.dataset.qid;
  q('#edit-question-text').value = row.children[1].textContent;
  q('#edit-marks').value = row.children[2].textContent;
  q('#edit-negative').value = row.children[3].textContent;
  q('#edit-correct').value = row.children[5].textContent;
  q('#edit-options').value = row.children[4].textContent;

  q('#editQuestionModal').hidden = false;
  q('#modalBackdrop').hidden = false;
});

// ---------- EDIT FORM SUBMIT ----------
const editQuestionForm = q('#edit-question-form');
if (editQuestionForm) {
  editQuestionForm.addEventListener('submit', async (e) => {
    e.preventDefault();
    const qid = q('#edit-qid').value;
    const formData = new FormData(editQuestionForm);

    try {
      const res = await fetch(`/practicetest/admin/practice-tests/questions/${qid}/edit/`, {
        method: 'POST',
        headers: { 'X-CSRFToken': csrfToken, 'Accept': 'application/json' },
        body: formData
      });
      const data = await res.json();
      if (res.ok) {
        showToast(data.message || 'OK Updated');
        q('#editQuestionModal').hidden = true;
        q('#modalBackdrop').hidden = true;
        loadQuestions();
      } else {
        showToast(data.error || 'ERROR Failed to update', 'error');
      }
    } catch (err) {
      console.error(err);
      showToast('ERROR Network error', 'error');
    }
  });
}


  // Submit edit form
  const editForm = q('#edit-schedule-form');
  if (editForm) {
    editForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      const scheduleId = q('#edit-schedule-id')?.value;
      if (!scheduleId) { showToast('Missing schedule id', 'error'); return; }

      const formData = new FormData(editForm);
      try {
        const res = await fetch(`${scheduleUpdateBase}${scheduleId}/update/`, {
          method: 'POST',
          headers: { 'X-CSRFToken': csrfToken, 'Accept': 'application/json' },
          body: formData
        });
        const data = await res.json();
        if (!res.ok) {
          const errMsg = parseFormErrors(data) || data.error || 'Failed to update';
          showToast(errMsg, 'error');
          return;
        }

        const row = document.querySelector(`tr[data-schedule-id="${scheduleId}"]`);
        if (row && data.schedule) {
          const s = data.schedule;
          row.querySelector('td:nth-child(1)').textContent = s.practice_test_title || row.querySelector('td:nth-child(1)').textContent;
          row.querySelector('td:nth-child(2)').textContent = s.college_name || row.querySelector('td:nth-child(2)').textContent;
          row.querySelector('td:nth-child(3)').textContent = s.course_name || row.querySelector('td:nth-child(3)').textContent;
          row.querySelector('td:nth-child(4)').textContent = s.semester ?? row.querySelector('td:nth-child(4)').textContent;
          row.querySelector('td:nth-child(5)').textContent = s.year ?? row.querySelector('td:nth-child(5)').textContent;
          row.querySelector('td:nth-child(6)').textContent = s.start_datetime || row.querySelector('td:nth-child(6)').textContent;
          row.querySelector('td:nth-child(7)').textContent = s.end_datetime || row.querySelector('td:nth-child(7)').textContent;
        } else {
          setTimeout(() => location.reload(), 300);
        }

        const editModal = q('#scheduleEditModal');
        if (editModal && modalBackdrop) { editModal.hidden = true; modalBackdrop.hidden = true; }

        showToast(data.message || 'OK Schedule updated');
      } catch (err) {
        console.error(err);
        showToast('ERROR Network error', 'error');
      }
    });
  }

  // Delete schedule
  document.addEventListener('click', async (ev) => {
    const delBtn = ev.target.closest('.btn-delete-schedule');
    if (!delBtn) return;
    const scheduleId = delBtn.dataset.id;
    if (!scheduleId) { showToast('Missing schedule id', 'error'); return; }
    if (!confirm('Delete this scheduled test? This cannot be undone.')) return;

    try {
      const res = await fetch(`${scheduleDeleteBase}${scheduleId}/delete/`, {
        method: 'POST',
        headers: { 'X-CSRFToken': csrfToken, 'Accept': 'application/json' },
      });
      const data = await res.json();
      if (!res.ok) {
        showToast(data.error || 'Failed to delete schedule', 'error');
        return;
      }
      const row = document.querySelector(`tr[data-schedule-id="${scheduleId}"]`);
      if (row) row.remove();
      showToast(data.message || 'OK Schedule deleted');
    } catch (err) {
      console.error(err);
      showToast('ERROR Network error', 'error');
    }
  });

  // ---------- ensure questions tab loads if already selected (page state) ----------
  if (!q('#questions-section')?.hidden && currentTest.title) loadQuestions();

  // ---------- SEARCH (client-side) ----------
  const searchInputs = qa('input[placeholder="Search Tests..."]');

  function debounce(fn, wait = 250) {
    let t;
    return (...args) => {
      clearTimeout(t);
      t = setTimeout(() => fn.apply(this, args), wait);
    };
  }

  function filterTable(tableEl, query) {
    if (!tableEl) return;
    const tbody = tableEl.tBodies[0];
    if (!tbody) return;
    const rows = Array.from(tbody.rows);
    const qStr = String(query || "").trim().toLowerCase();

    if (!qStr) {
      rows.forEach(r => { r.style.display = ''; r.classList.remove('search-match'); });
      const noRow = tbody.querySelector('.no-results-row');
      if (noRow) noRow.remove();
      return;
    }

    let visibleCount = 0;
    rows.forEach(r => {
      if (r.classList.contains('no-results-row') || r.querySelectorAll('td').length === 0) {
        r.style.display = 'none';
        return;
      }
      const text = Array.from(r.cells).map(td => td.textContent || "").join(' ').toLowerCase();
      const matches = text.includes(qStr);
      r.style.display = matches ? '' : 'none';
      if (matches) {
        visibleCount++;
        r.classList.add('search-match');
      } else {
        r.classList.remove('search-match');
      }
    });

    const existingNo = tbody.querySelector('.no-results-row');
    if (visibleCount === 0 && !existingNo) {
      const noRow = document.createElement('tr');
      noRow.className = 'no-results-row';
      const colCount = tableEl.tHead ? tableEl.tHead.rows[0].cells.length : 1;
      const td = document.createElement('td');
      td.colSpan = colCount;
      td.textContent = 'No matching results.';
      td.className = 'muted';
      noRow.appendChild(td);
      tbody.appendChild(noRow);
    } else if (visibleCount > 0 && existingNo) {
      existingNo.remove();
    }
  }

  const testsTable = q('#list-section table');
  const scheduledTable = q('#scheduled-table');

  const performSearch = (rawValue) => {
    try {
      filterTable(testsTable, rawValue);
      filterTable(scheduledTable, rawValue);
    } catch (e) {
      console.error('Search error', e);
    }
  };

  const debouncedSearch = debounce((ev) => {
    const value = ev.target.value || '';
    performSearch(value);
  }, 250);

  if (searchInputs.length > 0) {
    searchInputs.forEach(input => {
      input.addEventListener('input', debouncedSearch);
      input.addEventListener('keydown', (ev) => {
        if (ev.key === 'Escape') {
          input.value = '';
          performSearch('');
        }
      });
    });
  } else {
    const fallback = q('#searchInput');
    if (fallback) fallback.addEventListener('input', debouncedSearch);
  }

  (function injectSearchStyle() {
    if (document.getElementById('search-match-style')) return;
    const css = `
      .search-match { background: rgba(255, 255, 0, 0.06); transition: background 180ms ease; }
      .no-results-row td { text-align: center; font-style: italic; color: #666; padding: 12px; }
    `;
    const s = document.createElement('style');
    s.id = 'search-match-style';
    s.appendChild(document.createTextNode(css));
    document.head.appendChild(s);
  })();

  if (!q('#questions-section')?.hidden && currentTest.title) loadQuestions();

  // Done
});
