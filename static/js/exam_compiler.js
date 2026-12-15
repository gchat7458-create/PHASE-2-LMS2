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
<<<<<<< HEAD
        this.apiEndpoint = apiEndpoint; // Allow custom API endpoint
        this.registryName = registryName; // Registry name for method calls
        this.codeMirror = null;
        this.judgeDetails = [];
        this.hasJudgeResult = false;
        this.selectedTestCaseIndex = 0;
        this.pendingTemplate = null;
=======
        this.question = question && typeof question === 'object' ? question : null;
        this.apiEndpoint = apiEndpoint;
        this.registryName = registryName;
        this.statusEndpoint = statusEndpoint;
>>>>>>> origin/my-lms-contribution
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
<<<<<<< HEAD
                        <div class="compiler-brand">
                            <span class="compiler-brand-icon"><i class="fas fa-code"></i></span>
                            <span class="compiler-brand-copy"><strong>Code</strong></span>
                        </div>
                        <label class="language-control" for="lang-${this.questionId}">
                            <span>Language</span>
                            <select class="language-select" id="lang-${this.questionId}">
=======
                        <label class="language-label" for="lang-${this.questionId}">Language</label>
                        <select class="language-select" id="lang-${this.questionId}" aria-label="Programming language">
>>>>>>> origin/my-lms-contribution
                            <option value="python">Python</option>
                            <option value="java">Java</option>
                            <option value="c">C</option>
                            <option value="cpp">C++</option>
                            <option value="csharp">C#</option>
                            <option value="javascript">JavaScript</option>
                            <option value="php">PHP</option>
<<<<<<< HEAD
                            </select>
                        </label>
                        <button type="button" class="btn-template" data-action="load-template" title="Load a starter template">
                            <i class="fas fa-file-code"></i> Template
                        </button>
                    </div>
                    <div class="compiler-info">
                        <span id="status-${this.questionId}" class="status-indicator" role="status" aria-live="polite">Ready</span>
                    </div>
=======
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
>>>>>>> origin/my-lms-contribution
                </div>
                <div class="compiler-body">
                    <section class="code-section">
                        <div class="section-header">
                            <div>
<<<<<<< HEAD
                                <label for="code-${this.questionId}"><i class="fas fa-pen-to-square"></i> Editor</label>
=======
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
>>>>>>> origin/my-lms-contribution
                            </div>
                        </div>
                        <div class="code-editor-shell">
                            <pre class="line-numbers" id="lines-${this.questionId}" aria-hidden="true">1</pre>
                            <textarea
                            class="code-editor" 
                            id="code-${this.questionId}" 
<<<<<<< HEAD
                            rows="18"
                            aria-label="Code editor"
                            placeholder="Start writing your solution here..."
                            spellcheck="false"></textarea>
                        <div class="editor-footer">
                            <span><i class="fas fa-cloud-arrow-up"></i> Saved automatically</span>
                        </div>
                    </div>
                    <div class="output-section">
                        <div class="test-results-toolbar">
                            <div>
                                <div class="output-title"><i class="fas fa-vial"></i> Test Results</div>
                            </div>
                            <div class="test-results-actions">
                                <div class="result-tabs" role="tablist" aria-label="Test result views">
                                    <button type="button" class="result-tab is-active" role="tab" aria-selected="true" aria-controls="cases-panel-${this.questionId}" data-results-view="cases">All Cases</button>
                                    <button type="button" class="result-tab" role="tab" aria-selected="false" aria-controls="custom-panel-${this.questionId}" data-results-view="custom">Custom</button>
                                </div>
                                <button type="button" class="btn-run" data-action="run-code" title="Run code (Ctrl+Enter)">
                                    <i class="fas fa-play"></i> Run Code
                                </button>
                            </div>
                        </div>
                        <div class="test-results-summary" id="results-summary-${this.questionId}" hidden></div>
                        <div class="results-view case-results-view" id="cases-panel-${this.questionId}" data-results-panel="cases" role="tabpanel">
                            <div class="test-case-list" id="case-list-${this.questionId}" aria-label="Sample test cases">
                                <div class="results-empty">Run your code to see test cases.</div>
                            </div>
                            <div class="test-case-detail" id="case-detail-${this.questionId}" aria-live="polite">
                                <div class="results-empty detail-empty">
                                    <i class="fas fa-list-check"></i>
                                    <strong>Select a test case</strong>
                                    <small>Run your solution to review its input and output.</small>
                                </div>
                            </div>
                        </div>
                        <div class="results-view custom-results-view" id="custom-panel-${this.questionId}" data-results-panel="custom" role="tabpanel" hidden>
                            <div class="input-section">
                                <div class="section-header">
                                    <div>
                                        <label for="input-${this.questionId}"><i class="fas fa-keyboard"></i> Custom input</label>
                                        <small class="section-hint">Enter the stdin values your program expects.</small>
                                    </div>
                                </div>
                                <textarea
                                    class="input-editor"
                                    id="input-${this.questionId}"
                                    rows="5"
                                    aria-label="Custom program input"
                                    aria-describedby="input-hint-${this.questionId}"
                                    placeholder="Enter custom input..."
                                    spellcheck="false"></textarea>
                                <small class="custom-input-hint" id="input-hint-${this.questionId}">Each line is sent to your program as standard input.</small>
                            </div>
                            <div class="custom-output-section">
                                <div class="custom-output-heading">
                                    <div class="output-title"><i class="fas fa-terminal"></i> Custom Run</div>
                                    <span class="output-live-label"><span></span> Console</span>
                                </div>
                                <div class="output-display" id="output-${this.questionId}" aria-live="polite">
                                    <div class="output-placeholder">
                                        <i class="fas fa-terminal"></i>
                                        <strong>Ready when you are</strong>
                                        <small>Run your code to see custom output here.</small>
                                    </div>
                                </div>
                            </div>
                        </div>
                        <div class="compiler-stats" id="stats-${this.questionId}" style="display:none;">
                            <small>
                                <i class="fas fa-clock"></i> Execution time: <span class="exec-time">--</span>ms
                            </small>
=======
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
>>>>>>> origin/my-lms-contribution
                        </div>
                        <div class="compiler-stats" id="stats-${this.questionId}" hidden>
                            <span><i class="fas fa-clock"></i> Total time</span>
                            <strong><span class="exec-time">--</span> ms</strong>
                        </div>
                    </section>
                </div>
                <dialog class="template-confirm-dialog" aria-labelledby="template-confirm-title-${this.questionId}">
                    <div class="template-confirm-content">
                        <h3 id="template-confirm-title-${this.questionId}">Replace your code?</h3>
                        <p>Loading this starter template will replace the code currently in the editor.</p>
                        <div class="template-confirm-actions">
                            <button type="button" class="template-dialog-button template-dialog-cancel">Keep my code</button>
                            <button type="button" class="template-dialog-confirm">Replace code</button>
                        </div>
                    </div>
                </dialog>
            </div>
        `;

        this.container.innerHTML = compilerHTML;
        this.initializeCodeEditor();
        this.attachEventListeners();
        this.loadSavedCode(); // Auto-load saved code

        if (window.COLLEGE_COMPILER_DISABLED) {
            const runBtn = this.container.querySelector('[data-action="run-code"]');
<<<<<<< HEAD
            if (runBtn) {
                runBtn.disabled = true;
                runBtn.innerHTML = '<i class="fas fa-lock"></i> Compiler Disabled';
                runBtn.style.opacity = '0.6';
                runBtn.style.cursor = 'not-allowed';
            }
            const outputDiv = document.getElementById(`output-${this.questionId}`);
            if (outputDiv) {
                outputDiv.innerHTML = '<div class="output-placeholder" style="color: #dc2626; font-weight:600;"><i class="fas fa-lock"></i> Online Code Compiler is disabled for your institution.</div>';
            }
            const statusSpan = document.getElementById(`status-${this.questionId}`);
            if (statusSpan) {
                statusSpan.textContent = 'Disabled';
                statusSpan.style.color = '#dc3545';
            }
        }
    }

    initializeCodeEditor() {
        const textarea = document.getElementById(`code-${this.questionId}`);
        if (!window.CodeMirror) return;

        this.codeMirror = window.CodeMirror.fromTextArea(textarea, {
            mode: this.getEditorMode(),
            theme: 'default',
            lineNumbers: true,
            styleActiveLine: true,
            matchBrackets: true,
            indentUnit: 4,
            tabSize: 4,
            indentWithTabs: false,
            lineWrapping: false,
            viewportMargin: 20,
            extraKeys: {
                'Ctrl-Enter': () => this.runCode(),
                'Cmd-Enter': () => this.runCode()
            }
        });
        this.visibilityObserver = new MutationObserver(() => {
            if (this.container.getClientRects().length) {
                this.codeMirror.refresh();
            }
        });
        this.visibilityObserver.observe(this.container, {
            attributes: true,
            attributeFilter: ['style', 'class']
        });
    }

    getEditorMode() {
        const language = document.getElementById(`lang-${this.questionId}`).value;
        return {
            python: 'python',
            java: 'text/x-java',
            c: 'text/x-csrc',
            cpp: 'text/x-c++src',
            csharp: 'text/x-csharp',
            javascript: 'javascript',
            php: 'application/x-httpd-php'
        }[language] || 'text/plain';
=======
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
>>>>>>> origin/my-lms-contribution
    }

    attachEventListeners() {
        const langSelect = document.getElementById(`lang-${this.questionId}`);
        const codeEditor = document.getElementById(`code-${this.questionId}`);
        const runBtn = this.container.querySelector('[data-action="run-code"]');
        const runTestsBtn = this.container.querySelector('[data-action="run-tests"]');
        const templateBtn = this.container.querySelector('[data-action="load-template"]');
<<<<<<< HEAD
        const resultsToolbar = this.container.querySelector('.test-results-actions');
        const caseList = this.container.querySelector('.test-case-list');
        const templateDialog = this.container.querySelector('.template-confirm-dialog');
=======
        const downloadBtn = this.container.querySelector('[data-action="download-code"]');
        const clearBtn = this.container.querySelector('[data-action="clear-code"]');
        const inputEditor = document.getElementById(`input-${this.questionId}`);
>>>>>>> origin/my-lms-contribution

        const savedLanguage = localStorage.getItem(this.getLanguageStorageKey());
        if (savedLanguage && Array.from(langSelect.options).some(option => option.value === savedLanguage)) {
            langSelect.value = savedLanguage;
        }
        langSelect.addEventListener('change', () => this.onLanguageChange());
        if (runBtn) runBtn.addEventListener('click', () => this.runCode());
        if (runTestsBtn) runTestsBtn.addEventListener('click', () => this.runCode({ runTests: true }));
        if (templateBtn) templateBtn.addEventListener('click', () => this.loadTemplate());
<<<<<<< HEAD
        if (templateDialog) {
            templateDialog.querySelector('.template-dialog-cancel').addEventListener('click', () => {
                this.pendingTemplate = null;
                templateDialog.close();
            });
            templateDialog.querySelector('.template-dialog-confirm').addEventListener('click', () => {
                const template = this.pendingTemplate;
                this.pendingTemplate = null;
                templateDialog.close();
                if (template !== null) this.applyTemplate(template);
            });
            templateDialog.addEventListener('close', () => {
                this.pendingTemplate = null;
            });
        }
        if (resultsToolbar) {
            resultsToolbar.addEventListener('click', (event) => {
                const tab = event.target.closest('[data-results-view]');
                if (tab) this.setResultsView(tab.dataset.resultsView);
            });
        }
        if (caseList) {
            caseList.addEventListener('click', (event) => {
                const caseButton = event.target.closest('[data-case-index]');
                if (caseButton) {
                    this.renderCaseDetails(Number(caseButton.dataset.caseIndex));
                }
            });
        }

        const saveCode = () => {
            this.saveCode();
        };
        if (this.codeMirror) {
            this.codeMirror.on('change', saveCode);
        } else {
            codeEditor.addEventListener('input', saveCode);
        }

        if (!this.codeMirror) {
            codeEditor.addEventListener('keydown', (e) => {
                if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') {
                    e.preventDefault();
                    this.runCode();
                    return;
                }
                if (e.key === 'Tab') {
                    e.preventDefault();
                    const start = codeEditor.selectionStart;
                    const end = codeEditor.selectionEnd;
                    codeEditor.value = codeEditor.value.substring(0, start) + '    ' + codeEditor.value.substring(end);
                    codeEditor.selectionStart = codeEditor.selectionEnd = start + 4;
                }
            });
        }
    }

    onLanguageChange() {
        const lang = document.getElementById(`lang-${this.questionId}`).value;
        if (this.codeMirror) {
            this.codeMirror.setOption('mode', this.getEditorMode());
        }
        const outputDiv = document.getElementById(`output-${this.questionId}`);

        this.setStatus(`${lang.toUpperCase()} selected`, 'warning');

        if (outputDiv) {
            this.showOutputPlaceholder(outputDiv);
        }

        setTimeout(() => {
            this.setStatus('Ready');
        }, 1500);
=======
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
>>>>>>> origin/my-lms-contribution
    }

    loadTemplate() {
        const lang = document.getElementById(`lang-${this.questionId}`).value;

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

<<<<<<< HEAD
        const template = templates[lang] || '';
        if (this.getCode().trim() !== '') {
            this.pendingTemplate = template;
            this.container.querySelector('.template-confirm-dialog').showModal();
            return;
=======
        if (codeEditor.value.trim() === '' || confirm('Replace current code with template?')) {
            codeEditor.value = templates[lang] || '';
            codeEditor.dispatchEvent(new Event('input', { bubbles: true }));
            codeEditor.focus();
            const outputDiv = document.getElementById(`output-${this.questionId}`);
            if (outputDiv) this.showOutputPlaceholder('Starter code loaded. Run it when you are ready.');
>>>>>>> origin/my-lms-contribution
        }

        this.applyTemplate(template);
    }

<<<<<<< HEAD
    applyTemplate(template) {
        this.setCode(template);
        this.saveCode();
        const outputDiv = document.getElementById(`output-${this.questionId}`);
        if (outputDiv) this.showOutputPlaceholder(outputDiv);
=======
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
>>>>>>> origin/my-lms-contribution
    }

    saveCode() {
        const code = this.getCode();
        localStorage.setItem(this.getStorageKey(), code);
        const saveState = this.container.querySelector('.compiler-save-state');
        if (saveState) saveState.textContent = 'Saved locally';
        return code;
    }

    loadSavedCode() {
        const savedCode = localStorage.getItem(this.getStorageKey());
<<<<<<< HEAD
        if (savedCode) {
            this.setCode(savedCode);
=======
        if (savedCode !== null) {
            document.getElementById(`code-${this.questionId}`).value = savedCode;
>>>>>>> origin/my-lms-contribution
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
<<<<<<< HEAD
        this.setStatus(message, type);

        setTimeout(() => {
            this.setStatus('Ready');
=======
        const state = type === 'success' ? 'success' : type === 'error' ? 'error' : 'ready';
        this.setStatus(message, state);

        setTimeout(() => {
            this.setStatus('Ready', 'ready');
>>>>>>> origin/my-lms-contribution
        }, 2000);
    }

    setStatus(message, state = 'ready') {
        const statusSpan = document.getElementById(`status-${this.questionId}`);
        statusSpan.textContent = message;
        statusSpan.dataset.state = state;
    }

    showOutputPlaceholder(outputDiv) {
        outputDiv.innerHTML = `<div class="output-placeholder">
            <i class="fas fa-terminal"></i>
            <strong>Ready when you are</strong>
            <small>Run your code to see output here.</small>
        </div>`;
    }

    setResultsView(view) {
        const selectedView = view === 'custom' ? 'custom' : 'cases';
        this.container.querySelectorAll('[data-results-view]').forEach((tab) => {
            const isActive = tab.dataset.resultsView === selectedView;
            tab.classList.toggle('is-active', isActive);
            tab.setAttribute('aria-selected', String(isActive));
        });
        this.container.querySelectorAll('[data-results-panel]').forEach((panel) => {
            panel.hidden = panel.dataset.resultsPanel !== selectedView;
        });
        const runButton = this.container.querySelector('.test-results-actions .btn-run');
        if (runButton && !runButton.disabled) {
            runButton.innerHTML = selectedView === 'custom'
                ? '<i class="fas fa-play"></i> Run Custom'
                : '<i class="fas fa-play"></i> Run Code';
        }
        const summary = this.container.querySelector('.test-results-summary');
        if (summary && selectedView === 'custom') {
            summary.hidden = true;
        } else if (summary && this.hasJudgeResult) {
            summary.hidden = false;
        }
    }

    renderCaseDetails(index) {
        const detail = this.judgeDetails[index];
        const detailPanel = document.getElementById(`case-detail-${this.questionId}`);
        const caseList = document.getElementById(`case-list-${this.questionId}`);
        if (!detail || !detailPanel || !caseList) return;

        this.selectedTestCaseIndex = index;
        caseList.querySelectorAll('[data-case-index]').forEach((button) => {
            const isSelected = Number(button.dataset.caseIndex) === index;
            button.classList.toggle('is-selected', isSelected);
            button.setAttribute('aria-pressed', String(isSelected));
        });

        const status = String(detail.status || 'Unknown');
        const isExecutionError = ['Compilation Error', 'Runtime Error', 'Time Limit Exceeded', 'Error'].includes(status);
        const message = isExecutionError ? status : 'Success';
        const input = detail.input ? String(detail.input) : '(no input)';
        const output = detail.got ? String(detail.got) : '(no output)';
        const expected = detail.expected === undefined ? null : String(detail.expected || '(no output)');

        detailPanel.innerHTML = `
            <section class="result-detail-card">
                <h4>Compiler Message</h4>
                <p class="compiler-message ${isExecutionError ? 'is-error' : 'is-success'}">${this.escapeHtml(message)}</p>
            </section>
            <section class="result-detail-card">
                <h4>Input (stdin)</h4>
                <pre>${this.escapeHtml(input)}</pre>
            </section>
            <section class="result-detail-card">
                <h4>Output (stdout)</h4>
                <pre>${this.escapeHtml(output)}</pre>
            </section>
            ${expected === null ? '' : `<section class="result-detail-card expected-output"><h4>Expected Output</h4><pre>${this.escapeHtml(expected)}</pre></section>`}`;
    }

    renderJudgeResult(judgeData) {
        const verdict = judgeData.verdict || 'Wrong Answer';
        const passed = Number(judgeData.passed || 0);
        const total = Number(judgeData.total || 0);
        const details = Array.isArray(judgeData.details) ? judgeData.details : [];
<<<<<<< HEAD
        const caseList = document.getElementById(`case-list-${this.questionId}`);
        const summary = document.getElementById(`results-summary-${this.questionId}`);
        const detailPanel = document.getElementById(`case-detail-${this.questionId}`);

        this.judgeDetails = details;
        this.hasJudgeResult = true;
        this.selectedTestCaseIndex = 0;
        summary.hidden = false;
        summary.innerHTML = `<strong>${passed} / ${total} test cases passed</strong>
            <span class="results-verdict">${this.escapeHtml(verdict)}</span>`;
        caseList.innerHTML = details.length
            ? details.map((detail, index) => {
                const status = String(detail.status || 'Unknown');
                const isPass = status === 'Pass';
                return `<button type="button" class="test-case-item ${isPass ? 'is-pass' : 'is-fail'}${index === 0 ? ' is-selected' : ''}" data-case-index="${index}" aria-pressed="${index === 0}">
                    <i class="fas ${isPass ? 'fa-circle-check' : 'fa-circle-xmark'}" aria-hidden="true"></i>
                    <span>Test Case ${this.escapeHtml(String(detail.test_case || index + 1))}</span>
                    <small>${this.escapeHtml(status)}</small>
                </button>`;
            }).join('')
            : '<div class="results-empty">No sample test case details were returned.</div>';

        if (total > details.length && details.length) {
            caseList.insertAdjacentHTML('beforeend', '<p class="hidden-cases-note">Hidden cases are included in the summary only.</p>');
        }
        if (details.length) {
            this.renderCaseDetails(0);
        } else {
            detailPanel.innerHTML = '<div class="results-empty detail-empty"><strong>No sample details available</strong><small>Check the overall verdict above.</small></div>';
        }
        this.setResultsView('cases');
=======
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
>>>>>>> origin/my-lms-contribution

        return verdict;
    }

<<<<<<< HEAD
    renderCustomResult(message, output, error, state = 'success') {
        const outputDiv = document.getElementById(`output-${this.questionId}`);
        const inputEditor = document.getElementById(`input-${this.questionId}`);
        if (!outputDiv || !inputEditor) return;

        const input = inputEditor.value ? inputEditor.value : '(no input)';
        const stdout = output ? String(output) : '(no output)';
        const stderr = error ? String(error) : '';
        outputDiv.innerHTML = `
            <section class="result-detail-card">
                <h4>Compiler Message</h4>
                <p class="compiler-message ${state === 'error' ? 'is-error' : 'is-success'}">${this.escapeHtml(message)}</p>
            </section>
            <section class="result-detail-card">
                <h4>Input (stdin)</h4>
                <pre>${this.escapeHtml(input)}</pre>
            </section>
            <section class="result-detail-card">
                <h4>Output (stdout)</h4>
                <pre>${this.escapeHtml(stdout)}</pre>
            </section>
            ${stderr ? `<section class="result-detail-card"><h4>Errors (stderr)</h4><pre>${this.escapeHtml(stderr)}</pre></section>` : ''}`;
    }

    async runCode() {
=======
    async runCode({ runTests = false } = {}) {
        const codeEditor = document.getElementById(`code-${this.questionId}`);
>>>>>>> origin/my-lms-contribution
        const inputEditor = document.getElementById(`input-${this.questionId}`);
        const outputDiv = document.getElementById(`output-${this.questionId}`);
        const langSelect = document.getElementById(`lang-${this.questionId}`);
        const runBtn = this.container.querySelector('[data-action="run-code"]');
        const runTestsBtn = this.container.querySelector('[data-action="run-tests"]');
        const statsDiv = document.getElementById(`stats-${this.questionId}`);

        const code = this.getCode().trim();
        const input = inputEditor.value;
        const language = langSelect.value;
        const runMode = this.container.querySelector('[data-results-view].is-active')?.dataset.resultsView || 'cases';

        if (!code) {
<<<<<<< HEAD
            this.renderCustomResult('Please enter some code to run.', '', '', 'error');
            this.setResultsView('custom');
            return;
        }

<<<<<<< Updated upstream
=======
        if (window.COLLEGE_COMPILER_DISABLED) {
            outputDiv.innerHTML = '<div class="output-error" style="background:#fef2f2; border:1px solid #fecaca; color:#dc2626; padding:12px; border-radius:8px; font-weight:600;"><i class="fas fa-lock"></i> Online Code Compiler is disabled for your institution.</div>';
            statusSpan.textContent = 'Disabled';
            statusSpan.style.color = '#dc3545';
            runBtn.disabled = true;
            runBtn.innerHTML = '<i class="fas fa-ban"></i> Compiler Disabled';
            return;
        }

        // Show loading state
>>>>>>> Stashed changes
        const startTime = performance.now();
        const summary = document.getElementById(`results-summary-${this.questionId}`);
        const caseList = document.getElementById(`case-list-${this.questionId}`);
        const caseDetail = document.getElementById(`case-detail-${this.questionId}`);
        if (runMode === 'cases') {
            this.hasJudgeResult = false;
            this.judgeDetails = [];
            caseList.innerHTML = '<div class="results-empty">Evaluating sample cases...</div>';
        }
        this.setResultsView(runMode);
        if (runMode === 'cases') {
            summary.hidden = false;
            summary.textContent = `Running ${language.toUpperCase()} test cases...`;
            caseDetail.innerHTML = `<div class="output-loading">
                <i class="fas fa-spinner fa-spin"></i> Running test cases...
            </div>`;
        } else {
            outputDiv.innerHTML = `<div class="output-loading">
                <i class="fas fa-spinner fa-spin"></i> Running custom input...
            </div>`;
        }
        runBtn.disabled = true;
        runBtn.innerHTML = '<i class="fas fa-spinner fa-spin"></i> Running...';
        this.setStatus('Executing...', 'info');

        try {
            const readCompilerResponse = async (response) => {
                const contentType = response.headers.get('content-type') || '';
                if (!contentType.toLowerCase().includes('application/json')) {
                    throw new Error('The compiler service is temporarily unavailable. Please try again shortly.');
                }
                try {
                    const data = await response.json();
                    if (!data || typeof data !== 'object' || Array.isArray(data)) {
                        throw new Error('Invalid compiler response shape');
                    }
                    return data;
                } catch {
                    throw new Error('The compiler service returned an invalid response. Please try again shortly.');
                }
            };

=======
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
>>>>>>> origin/my-lms-contribution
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
<<<<<<< HEAD
                    question_id: String(this.questionId),
                    custom_run: runMode === 'custom'
                })
            });

<<<<<<< Updated upstream
            let data;
=======
            if (response.status === 403) {
                const errData = await response.json().catch(() => ({}));
                const errMsg = errData.error || errData.message || 'Online Code Compiler is disabled for your institution.';
                outputDiv.innerHTML = `<div class="output-error" style="background:#fef2f2; border:1px solid #fecaca; color:#dc2626; padding:12px; border-radius:8px; font-weight:600;"><i class="fas fa-lock"></i> ${this.escapeHtml(errMsg)}</div>`;
                statusSpan.textContent = 'Disabled';
                statusSpan.style.color = '#dc3545';
                runBtn.disabled = true;
                runBtn.innerHTML = '<i class="fas fa-ban"></i> Compiler Disabled';
                return;
            }

>>>>>>> Stashed changes
            if (response.status === 202) {
                const queued = await readCompilerResponse(response);
                if (!queued.job_id) {
                    throw new Error('The compiler could not start this job. Please try again shortly.');
                }
                const statusUrl = response.headers.get('Location')
                    || `${this.apiEndpoint}${queued.job_id}/`;
=======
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
>>>>>>> origin/my-lms-contribution
                let completed = false;

                for (let attempt = 0; attempt < 30; attempt += 1) {
                    await new Promise(resolve => setTimeout(resolve, 1000));
<<<<<<< HEAD
                    let statusResponse;
                    try {
                        statusResponse = await fetch(statusUrl, {
                            method: 'GET',
                            cache: 'no-store',
                            headers: {'X-CSRFToken': this.getCSRFToken()}
                        });
                    } catch {
                        throw new Error('The compiler service is temporarily unavailable. Please try again shortly.');
                    }
                    const statusData = await readCompilerResponse(statusResponse);
                    if (!statusResponse.ok) {
                        throw new Error(statusData.error || 'The compiler service is temporarily unavailable. Please try again shortly.');
                    }
                    if (['queued', 'pending', 'received', 'started', 'retry'].includes(statusData.status)) {
                        this.setStatus(`Compiler queue: ${statusData.status}`, 'info');
                        continue;
                    }
=======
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
>>>>>>> origin/my-lms-contribution
                    data = statusData;
                    completed = true;
                    break;
                }

                if (!completed) {
<<<<<<< HEAD
                    throw new Error('The compiler did not finish within 30 seconds. Please try again shortly.');
                }
            } else {
                data = await readCompilerResponse(response);
                if (!response.ok) {
                    const errorMessage = data && typeof data.error === 'string'
                        ? data.error
                        : 'The compiler service is temporarily unavailable. Please try again shortly.';
                    throw new Error(errorMessage);
                }
            }

            const endTime = performance.now();
            const executionTime = Math.round(endTime - startTime);
            statsDiv.style.display = 'block';
            statsDiv.querySelector('.exec-time').textContent = executionTime;

            // Auto-update language selector if backend detected a different language
=======
                    throw new Error('The compiler is still processing this run. Please try again shortly.');
                }
            } else {
                data = await response.json().catch(() => ({}));
            }

>>>>>>> origin/my-lms-contribution
            if (data.language && langSelect.value !== data.language) {
                langSelect.value = data.language;
            }
            const executionTime = Math.round(performance.now() - startTime);
            statsDiv.hidden = false;
            statsDiv.querySelector('.exec-time').textContent = executionTime;

            const isConfigErrorVerdict = String(data.verdict || '').toLowerCase() === 'configuration error';
            const judgeData = runMode === 'custom'
                ? null
                : (!isConfigErrorVerdict && data.verdict)
                    ? {
                        verdict: data.verdict,
                        passed: data.passed,
                        total: data.total,
                        details: data.details
                    }
                    : (data.judge && data.judge.verdict ? data.judge : null);

            if (judgeData) {
<<<<<<< HEAD
                const verdict = this.renderJudgeResult(judgeData);
                this.setStatus(verdict, verdict === 'Accepted' ? 'success' : 'error');
            } else if (data.success === true) {
                this.renderCustomResult('Success', data.output, data.error);
                this.setResultsView('custom');
                this.setStatus('Success!', 'success');

            } else {
                this.renderCustomResult('Compilation/Execution Error', '', data.error, 'error');
                this.setResultsView('custom');
                this.setStatus('Error', 'error');
            }
        } catch (error) {
            this.renderCustomResult('Compiler unavailable', '', error.toString(), 'error');
            this.setResultsView('custom');
            this.setStatus('Error', 'error');
        } finally {
            runBtn.disabled = false;
            const activeView = this.container.querySelector('[data-results-view].is-active')?.dataset.resultsView;
            runBtn.innerHTML = activeView === 'custom'
                ? '<i class="fas fa-play"></i> Run Custom'
                : '<i class="fas fa-play"></i> Run Code';

            // Reset status after delay
            setTimeout(() => {
                if (statusSpan.textContent !== 'Ready') {
                    this.setStatus('Ready');
                }
            }, 3000);
=======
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
>>>>>>> origin/my-lms-contribution
        }
    }

    clearCode() {
<<<<<<< HEAD
        if (confirm('Are you sure you want to clear your code?')) {
            this.setCode('');
            this.showOutputPlaceholder(document.getElementById(`output-${this.questionId}`));
        }
=======
        const editor = document.getElementById(`code-${this.questionId}`);
        if (!editor.value || !confirm('Clear the code in this editor?')) return;
        editor.value = '';
        editor.dispatchEvent(new Event('input', { bubbles: true }));
        document.getElementById(`stats-${this.questionId}`).hidden = true;
        this.showOutputPlaceholder('Your code has been cleared.');
        this.setStatus('Editor cleared', 'ready');
>>>>>>> origin/my-lms-contribution
    }

    getCode() {
        return this.codeMirror
            ? this.codeMirror.getValue()
            : document.getElementById(`code-${this.questionId}`).value;
    }

    setCode(code) {
<<<<<<< HEAD
        if (this.codeMirror) {
            this.codeMirror.setValue(code);
        } else {
            document.getElementById(`code-${this.questionId}`).value = code;
        }
=======
        const editor = document.getElementById(`code-${this.questionId}`);
        editor.value = code || '';
        editor.dispatchEvent(new Event('input', { bubbles: true }));
>>>>>>> origin/my-lms-contribution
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
