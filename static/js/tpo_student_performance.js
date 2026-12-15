/* static/js/tpo_student_performance.js */

document.addEventListener("DOMContentLoaded", function () {
  const searchInput = document.getElementById("perfSearchInput");
  const tableBody = document.getElementById("perfTableBody");
  const showingStart = document.getElementById("showingStart");
  const showingEnd = document.getElementById("showingEnd");

  // Pre-fill and trigger client-side search if "search" query parameter exists
  const urlParams = new URLSearchParams(window.location.search);
  const searchParam = urlParams.get("search");
  if (searchParam && searchInput) {
    searchInput.value = searchParam;
    setTimeout(() => {
      searchInput.dispatchEvent(new Event("keyup"));
    }, 100);
  }

  const modal = document.getElementById("perfDetailModal");
  const closeBtn = modal ? modal.querySelector(".modal-close") : null;

  // Client-side Table Search
  if (searchInput && tableBody) {
    searchInput.addEventListener("keyup", function () {
      const query = this.value.toLowerCase().trim();
      const rows = tableBody.querySelectorAll("tr");
      let visibleCount = 0;

      rows.forEach(row => {
        const text = row.innerText.toLowerCase();
        if (text.includes(query)) {
          row.style.display = "";
          visibleCount++;
        } else {
          row.style.display = "none";
        }
      });

      if (showingStart && showingEnd) {
        showingStart.textContent = visibleCount > 0 ? "1" : "0";
        showingEnd.textContent = visibleCount.toString();
      }
    });
  }

  // Global function to open detailed student performance attempt modal
  let currentModalStudentId = null;
  const modalDownloadBtn = document.getElementById("modalDownloadStudentReportBtn");

  window.openStudentPerfModal = function (studentId) {
    if (!modal) return;
    currentModalStudentId = studentId || null;
    if (modalDownloadBtn) {
      modalDownloadBtn.style.display = currentModalStudentId ? "inline-flex" : "none";
    }

    fetch(`/tpo/performance/student-detail/${studentId}/`)
      .then(res => res.json())
      .then(data => {
        document.getElementById("perfModalStudentName").textContent = data.student_name || "Student Performance History";
        document.getElementById("perfModalUSN").textContent = `USN: ${data.usn || "—"}`;
        document.getElementById("perfModalCourse").textContent = `${data.course || "—"} | Yr ${data.year} Sem ${data.semester}`;

        // Populate Main Exam Logs
        const examBody = document.getElementById("perfModalExamLogs");
        if (examBody) {
          examBody.innerHTML = "";
          if (data.exam_logs && data.exam_logs.length > 0) {
            data.exam_logs.forEach(log => {
              const isNotTaken = log.taken === false || log.status === "Not Taken" || log.status === "Not Registered";
              const statusClass = log.status === "Passed"
                ? "status-badge excellent"
                : (isNotTaken ? "status-badge average" : "status-badge poor");
              const actionHtml = (!isNotTaken && log.result_id)
                ? `<button class="action-btn-view detailed-report-btn" data-type="exam" data-id="${log.result_id}" style="padding: 4px 8px; font-size: 0.85em; background-color: #28556f; color: #fff; border: none; border-radius: 4px; cursor: pointer; display: inline-flex; align-items: center; gap: 4px;"><i class="fas fa-file-alt"></i> Detailed Report</button>`
                : `<span style="color:#64748b;font-weight:600;font-size:0.85em;">—</span>`;
              const row = `
                <tr>
                  <td><strong>${log.title}</strong></td>
                  <td>${log.marks}</td>
                  <td><span class="score-pill exam-score">${log.pct}</span></td>
                  <td>${log.date}</td>
                  <td><span class="${statusClass}">${log.status}</span></td>
                  <td>${actionHtml}</td>
                </tr>`;
              examBody.insertAdjacentHTML("beforeend", row);
            });
          } else {
            examBody.innerHTML = `<tr><td colspan="6" style="text-align:center; padding:14px; color:#888;">No main exam attempts recorded.</td></tr>`;
          }
        }

        // Populate Practice Test Logs
        const practiceBody = document.getElementById("perfModalPracticeLogs");
        if (practiceBody) {
          practiceBody.innerHTML = "";
          if (data.practice_logs && data.practice_logs.length > 0) {
            data.practice_logs.forEach(log => {
              const isNotTaken = log.taken === false || log.status === "Not Taken" || log.status === "Not Registered";
              const statusClass = log.status === "Passed"
                ? "status-badge excellent"
                : (isNotTaken ? "status-badge average" : "status-badge poor");
              const actionHtml = (!isNotTaken && log.result_id)
                ? `<button class="action-btn-view detailed-report-btn" data-type="practice" data-id="${log.result_id}" style="padding: 4px 8px; font-size: 0.85em; background-color: #28556f; color: #fff; border: none; border-radius: 4px; cursor: pointer; display: inline-flex; align-items: center; gap: 4px;"><i class="fas fa-file-alt"></i> Detailed Report</button>`
                : `<span style="color:#64748b;font-weight:600;font-size:0.85em;">—</span>`;
              const row = `
                <tr>
                  <td><strong>${log.title}</strong></td>
                  <td>${log.marks}</td>
                  <td><span class="score-pill practice-score">${log.pct}</span></td>
                  <td>${log.date}</td>
                  <td><span class="${statusClass}">${log.status}</span></td>
                  <td>${actionHtml}</td>
                </tr>`;
              practiceBody.insertAdjacentHTML("beforeend", row);
            });
          } else {
            practiceBody.innerHTML = `<tr><td colspan="6" style="text-align:center; padding:14px; color:#888;">No practice test attempts recorded.</td></tr>`;
          }
        }

        modal.style.display = "flex";
        document.body.style.overflow = "hidden";
      })
      .catch(err => {
        console.error("Error fetching student performance details:", err);
      });
  };

  function closeModal() {
    if (modal) {
      modal.style.display = "none";
      document.body.style.overflow = "";
    }
  }

  // Close Modal Events
  if (closeBtn) {
    closeBtn.addEventListener("click", closeModal);
  }

  if (modal) {
    modal.addEventListener("click", (e) => {
      if (e.target.classList.contains("modal-overlay")) {
        closeModal();
      }
    });
  }

  // --- Student Detailed Report Drawer JS Logic ---
  const configEl = document.getElementById("tpo-config");
  const resultDetailUrl = configEl ? configEl.dataset.resultDetailUrl : "";
  const resultDetailPdfUrl = configEl ? configEl.dataset.resultDetailPdfUrl : "";

  const detailDrawer = document.getElementById("studentDetailDrawer");
  const detailBackdrop = document.getElementById("detailModalBackdrop");
  const detailCloseBtn = document.getElementById("detailDrawerCloseBtn");
  const detailDownloadPdfBtn = document.getElementById("detailDownloadPdfBtn");
  let activeDetailReport = { id: null, type: null, studentName: "" };

  const closeDetailDrawer = () => {
    if (detailDrawer && detailBackdrop) {
      detailDrawer.classList.add("hidden");
      detailBackdrop.classList.add("hidden");
      detailDrawer.setAttribute("aria-hidden", "true");
    }
  };

  if (detailCloseBtn) detailCloseBtn.addEventListener("click", closeDetailDrawer);
  if (detailBackdrop) detailBackdrop.addEventListener("click", closeDetailDrawer);

  if (detailDownloadPdfBtn) {
    detailDownloadPdfBtn.addEventListener("click", async () => {
      if (!activeDetailReport.id || !activeDetailReport.type || !resultDetailPdfUrl) return;
      const originalHtml = detailDownloadPdfBtn.innerHTML;
      detailDownloadPdfBtn.disabled = true;
      detailDownloadPdfBtn.innerHTML = `<i class="fas fa-spinner fa-spin"></i> Generating PDF...`;
      try {
        const pdfUrl = `${resultDetailPdfUrl}?type=${encodeURIComponent(activeDetailReport.type)}&id=${encodeURIComponent(activeDetailReport.id)}`;
        const resp = await fetch(pdfUrl, { credentials: "same-origin" });
        if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
        const blob = await resp.blob();
        let filename = `Student_Detailed_Report_${(activeDetailReport.studentName || "Student").replace(/[^a-zA-Z0-9_-]+/g, "_")}.pdf`;
        const disposition = resp.headers.get("Content-Disposition") || "";
        const match = disposition.match(/filename="?([^"]+)"?/i);
        if (match && match[1]) filename = match[1];
        const blobUrl = window.URL.createObjectURL(blob);
        const link = document.createElement("a");
        link.href = blobUrl;
        link.download = filename;
        document.body.appendChild(link);
        link.click();
        link.remove();
        setTimeout(() => window.URL.revokeObjectURL(blobUrl), 1000);
      } catch (err) {
        console.error("Failed to download student detail PDF:", err);
        alert("Failed to download Student Detailed Report PDF.");
      } finally {
        detailDownloadPdfBtn.innerHTML = originalHtml;
        detailDownloadPdfBtn.disabled = !activeDetailReport.id;
      }
    });
  }

  const examLogsTable = document.getElementById("perfModalExamLogs");
  const practiceLogsTable = document.getElementById("perfModalPracticeLogs");

  const handleReportBtnClick = (e) => {
    const btn = e.target.closest(".detailed-report-btn");
    if (btn) {
      const resultId = btn.dataset.id;
      const testType = btn.dataset.type;
      if (resultId && testType) {
        fetchAndShowDetail(resultId, testType);
      }
    }
  };

  if (examLogsTable) {
    examLogsTable.addEventListener("click", handleReportBtnClick);
  }
  if (practiceLogsTable) {
    practiceLogsTable.addEventListener("click", handleReportBtnClick);
  }

  function fetchAndShowDetail(resultId, testType) {
    if (!resultDetailUrl) {
      console.error("Error: Detail API URL not configured");
      return;
    }

    activeDetailReport = { id: resultId, type: testType, studentName: "" };
    if (detailDownloadPdfBtn) detailDownloadPdfBtn.disabled = true;
    
    const container = document.getElementById("drawerQuestionContainer");
    container.innerHTML = `<div class="drawer-loading"><i class="fas fa-spinner fa-spin"></i> Fetching detailed report from database...</div>`;
    
    if (detailDrawer && detailBackdrop) {
      detailDrawer.classList.remove("hidden");
      detailBackdrop.classList.remove("hidden");
      detailDrawer.setAttribute("aria-hidden", "false");
    }

    fetch(`${resultDetailUrl}?type=${testType}&id=${resultId}`)
      .then(res => {
        if (!res.ok) throw new Error("Network response was not ok");
        return res.json();
      })
      .then(data => {
        activeDetailReport.studentName = data.student?.name || "Student";
        if (detailDownloadPdfBtn) detailDownloadPdfBtn.disabled = false;
        document.getElementById("detailDrawerType").textContent = data.test_type;
        document.getElementById("detailStudentName").textContent = data.student.name;
        document.getElementById("detailStudentUsn").textContent = data.student.usn;
        document.getElementById("detailStudentEmail").textContent = data.student.email;
        document.getElementById("detailStudentCollege").textContent = data.student.college;
        document.getElementById("detailStudentCourse").textContent = data.student.course;
        document.getElementById("detailStudentYear").textContent = data.student.year;
        document.getElementById("detailStudentSemester").textContent = data.student.semester;
        document.getElementById("detailStudentSection").textContent = data.student.section;

        document.getElementById("detailMarksObtained").textContent = data.marks_obtained;
        const totalMarksEl = document.getElementById("detailTotalMarks");
        if (totalMarksEl) totalMarksEl.textContent = data.total_marks;
        document.getElementById("detailPercentage").textContent = `${data.percentage}%`;
        
        const statusBadge = document.getElementById("detailStatusBadge");
        statusBadge.textContent = data.status;
        statusBadge.className = `status-badge ${data.status.toLowerCase()}`;

        document.getElementById("detailAttemptedCount").textContent = data.attempted_questions;
        document.getElementById("detailCorrectCount").textContent = data.correct_answers;
        document.getElementById("detailWrongCount").textContent = data.wrong_answers;
        document.getElementById("detailTimeSpent").textContent = data.time_taken;
        document.getElementById("detailSubmittedAt").textContent = data.submitted_at;

        const switchesGroup = document.getElementById("detailTabSwitchesGroup");
        const modeGroup = document.getElementById("detailSubmissionModeGroup");
        if (testType === "exam") {
          switchesGroup.style.display = "block";
          modeGroup.style.display = "block";
          document.getElementById("detailTabSwitches").textContent = data.tab_switch_count ?? "0";
          document.getElementById("detailSubmissionMode").textContent = data.submission_mode ?? "—";
        } else {
          switchesGroup.style.display = "none";
          modeGroup.style.display = "none";
        }

        container.innerHTML = "";
        const breakdown = data.question_wise_breakdown || [];
        if (!breakdown.length) {
          container.innerHTML = `<div class="no-records-cell">No question details stored in database for this attempt.</div>`;
          return;
        }

        breakdown.forEach((q, idx) => {
          const itemDiv = document.createElement("div");
          itemDiv.className = `drawer-question-item ${q.correct ? "q-correct" : "q-incorrect"}`;
          
          let typeIcon = "fa-question-circle";
          if (q.type === "MCQ") typeIcon = "fa-list-ul";
          else if (q.type === "TF") typeIcon = "fa-check-double";
          else if (q.type === "DESC") typeIcon = "fa-align-left";
          else if (q.type === "VOICE") typeIcon = "fa-microphone";
          else if (q.type === "AI_INTERVIEW") typeIcon = "fa-comments";
          else if (q.type === "CODE" || q.type === "Code") typeIcon = "fa-code";

          let answerHtml = "";
          if (q.parsed_code) {
            answerHtml = `
              <div class="code-editor-header">
                <span><i class="fas fa-code"></i> ${q.parsed_code.language}</span>
              </div>
              <pre class="code-preview" style="background:#1e293b; color:#fff; padding:10px; border-radius:6px; overflow-x:auto;"><code>${escapeHtml(q.parsed_code.code)}</code></pre>
            `;
          } else {
            answerHtml = `<p class="response-text" style="font-weight:600; color:#334155; margin:0;">${escapeHtml(q.student_answer || "— (No Answer)")}</p>`;
          }

          let verdictHtml = "";
          if (q.type === "CODE" || q.type === "Code") {
            const passed = q.passed || 0;
            const total = q.total || 0;
            const badgeColor = q.correct ? "background:#dcfce7; color:#15803d;" : "background:#fee2e2; color:#b91c1c;";
            verdictHtml = `
              <div class="code-metrics" style="margin-top:10px; font-size:0.85em; display:flex; gap:15px;">
                <span><strong>Verdict:</strong> <span class="badge" style="${badgeColor}">${escapeHtml(q.verdict)}</span></span>
                <span><strong>Test Cases:</strong> <span class="badge" style="background:#e0f2fe; color:#0369a1;">${passed} / ${total} Passed</span></span>
              </div>
            `;
          }

          let evaluationHtml = "";
          if (q.type === "VOICE") {
            const evaluated = q.voice_response_evaluation_status === "evaluated";
            const statusLabels = {
              legacy_length_only: "Legacy length-only score · not content evaluated",
              needs_rubric: "Needs instructor grading criteria · not AI evaluated",
              too_short: "Legacy transcript below the old minimum length",
            };
            const sttAccuracyRationale = q.voice_response_stt_accuracy_rationale
              || "STT accuracy was not measured because the LMS does not save audio.";
            const combinedDecisionRationale = q.voice_response_combined_decision_rationale
              || "Combined pass/fail routing was skipped because STT accuracy is unavailable.";
            const matchedPoints = Array.isArray(q.voice_response_matched_points)
              ? q.voice_response_matched_points
              : [];
            const missingPoints = Array.isArray(q.voice_response_missing_points)
              ? q.voice_response_missing_points
              : [];
            const criterionResults = Array.isArray(q.voice_response_criteria)
              ? q.voice_response_criteria
              : [];
            const competencyProfile = Array.isArray(q.voice_response_competency_profile)
              ? q.voice_response_competency_profile
              : [];
            const competencyProfileHtml = competencyProfile.length
              ? `
                <h5>Workplace competency evidence profile</h5>
                <p>${escapeHtml(q.voice_response_competency_profile_note || "Practice feedback from this answer only; not a validated psychometric test.")}</p>
                ${competencyProfile.map(item => {
                  const scoreLabel = item.status === "assessed"
                    ? `Evidence level ${escapeHtml(item.score)}/3 in this answer`
                    : "Not assessed by this answer";
                  return `<p><strong>${escapeHtml(item.competency)} — ${scoreLabel}:</strong> ${escapeHtml(item.feedback)}${item.evidence ? `<br><strong>Evidence:</strong> ${escapeHtml(item.evidence)}` : ""}</p>`;
                }).join("")}
              `
              : "";
            evaluationHtml = `
              <div class="answer-key-section" style="margin-top:10px;">
                <h5 style="margin:0 0 6px 0;">Human Answer Quality: ${evaluated ? `${escapeHtml(q.voice_response_score)} / 100` : escapeHtml(statusLabels[q.voice_response_evaluation_status] || q.voice_response_evaluation_status || "Not evaluated")}</h5>
                ${evaluated ? `<p><strong>Layer 2 weighted rating:</strong> ${escapeHtml(q.voice_response_human_rating ?? "—")} / 3</p>` : ""}
                <p><strong>Layer 1 · STT accuracy:</strong> Not assessed. ${escapeHtml(sttAccuracyRationale)}</p>
                <p><strong>Combined routing:</strong> Skipped. ${escapeHtml(combinedDecisionRationale)}</p>
                <p>${escapeHtml(q.voice_response_feedback || q.voice_response_rationale || "No evaluation details are available for this attempt.")}</p>
                ${q.voice_response_rationale && q.voice_response_feedback ? `<p><strong>Rationale:</strong> ${escapeHtml(q.voice_response_rationale)}</p>` : ""}
                ${criterionResults.map(item => `<p><strong>${escapeHtml(item.criterion)} — ${escapeHtml(item.score)}/${escapeHtml(item.max_score ?? 5)}${item.weight_percent ? ` · ${escapeHtml(item.weight_percent)}%` : ""}:</strong> ${escapeHtml(item.feedback)}${item.evidence ? `<br><strong>Evidence:</strong> ${escapeHtml(item.evidence)}` : ""}</p>`).join("")}
                ${competencyProfileHtml}
                ${matchedPoints.length ? `<p><strong>Supported criteria:</strong> ${matchedPoints.map(escapeHtml).join("; ")}</p>` : ""}
                ${missingPoints.length ? `<p><strong>Missing criteria:</strong> ${missingPoints.map(escapeHtml).join("; ")}</p>` : ""}
              </div>
            `;
          } else if (q.type === "AI_INTERVIEW") {
            const evaluation = q.interview_evaluation || {};
            const criteria = Array.isArray(evaluation.criteria) ? evaluation.criteria : [];
            const roleRequirements = Array.isArray(evaluation.role_requirements) ? evaluation.role_requirements : [];
            evaluationHtml = `
              <div class="answer-key-section" style="margin-top:10px;">
                <h5 style="margin:0 0 6px 0;">AI Interview Evaluation: ${escapeHtml(q.interview_score ?? evaluation.overall_score ?? "Not evaluated")} / 100</h5>
                ${evaluation.summary ? `<p>${escapeHtml(evaluation.summary)}</p>` : ""}
                ${evaluation.score_rationale ? `<p><strong>Score rationale:</strong> ${escapeHtml(evaluation.score_rationale)}</p>` : ""}
                ${criteria.map(item => `<p><strong>${escapeHtml(item.name || item.key)} (${escapeHtml(item.score)}/5):</strong> ${escapeHtml(item.feedback)}${item.evidence ? `<br><strong>Evidence:</strong> ${escapeHtml(item.evidence)}` : ""}</p>`).join("")}
                ${roleRequirements.map(item => `<p><strong>${escapeHtml(item.requirement)} (${escapeHtml(item.score)}/5):</strong> ${escapeHtml(item.feedback)}${item.evidence ? `<br><strong>Evidence:</strong> ${escapeHtml(item.evidence)}` : ""}</p>`).join("")}
                ${Array.isArray(evaluation.strengths) && evaluation.strengths.length ? `<p><strong>Strengths:</strong> ${evaluation.strengths.map(escapeHtml).join("; ")}</p>` : ""}
                ${Array.isArray(evaluation.improvements) && evaluation.improvements.length ? `<p><strong>Improvements:</strong> ${evaluation.improvements.map(escapeHtml).join("; ")}</p>` : ""}
                ${evaluation.next_step ? `<p><strong>Next step:</strong> ${escapeHtml(evaluation.next_step)}</p>` : ""}
              </div>
            `;
          }

          itemDiv.innerHTML = `
            <div class="q-item-header">
              <span class="q-item-number"><i class="fas ${typeIcon}"></i> Question ${idx + 1} (${q.type})</span>
              <span class="q-item-score ${q.correct ? "score-pass" : "score-fail"}">
                ${q.marks_awarded} Marks
              </span>
            </div>
            <div class="q-item-body">
              <p class="question-text-view" style="font-size:0.95em; color:#1f2937; margin:0 0 10px 0;">${escapeHtml(q.question_text)}</p>
              
              <div class="response-section" style="background:#f8fafc; padding:10px; border-radius:8px; margin-bottom:10px;">
                <h5 style="margin:0 0 6px 0; color:#475569; font-size:0.85em;">Student Response:</h5>
                ${answerHtml}
              </div>

              ${evaluationHtml}

              <div class="answer-key-section" style="background:#f0fdf4; padding:10px; border-radius:8px; border:1px solid #dcfce7;">
                <h5 style="margin:0 0 6px 0; color:#166534; font-size:0.85em;">Correct Answer / Criteria:</h5>
                <p class="correct-text" style="font-weight:600; color:#15803d; margin:0;">${escapeHtml(q.correct_answer || "—")}</p>
              </div>

              ${verdictHtml}
            </div>
          `;
          container.appendChild(itemDiv);
        });
      })
      .catch(err => {
        console.error(err);
        container.innerHTML = `<div class="drawer-error"><i class="fas fa-exclamation-triangle"></i> Failed to retrieve detailed metrics from database.</div>`;
      });
  }

  function escapeHtml(str) {
    if (!str) return "";
    return str.toString()
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#039;");
  }

  // Initialize Chart.js Analytics
  const pData = window.perfChartData || { labels: [], exam_avg: [], practice_avg: [], overall_avg: [] };

  // 1. Grouped Bar Chart (Exam vs Practice vs Overall)
  const barCanvas = document.getElementById("performanceChart");
  if (barCanvas && typeof Chart !== "undefined") {
    new Chart(barCanvas.getContext("2d"), {
      type: "bar",
      data: {
        labels: pData.labels.length > 0 ? pData.labels : ["No Data"],
        datasets: [
          {
            label: "Exam Avg (%)",
            data: pData.exam_avg.length > 0 ? pData.exam_avg : [0],
            backgroundColor: "#3b82f6",
            borderRadius: 6,
          },
          {
            label: "Practice Avg (%)",
            data: pData.practice_avg.length > 0 ? pData.practice_avg : [0],
            backgroundColor: "#f59e0b",
            borderRadius: 6,
          },
          {
            label: "Overall Avg (%)",
            data: pData.overall_avg.length > 0 ? pData.overall_avg : [0],
            backgroundColor: "#10b981",
            borderRadius: 6,
          }
        ]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: {
            position: "top",
            labels: { font: { family: "Century Gothic", weight: "bold" } }
          },
          tooltip: {
            callbacks: {
              label: (context) => `${context.dataset.label}: ${context.raw}%`
            }
          }
        },
        scales: {
          y: {
            beginAtZero: true,
            max: 100,
            ticks: { callback: (val) => val + "%" }
          }
        }
      }
    });
  }

  // 2. Doughnut Chart (Performance Tier Breakdown)
  const doughnutCanvas = document.getElementById("perfDoughnutChart");
  if (doughnutCanvas && typeof Chart !== "undefined" && tableBody) {
    const rows = tableBody.querySelectorAll("tr");
    let excellentCount = 0, goodCount = 0, averageCount = 0, poorCount = 0;

    rows.forEach(row => {
      const badge = row.querySelector(".status-badge");
      if (badge) {
        if (badge.classList.contains("excellent")) excellentCount++;
        else if (badge.classList.contains("good")) goodCount++;
        else if (badge.classList.contains("average")) averageCount++;
        else if (badge.classList.contains("poor")) poorCount++;
      }
    });

    const totalCount = excellentCount + goodCount + averageCount + poorCount;
    const donutData = totalCount > 0 ? [excellentCount, goodCount, averageCount, poorCount] : [0, 0, 0, 1];

    new Chart(doughnutCanvas.getContext("2d"), {
      type: "doughnut",
      data: {
        labels: ["Excellent", "Good", "Average", "Needs Focus"],
        datasets: [
          {
            data: donutData,
            backgroundColor: ["#10b981", "#3b82f6", "#f59e0b", "#ef4444"],
            borderWidth: 2,
            borderColor: "#ffffff"
          }
        ]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        cutout: "70%",
        plugins: {
          legend: { display: false }
        }
      }
    });
  }

  // 3. TPO Overview circular progress ring / gauge
  const tpoGaugeCanvas = document.getElementById("tpoOverviewGauge");
  if (tpoGaugeCanvas && typeof Chart !== "undefined") {
    const avgScore = parseFloat(tpoGaugeCanvas.dataset.score) || 0;
    const remaining = Math.max(0, 100 - avgScore);
    let color = "#ef4444";
    if (avgScore >= 90) color = "#10b981";
    else if (avgScore >= 75) color = "#059669";
    else if (avgScore >= 50) color = "#f59e0b";
    else if (avgScore >= 25) color = "#f97316";

    new Chart(tpoGaugeCanvas.getContext("2d"), {
      type: "doughnut",
      data: {
        datasets: [{
          data: [avgScore, remaining],
          backgroundColor: [color, "#e2e8f0"],
          borderWidth: 0
        }]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        cutout: "82%",
        plugins: {
          legend: { display: false },
          tooltip: { enabled: false }
        },
        animation: { duration: 1200 }
      }
    });
  }

  // 4. Multi-Select Filter Dropdowns & Export Excel href synchronization
  const filterForm = document.getElementById("perfFilterForm");
  const exportLink = document.getElementById("tpoExportExcelLink");
  const multiselects = Array.from(document.querySelectorAll(".tpo-multiselect"));

  const syncExportHref = () => {
    if (!filterForm || !exportLink) return;
    const base = exportLink.dataset.baseUrl || exportLink.getAttribute("href").split("?")[0];
    const fd = new FormData(filterForm);
    const params = new URLSearchParams();
    for (const [k, v] of fd.entries()) {
      if (v) params.append(k, String(v));
    }
    const qs = params.toString();
    exportLink.href = qs ? `${base}?${qs}` : base;
  };

  function updateMultiselectState(ms) {
    const triggerText = ms.querySelector(".tpo-ms-text");
    const defaultLabel = ms.dataset.defaultLabel || "All";
    const pluralLabel = ms.dataset.pluralLabel || "Selected";
    const allCb = ms.querySelector(".tpo-ms-all-cb");
    const optionCbs = Array.from(ms.querySelectorAll(".tpo-ms-option input[type='checkbox']"));
    const checkedCbs = optionCbs.filter(cb => cb.checked);

    if (triggerText) {
      if (checkedCbs.length === 0) {
        triggerText.textContent = defaultLabel;
      } else if (checkedCbs.length === 1) {
        const labelSpan = checkedCbs[0].closest(".tpo-ms-option")?.querySelector("span");
        triggerText.textContent = labelSpan ? labelSpan.textContent.trim() : `1 Selected`;
      } else {
        triggerText.textContent = `${checkedCbs.length} ${pluralLabel}`;
      }
    }

    if (allCb) {
      allCb.disabled = optionCbs.length === 0;
      allCb.checked = optionCbs.length > 0 && checkedCbs.length === optionCbs.length;
      allCb.indeterminate = checkedCbs.length > 0 && checkedCbs.length < optionCbs.length;
    }
  }

  multiselects.forEach(ms => {
    const trigger = ms.querySelector(".tpo-ms-trigger");
    const allCb = ms.querySelector(".tpo-ms-all-cb");
    const searchBox = ms.querySelector(".tpo-ms-search");
    const optionLabels = Array.from(ms.querySelectorAll(".tpo-ms-option"));

    if (trigger) {
      trigger.addEventListener("click", (e) => {
        e.stopPropagation();
        const willOpen = !ms.classList.contains("open");
        multiselects.forEach(other => {
          other.classList.remove("open");
          other.querySelector(".tpo-ms-trigger")?.setAttribute("aria-expanded", "false");
        });
        if (willOpen) {
          ms.classList.add("open");
          trigger.setAttribute("aria-expanded", "true");
          if (searchBox) searchBox.focus();
        }
      });
    }

    ms.addEventListener("click", (e) => e.stopPropagation());

    if (allCb) {
      allCb.addEventListener("change", () => {
        const checked = allCb.checked;
        optionLabels.forEach(lbl => {
          if (lbl.style.display !== "none") {
            const cb = lbl.querySelector("input[type='checkbox']");
            if (cb) cb.checked = checked;
          }
        });
        updateMultiselectState(ms);
        syncExportHref();
      });
    }

    optionLabels.forEach(lbl => {
      const cb = lbl.querySelector("input[type='checkbox']");
      if (cb) {
        cb.addEventListener("change", () => {
          updateMultiselectState(ms);
          syncExportHref();
        });
      }
    });

    if (searchBox) {
      searchBox.addEventListener("input", () => {
        const term = searchBox.value.toLowerCase().trim();
        optionLabels.forEach(lbl => {
          const txt = lbl.textContent.toLowerCase();
          lbl.style.display = txt.includes(term) ? "" : "none";
        });
      });
    }

    updateMultiselectState(ms);
  });

  document.addEventListener("click", () => {
    multiselects.forEach(ms => {
      ms.classList.remove("open");
      ms.querySelector(".tpo-ms-trigger")?.setAttribute("aria-expanded", "false");
    });
  });

  if (filterForm) {
    filterForm.querySelectorAll("select").forEach(sel => sel.addEventListener("change", syncExportHref));
  }
  syncExportHref();

  // 5. Directory Student Row Selection & Report Download
  const selectAllCb = document.getElementById("selectAllStudentsCb");
  const downloadSelectedBtn = document.getElementById("tpoDownloadSelectedBtn");
  const clearSelectionBtn = document.getElementById("tpoClearSelectionBtn");
  const selectedCountEl = document.getElementById("selectedStudentCount");
  const selectedReportForm = document.getElementById("tpoSelectedReportForm");
  const selectedStudentsInput = document.getElementById("tpoSelectedStudentsInput");

  function getRowCheckboxes() {
    return tableBody ? Array.from(tableBody.querySelectorAll(".row-student-cb")) : [];
  }

  function getVisibleRowCheckboxes() {
    return getRowCheckboxes().filter(cb => {
      const tr = cb.closest("tr");
      return tr && tr.style.display !== "none";
    });
  }

  function syncSelectionUI() {
    const allCbs = getRowCheckboxes();
    const checkedAll = allCbs.filter(cb => cb.checked);
    allCbs.forEach(cb => {
      const tr = cb.closest("tr");
      if (tr) tr.classList.toggle("row-selected", cb.checked);
    });

    const visibleCbs = getVisibleRowCheckboxes();
    const visibleChecked = visibleCbs.filter(cb => cb.checked);
    if (selectAllCb) {
      selectAllCb.disabled = visibleCbs.length === 0;
      selectAllCb.checked = visibleCbs.length > 0 && visibleChecked.length === visibleCbs.length;
      selectAllCb.indeterminate = visibleChecked.length > 0 && visibleChecked.length < visibleCbs.length;
    }

    if (selectedCountEl) {
      selectedCountEl.textContent = String(checkedAll.length);
    }
    if (downloadSelectedBtn) {
      downloadSelectedBtn.disabled = checkedAll.length === 0;
    }
    if (clearSelectionBtn) {
      clearSelectionBtn.style.display = checkedAll.length > 0 ? "inline-flex" : "none";
    }
  }

  function triggerSelectedStudentsDownload(studentIds) {
    if (!selectedReportForm || !selectedStudentsInput || !studentIds.length) return;
    selectedStudentsInput.value = studentIds.join(",");
    const filterContainer = document.getElementById("tpoSelectedFilterParams");
    if (filterContainer && filterForm) {
      filterContainer.innerHTML = "";
      const fd = new FormData(filterForm);
      for (const [k, v] of fd.entries()) {
        if (["exam", "practice", "date_filter"].includes(k) && v) {
          const inp = document.createElement("input");
          inp.type = "hidden";
          inp.name = k;
          inp.value = String(v);
          filterContainer.appendChild(inp);
        }
      }
    }
    selectedReportForm.submit();
  }

  if (tableBody) {
    tableBody.addEventListener("change", (e) => {
      if (e.target.classList.contains("row-student-cb")) {
        syncSelectionUI();
      }
    });
  }

  if (selectAllCb) {
    selectAllCb.addEventListener("change", () => {
      const targetChecked = selectAllCb.checked;
      getVisibleRowCheckboxes().forEach(cb => {
        cb.checked = targetChecked;
      });
      syncSelectionUI();
    });
  }

  if (clearSelectionBtn) {
    clearSelectionBtn.addEventListener("click", () => {
      getRowCheckboxes().forEach(cb => {
        cb.checked = false;
      });
      syncSelectionUI();
    });
  }

  if (downloadSelectedBtn) {
    downloadSelectedBtn.addEventListener("click", () => {
      const selectedIds = getRowCheckboxes()
        .filter(cb => cb.checked)
        .map(cb => cb.value)
        .filter(Boolean);
      triggerSelectedStudentsDownload(selectedIds);
    });
  }

  if (modalDownloadBtn) {
    modalDownloadBtn.addEventListener("click", () => {
      if (currentModalStudentId) {
        triggerSelectedStudentsDownload([currentModalStudentId]);
      }
    });
  }

  if (searchInput) {
    searchInput.addEventListener("keyup", syncSelectionUI);
  }

  syncSelectionUI();
});
