// Embedded Code Compiler for Exam Questions
// This provides a simple code editor and runner for coding questions

class ExamCompiler {
    constructor(
        containerId,
        questionId,
        question = null,
        apiEndpoint = '/exam/api/compile-code/',
        registryName = 'examCompilers',
        statusEndpoint = '/exam/api/compile-code/'
    ) {
        this.container = document.getElementById(containerId);
        this.questionId = questionId;
        this.question = question && typeof question === 'object' ? question : null;
        this.apiEndpoint = apiEndpoint;
        this.registryName = registryName;
        this.statusEndpoint = statusEndpoint;
        this.init();
    }

    init() {
        const compilerHTML = `
            <div class="exam-compiler compact" id="compiler-${this.questionId}">
                <div class="compiler-topbar">
                    <div class="compiler-brand">
                        <span class="compiler-brand-icon"><i class="fas fa-code"></i></span>
                        <span>Code workspace</span>
                        <span class="compiler-local-badge"><i class="fas fa-save"></i><span class="compiler-save-state">Saved locally</span></span>
                    </div>
                    <div id="status-${this.questionId}" class="status-indicator" data-state="ready" role="status" aria-live="polite">
                        <span class="status-dot"></span><span class="status-text">Ready</span>
                    </div>
                </div>
                <div class="compiler-header">
                    <div class="compiler-controls">
                        <label class="language-label" for="lang-${this.questionId}">Language</label>
                        <select class="language-select" id="lang-${this.questionId}" aria-label="Programming language">
                            <option value="python">Python</option>
                            <option value="java">Java</option>
                            <option value="c">C</option>
                            <option value="cpp">C++</option>
                            <option value="csharp">C#</option>
                            <option value="javascript">JavaScript</option>
                            <option value="php">PHP</option>
                        </select>
                        <button type="button" class="btn-run" data-action="run-code">
                            <i class="fas fa-play"></i><span>Run Code</span>
                        </button>
                        <button type="button" class="btn-run-tests" data-action="run-tests">
                            <i class="fas fa-vial"></i><span>Run Tests</span>
                        </button>
                    </div>
                    <button type="button" class="btn-template" data-action="load-template">
                        <i class="fas fa-file-code"></i><span>Starter Code</span>
                    </button>
                </div>
                <div class="compiler-body">
                    <section class="code-section">
                        <div class="section-header">
                            <div>
                                <label for="code-${this.questionId}"><i class="fas fa-terminal"></i> Solution</label>
                                <span class="editor-hint">Use Tab to indent · Ctrl+Enter to run</span>
                            </div>
                            <div class="editor-tools">
                                <button type="button" class="btn-tool" data-action="download-code" title="Download source code">
                                    <i class="fas fa-download"></i><span>Download</span>
                                </button>
                                <button type="button" class="btn-tool" data-action="clear-code" title="Clear editor">
                                    <i class="fas fa-trash-alt"></i><span>Clear</span>
                                </button>
                            </div>
                        </div>
                        <div class="code-editor-shell">
                            <pre class="line-numbers" id="lines-${this.questionId}" aria-hidden="true">1</pre>
                            <textarea
                            class="code-editor" 
                            id="code-${this.questionId}" 
                            rows="18" 
                            placeholder="Write your solution here..."
                            aria-label="Code editor"
                            autocomplete="off"
                            autocapitalize="off"
                            spellcheck="false"></textarea>
                        </div>
                        <div class="input-section">
                            <div class="input-heading">
                                <label for="input-${this.questionId}"><i class="fas fa-keyboard"></i> Custom input</label>
                                <span>Used by Run Code · Run Tests uses the question’s test cases</span>
                            </div>
                            <textarea
                                class="input-editor" 
                                id="input-${this.questionId}" 
                                rows="3"
                                placeholder="Enter stdin here, one value per line..."
                                aria-label="Custom standard input"
                                spellcheck="false"></textarea>
                        </div>
                    </section>
                    <section class="output-section">
                        <div class="output-header">
                            <div>
                                <h3><i class="fas fa-desktop"></i> Run output</h3>
                                <span>Compiler messages and test results appear here</span>
                            </div>
                        </div>
                        <div class="output-display" id="output-${this.questionId}" role="log" aria-live="polite" aria-label="Compiler output">
                            <div class="output-placeholder">
                                <i class="fas fa-play-circle"></i>
                                <strong>Ready when you are</strong>
                                <span>Run your program or test it against the question cases.</span>
                            </div>
                        </div>
                        <div class="compiler-stats" id="stats-${this.questionId}" hidden>
                            <span><i class="fas fa-clock"></i> Total time</span>
                            <strong><span class="exec-time">--</span> ms</strong>
                        </div>
                    </section>
                </div>
            </div>
        `;

        this.container.innerHTML = compilerHTML;
        this.attachEventListeners();
        this.loadSavedCode(); // Auto-load saved code

        if (window.COLLEGE_COMPILER_DISABLED) {
            const runBtn = this.container.querySelector('[data-action="run-code"]');
            const runTestsBtn = this.container.querySelector('[data-action="run-tests"]');
            [runBtn, runTestsBtn].forEach((button) => {
                if (!button) return;
                button.disabled = true;
                button.innerHTML = '<i class="fas fa-lock"></i><span>Unavailable</span>';
            });
            const outputDiv = document.getElementById(`output-${this.questionId}`);
            if (outputDiv) {
                outputDiv.innerHTML = '<div class="output-error"><i class="fas fa-lock"></i><strong>Compiler unavailable</strong><span>Online code execution is disabled for your institution.</span></div>';
            }
            const statusSpan = document.getElementById(`status-${this.questionId}`);
            if (statusSpan) {
                this.setStatus('Unavailable', 'disabled');
            }
        }
    }

    attachEventListeners() {
        const langSelect = document.getElementById(`lang-${this.questionId}`);
        const codeEditor = document.getElementById(`code-${this.questionId}`);
        const runBtn = this.container.querySelector('[data-action="run-code"]');
        const runTestsBtn = this.container.querySelector('[data-action="run-tests"]');
        const templateBtn = this.container.querySelector('[data-action="load-template"]');
        const downloadBtn = this.container.querySelector('[data-action="download-code"]');
        const clearBtn = this.container.querySelector('[data-action="clear-code"]');
        const inputEditor = document.getElementById(`input-${this.questionId}`);

        const savedLanguage = localStorage.getItem(this.getLanguageStorageKey());
        if (savedLanguage && Array.from(langSelect.options).some(option => option.value === savedLanguage)) {
            langSelect.value = savedLanguage;
        }
        langSelect.addEventListener('change', () => this.onLanguageChange());
        if (runBtn) runBtn.addEventListener('click', () => this.runCode());
        if (runTestsBtn) runTestsBtn.addEventListener('click', () => this.runCode({ runTests: true }));
        if (templateBtn) templateBtn.addEventListener('click', () => this.loadTemplate());
        if (downloadBtn) downloadBtn.addEventListener('click', () => this.downloadCode());
        if (clearBtn) clearBtn.addEventListener('click', () => this.clearCode());

        codeEditor.addEventListener('input', () => {
            this.saveCode();
            this.updateLineNumbers();
        });
        codeEditor.addEventListener('scroll', () => this.syncLineNumbers());
        inputEditor.addEventListener('input', () => {
            localStorage.setItem(this.getInputStorageKey(), inputEditor.value);
        });

        codeEditor.addEventListener('keydown', (e) => {
            if (e.key === 'Tab') {
                e.preventDefault();
                const start = codeEditor.selectionStart;
                const end = codeEditor.selectionEnd;
                codeEditor.value = codeEditor.value.substring(0, start) + '    ' + codeEditor.value.substring(end);
                codeEditor.selectionStart = codeEditor.selectionEnd = start + 4;
                codeEditor.dispatchEvent(new Event('input', { bubbles: true }));
            } else if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) {
                e.preventDefault();
                this.runCode({ runTests: e.shiftKey });
            }
        });
        inputEditor.value = localStorage.getItem(this.getInputStorageKey())
            || this.question?.input_example
            || '';
    }

    onLanguageChange() {
        const langSelect = document.getElementById(`lang-${this.questionId}`);
        const lang = langSelect.value;
        localStorage.setItem(this.getLanguageStorageKey(), lang);
        const outputDiv = document.getElementById(`output-${this.questionId}`);
        this.setStatus(`${lang.toUpperCase()} selected`, 'ready');
        if (outputDiv) this.showOutputPlaceholder('Run your code to see output here.');
        document.getElementById(`stats-${this.questionId}`).hidden = true;
    }

    loadTemplate() {
        const lang = document.getElementById(`lang-${this.questionId}`).value;
        const codeEditor = document.getElementById(`code-${this.questionId}`);

        const templates = {
            python: `# Python Template
# Write your solution here
def main():
    # Your code
    print("Hello, World!")

if __name__ == "__main__":
    main()
`,
            java: `// Java Template
public class Main {
    public static void main(String[] args) {
        // Your code here
        System.out.println("Hello, World!");
    }
}`,
            c: `// C Template
#include <stdio.h>

int main() {
    // Your code here
    printf("Hello, World!\\n");
    return 0;
}`,
            cpp: `// C++ Template
#include <iostream>
using namespace std;

int main() {
    // Your code here
    cout << "Hello, World!" << endl;
    return 0;
}`,
            csharp: `// C# Template
using System;

class Program {
    static void Main() {
        // Your code here
        Console.WriteLine("Hello, World!");
    }
}`,
            javascript: `// JavaScript Template
// Your code here
console.log("Hello, World!");
`,
            php: `<?php
// PHP Template
// Your code here
echo "Hello, World!\\n";
?>`
        };

        if (codeEditor.value.trim() === '' || confirm('Replace current code with template?')) {
            codeEditor.value = templates[lang] || '';
            codeEditor.dispatchEvent(new Event('input', { bubbles: true }));
            codeEditor.focus();
            const outputDiv = document.getElementById(`output-${this.questionId}`);
            if (outputDiv) this.showOutputPlaceholder('Starter code loaded. Run it when you are ready.');
        }
    }

    downloadCode() {
        const lang = document.getElementById(`lang-${this.questionId}`).value;
        const code = document.getElementById(`code-${this.questionId}`).value;

        const extensions = {
            python: 'py',
            java: 'java',
            c: 'c',
            cpp: 'cpp',
            csharp: 'cs',
            javascript: 'js',
            php: 'php'
        };

        const blob = new Blob([code], { type: 'text/plain' });
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = `code_${this.questionId}.${extensions[lang] || 'txt'}`;
        a.click();
        URL.revokeObjectURL(url);

        this.showNotification('Code downloaded!', 'success');
    }

    saveCode() {
        const code = document.getElementById(`code-${this.questionId}`).value;
        localStorage.setItem(this.getStorageKey(), code);
        const saveState = this.container.querySelector('.compiler-save-state');
        if (saveState) saveState.textContent = 'Saved locally';
        return code;
    }

    loadSavedCode() {
        const savedCode = localStorage.getItem(this.getStorageKey());
        if (savedCode !== null) {
            document.getElementById(`code-${this.questionId}`).value = savedCode;
        }
        this.updateLineNumbers();
        const savedInput = localStorage.getItem(this.getInputStorageKey());
        const inputEditor = document.getElementById(`input-${this.questionId}`);
        if (savedInput !== null && inputEditor) inputEditor.value = savedInput;
    }

    getStorageKey() {
        const userId = this.getCurrentUserId();
        const scope = this.registryName || 'default';
        return `exam_code_${userId}_${scope}_${this.questionId}`;
    }

    getInputStorageKey() {
        return `${this.getStorageKey()}_stdin`;
    }

    getLanguageStorageKey() {
        return `${this.getStorageKey()}_language`;
    }

    updateLineNumbers() {
        const editor = document.getElementById(`code-${this.questionId}`);
        const gutter = document.getElementById(`lines-${this.questionId}`);
        if (!editor || !gutter) return;
        const lineCount = editor.value.split('\n').length;
        gutter.textContent = Array.from({ length: lineCount }, (_, index) => index + 1).join('\n');
        this.syncLineNumbers();
    }

    syncLineNumbers() {
        const editor = document.getElementById(`code-${this.questionId}`);
        const gutter = document.getElementById(`lines-${this.questionId}`);
        if (editor && gutter) gutter.scrollTop = editor.scrollTop;
    }

    setStatus(message, state = 'ready') {
        const status = document.getElementById(`status-${this.questionId}`);
        if (!status) return;
        status.dataset.state = state;
        const text = status.querySelector('.status-text');
        if (text) text.textContent = message;
        else status.textContent = message;
    }

    showOutputPlaceholder(message) {
        const outputDiv = document.getElementById(`output-${this.questionId}`);
        if (!outputDiv) return;
        outputDiv.innerHTML = `<div class="output-placeholder"><i class="fas fa-play-circle"></i><strong>Ready when you are</strong><span>${this.escapeHtml(message)}</span></div>`;
    }

    getCurrentUserId() {
        // Try to get user ID from exam or practice test API div
        let apiDiv = document.getElementById('exam-api-urls');
        if (!apiDiv) {
            apiDiv = document.getElementById('practice-api-urls');
        }

        if (apiDiv && apiDiv.dataset.currentUser) {
            return apiDiv.dataset.currentUser;
        }
        // Fallback to window variable if available
        if (window.currentUserId) {
            return window.currentUserId;
        }
        // Default to 'guest' if user ID not found
        return 'guest';
    }

    showNotification(message, type = 'info') {
        const state = type === 'success' ? 'success' : type === 'error' ? 'error' : 'ready';
        this.setStatus(message, state);

        setTimeout(() => {
            this.setStatus('Ready', 'ready');
        }, 2000);
    }

    renderJudgeResult(outputDiv, judgeData) {
        const verdict = judgeData.verdict || 'Wrong Answer';
        const passed = Number(judgeData.passed || 0);
        const total = Number(judgeData.total || 0);
        const failed = Math.max(total - passed, 0);
        const details = Array.isArray(judgeData.details) ? judgeData.details : [];
        const isAccepted = verdict === 'Accepted';
        const verdictClass = isAccepted ? 'verdict-accepted' : 'verdict-rejected';

        const detailsHtml = details.map((d) => {
            const status = d.status || 'Fail';
            const isPass = status === 'Pass';
            return `<article class="test-case-result ${isPass ? 'test-case-pass' : 'test-case-fail'}">
                <div class="test-case-title">
                    <strong>Sample case ${this.escapeHtml(String(d.test_case || ''))}</strong>
                    <span>${this.escapeHtml(status)}</span>
                </div>
                <div class="test-case-values">
                    <div><span>Expected</span><pre>${this.escapeHtml(String(d.expected ?? ''))}</pre></div>
                    <div><span>Your output</span><pre>${this.escapeHtml(String(d.got ?? ''))}</pre></div>
                </div>
            </article>`;
        }).join('');

        outputDiv.innerHTML = `<div class="judge-result">
            <div class="judge-summary ${verdictClass}">
                <span class="judge-verdict-icon"><i class="fas ${isAccepted ? 'fa-check' : 'fa-times'}"></i></span>
                <div><strong>${this.escapeHtml(verdict)}</strong><span>${passed} of ${total} test cases passed</span></div>
                <span class="judge-count">${passed}/${total}</span>
            </div>
            <div class="judge-details-heading">Sample test case details <span>${failed} failed</span></div>
            <div class="judge-case-list">${detailsHtml || '<p class="output-muted">No sample test cases are available to display.</p>'}</div>
        </div>`;

        return verdict;
    }

    async runCode({ runTests = false } = {}) {
        const codeEditor = document.getElementById(`code-${this.questionId}`);
        const inputEditor = document.getElementById(`input-${this.questionId}`);
        const outputDiv = document.getElementById(`output-${this.questionId}`);
        const langSelect = document.getElementById(`lang-${this.questionId}`);
        const runBtn = this.container.querySelector('[data-action="run-code"]');
        const runTestsBtn = this.container.querySelector('[data-action="run-tests"]');
        const statsDiv = document.getElementById(`stats-${this.questionId}`);

        const code = codeEditor.value.trim();
        const input = inputEditor.value;
        const language = langSelect.value;

        if (!code) {
            outputDiv.innerHTML = '<div class="output-error"><i class="fas fa-exclamation-triangle"></i><strong>Nothing to run</strong><span>Write some code in the editor first.</span></div>';
            this.setStatus('Editor is empty', 'error');
            return;
        }

        if (window.COLLEGE_COMPILER_DISABLED) {
            outputDiv.innerHTML = '<div class="output-error"><i class="fas fa-lock"></i><strong>Compiler unavailable</strong><span>Online code execution is disabled for your institution.</span></div>';
            this.setStatus('Unavailable', 'disabled');
            return;
        }

        const startTime = performance.now();
        outputDiv.innerHTML = `<div class="output-loading"><i class="fas fa-spinner fa-spin"></i><strong>${runTests ? 'Running test cases…' : 'Running your program…'}</strong><span>${language.toUpperCase()} · This may take a few seconds.</span></div>`;
        statsDiv.hidden = true;
        [runBtn, runTestsBtn].forEach((button) => {
            if (button) button.disabled = true;
        });
        runBtn.innerHTML = '<i class="fas fa-spinner fa-spin"></i><span>Running…</span>';
        this.setStatus(runTests ? 'Running tests' : 'Executing', 'running');

        try {
            let response = await fetch(this.apiEndpoint, {
                method: 'POST',
                credentials: 'same-origin',
                headers: {
                    'Content-Type': 'application/json',
                    'X-CSRFToken': this.getCSRFToken()
                },
                body: JSON.stringify({
                    code: code,
                    language: language,
                    input: input,
                    ...(runTests ? { question_id: String(this.questionId) } : {})
                })
            });

            let data;
            if (response.status === 202) {
                const queued = await response.json();
                const location = response.headers.get('Location');
                const statusUrl = (location ? new URL(location, response.url).href : null)
                    || (queued.job_id ? `${this.statusEndpoint}${encodeURIComponent(queued.job_id)}/` : null);
                if (!statusUrl) {
                    throw new Error('The compiler queued this run without providing a status URL.');
                }
                let completed = false;

                for (let attempt = 0; attempt < 180; attempt += 1) {
                    await new Promise(resolve => setTimeout(resolve, 1000));
                    const statusResponse = await fetch(statusUrl, {
                        method: 'GET',
                        credentials: 'same-origin',
                        headers: {'X-CSRFToken': this.getCSRFToken()}
                    });
                    const statusData = await statusResponse.json().catch(() => ({}));
                    if (!statusResponse.ok) {
                        throw new Error(statusData.error || statusData.message || `Compiler status failed (${statusResponse.status}).`);
                    }
                    if (['queued', 'pending', 'received', 'started', 'retry'].includes(statusData.status)) {
                        this.setStatus(
                            statusData.status === 'retry' ? 'Retrying job' : `Queue: ${statusData.status}`,
                            'running',
                        );
                        continue;
                    }
                    response = statusResponse;
                    data = statusData;
                    completed = true;
                    break;
                }

                if (!completed) {
                    throw new Error('The compiler is still processing this run. Please try again shortly.');
                }
            } else {
                data = await response.json().catch(() => ({}));
            }

            if (data.language && langSelect.value !== data.language) {
                langSelect.value = data.language;
            }
            const executionTime = Math.round(performance.now() - startTime);
            statsDiv.hidden = false;
            statsDiv.querySelector('.exec-time').textContent = executionTime;

            const isConfigErrorVerdict = String(data.verdict || '').toLowerCase() === 'configuration error';
            const judgeData = (!isConfigErrorVerdict && data.verdict)
                ? {
                    verdict: data.verdict,
                    passed: data.passed,
                    total: data.total,
                    details: data.details
                }
                : (data.judge && data.judge.verdict ? data.judge : null);

            if (judgeData) {
                const verdict = this.renderJudgeResult(outputDiv, judgeData);
                this.setStatus(verdict, verdict === 'Accepted' ? 'success' : 'error');
            } else if (!response.ok || data.success === false) {
                const errorMessage = data.error || data.message || `Compiler request failed (${response.status}).`;
                const partialOutput = data.output
                    ? `<div class="output-stream"><div class="output-stream-title">Output before failure</div><pre>${this.escapeHtml(data.output)}</pre></div>`
                    : '';
                outputDiv.innerHTML = `${partialOutput}<div class="output-error"><i class="fas fa-exclamation-circle"></i><strong>${response.status === 403 ? 'Compiler unavailable' : 'Execution failed'}</strong><pre>${this.escapeHtml(errorMessage)}</pre></div>`;
                this.setStatus(response.status === 403 ? 'Unavailable' : 'Execution failed', 'error');
            } else {
                const stdout = data.output || '';
                const outputParts = [];
                if (stdout) {
                    outputParts.push(`<div class="output-stream"><div class="output-stream-title"><i class="fas fa-terminal"></i> Standard output</div><pre>${this.escapeHtml(stdout)}</pre></div>`);
                }
                if (data.error) {
                    outputParts.push(`<div class="output-stderr"><div class="output-stream-title"><i class="fas fa-circle-exclamation"></i> Standard error</div><pre>${this.escapeHtml(data.error)}</pre></div>`);
                }
                outputDiv.innerHTML = outputParts.length
                    ? outputParts.join('')
                    : '<div class="output-info"><i class="fas fa-circle-info"></i><strong>Program completed without output</strong><span>If you expected output, check your print or write statements.</span></div>';
                this.setStatus(data.error ? 'Completed with stderr' : 'Completed', data.error ? 'error' : 'success');
            }
        } catch (error) {
            outputDiv.innerHTML = `<div class="output-error"><i class="fas fa-triangle-exclamation"></i><strong>Compiler request failed</strong><pre>${this.escapeHtml(error.message || String(error))}</pre><span>Your code remains saved locally. You can try running it again.</span></div>`;
            this.setStatus('Run failed', 'error');
        } finally {
            [runBtn, runTestsBtn].forEach((button) => {
                if (!button) return;
                button.disabled = Boolean(window.COLLEGE_COMPILER_DISABLED);
            });
            runBtn.innerHTML = '<i class="fas fa-play"></i><span>Run Code</span>';
        }
    }

    clearCode() {
        const editor = document.getElementById(`code-${this.questionId}`);
        if (!editor.value || !confirm('Clear the code in this editor?')) return;
        editor.value = '';
        editor.dispatchEvent(new Event('input', { bubbles: true }));
        document.getElementById(`stats-${this.questionId}`).hidden = true;
        this.showOutputPlaceholder('Your code has been cleared.');
        this.setStatus('Editor cleared', 'ready');
    }

    getCode() {
        return document.getElementById(`code-${this.questionId}`).value;
    }

    setCode(code) {
        const editor = document.getElementById(`code-${this.questionId}`);
        editor.value = code || '';
        editor.dispatchEvent(new Event('input', { bubbles: true }));
    }

    getCSRFToken() {
        const name = 'csrftoken';
        let cookieValue = null;
        if (document.cookie && document.cookie !== '') {
            const cookies = document.cookie.split(';');
            for (let i = 0; i < cookies.length; i++) {
                const cookie = cookies[i].trim();
                if (cookie.substring(0, name.length + 1) === (name + '=')) {
                    cookieValue = decodeURIComponent(cookie.substring(name.length + 1));
                    break;
                }
            }
        }
        return cookieValue;
    }

    escapeHtml(text) {
        const div = document.createElement('div');
        div.textContent = text;
        return div.innerHTML;
    }
}

// Global registry for exam compilers
window.examCompilers = window.examCompilers || {};
