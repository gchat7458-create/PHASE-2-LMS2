// ============================================================================
// admin_dashboard.js — Atom LMS Futuristic Command Center Controller (v3.0)
// ============================================================================

document.addEventListener("DOMContentLoaded", () => {
  const root = document.getElementById("adminDashboard");
  if (!root) return;

  const statsUrl = root.dataset.statsUrl || "/api/admin/admin/dashboard/stats/";
  const trackerSection = document.getElementById("trackerSection");
  const trackerApiUrl = trackerSection?.dataset.trackerUrl || "/api/admin/admin/dashboard/tracker/";
  const trackerDownloadUrl = trackerSection?.dataset.downloadUrl || "/api/admin/admin/dashboard/tracker/download/";
  const trackerResendUrl = trackerSection?.dataset.resendUrl || "/api/admin/admin/dashboard/tracker/resend-verification/";

  let trackerState = null;
  let activeTab = "daily";
  let chartMode = "all";
  let activityChartInstance = null;
  let funnelChartInstance = null;
  let lastRenderedRows = [];
  let lastHeaders = [];

  // --------------------------------------------------------------------------
  // 1. Utilities (XSS escaping & CSRF)
  // --------------------------------------------------------------------------
  function escapeHtml(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function getCSRFToken() {
    const tokenEl = document.querySelector('input[name="csrfmiddlewaretoken"]');
    if (tokenEl && tokenEl.value) return tokenEl.value;
    const cookie = document.cookie.split(";").find(c => c.trim().startsWith("csrftoken="));
    return cookie ? decodeURIComponent(cookie.split("=")[1]) : "";
  }

  // --------------------------------------------------------------------------
  // 2. Live Digital HUD Clock & Pointer Spotlight Glow
  // --------------------------------------------------------------------------
  const clockEl = document.getElementById("dashLiveClock");
  function updateClock() {
    if (!clockEl) return;
    const now = new Date();
    const hh = String(now.getHours()).padStart(2, "0");
    const mm = String(now.getMinutes()).padStart(2, "0");
    const ss = String(now.getSeconds()).padStart(2, "0");
    clockEl.textContent = `${hh}:${mm}:${ss}`;
  }
  updateClock();
  setInterval(updateClock, 1000);

  document.querySelectorAll(".spotlight-card").forEach(card => {
    card.addEventListener("mousemove", (e) => {
      const rect = card.getBoundingClientRect();
      card.style.setProperty("--mx", `${e.clientX - rect.left}px`);
      card.style.setProperty("--my", `${e.clientY - rect.top}px`);
    });
  });

  // --------------------------------------------------------------------------
  // 3. Cyber Dark / Clean Light Theme Switcher
  // --------------------------------------------------------------------------
  const themeToggleBtn = document.getElementById("dashThemeToggle");
  const themeLabelEl = document.getElementById("dashThemeLabel");
  const themeIconEl = document.getElementById("dashThemeIcon");

  function isDarkThemeActive() {
    return root.classList.contains("cyber-dark") || document.body.classList.contains("dark-mode");
  }

  function applyDashTheme(mode) {
    const cyber = mode === "dark";
    root.classList.toggle("cyber-dark", cyber);
    document.body.classList.toggle("dash-cyber-dark", cyber);
    if (themeLabelEl) themeLabelEl.textContent = cyber ? "Clean Light" : "Cyber Dark";
    if (themeIconEl) themeIconEl.textContent = cyber ? "☀" : "◐";
    try {
      localStorage.setItem("admin_dash_theme", cyber ? "dark" : "light");
    } catch (_) { /* storage optional */ }
    if (trackerState) {
      renderCharts(trackerState);
    }
  }

  try {
    const savedTheme = localStorage.getItem("admin_dash_theme");
    if (savedTheme === "dark") applyDashTheme("dark");
  } catch (_) { /* ignore */ }

  themeToggleBtn?.addEventListener("click", () => {
    applyDashTheme(root.classList.contains("cyber-dark") ? "light" : "dark");
  });

  // --------------------------------------------------------------------------
  // 4. Live Telemetry Stat Cards Polling
  // --------------------------------------------------------------------------
  const refs = {
    students: document.getElementById("stat-students"),
    colleges: document.getElementById("stat-colleges"),
    courses: document.getElementById("stat-courses"),
    trainers: document.getElementById("stat-trainers"),
    domains: document.getElementById("stat-domains"),
    exams: document.getElementById("stat-exams"),
    sessions: document.getElementById("stat-sessions"),
    feedback: document.getElementById("stat-feedback"),
    activeCollegesNote: document.getElementById("stat-active-colleges-note"),
    sectionsNote: document.getElementById("stat-sections-note"),
    subdomainsNote: document.getElementById("stat-subdomains-note"),
    scheduledExamsNote: document.getElementById("stat-scheduled-exams-note"),
    todaySessionsNote: document.getElementById("stat-today-sessions-note"),
    updatedAt: document.getElementById("statsUpdatedAt")
  };

  const prevValues = {
    students: 0, colleges: 0, courses: 0, trainers: 0,
    domains: 0, exams: 0, sessions: 0, feedback: 0
  };

  function animateValue(el, start, end, duration = 700) {
    if (!el) return;
    clearInterval(el.timer);
    const range = end - start;
    if (range === 0) {
      el.textContent = end.toLocaleString();
      return;
    }
    let current = start;
    const stepTime = Math.max(Math.abs(Math.floor(duration / range)), 16);
    const increment = end > start
      ? Math.ceil(range / (duration / stepTime))
      : Math.floor(range / (duration / stepTime));

    el.timer = setInterval(() => {
      current += increment;
      if ((increment > 0 && current >= end) || (increment < 0 && current <= end)) {
        clearInterval(el.timer);
        el.textContent = end.toLocaleString();
      } else {
        el.textContent = Math.floor(current).toLocaleString();
      }
    }, stepTime);
  }

  function applyStats(stats, updatedAt) {
    if (!stats) return;
    animateValue(refs.students, prevValues.students, Number(stats.students || 0));
    animateValue(refs.colleges, prevValues.colleges, Number(stats.colleges || 0));
    animateValue(refs.courses, prevValues.courses, Number(stats.courses || 0));
    animateValue(refs.trainers, prevValues.trainers, Number(stats.trainers || 0));
    animateValue(refs.domains, prevValues.domains, Number(stats.domains || 0));
    animateValue(refs.exams, prevValues.exams, Number(stats.exams || 0));
    animateValue(refs.sessions, prevValues.sessions, Number(stats.sessions || 0));
    animateValue(refs.feedback, prevValues.feedback, Number(stats.feedback_entries || 0));

    prevValues.students = Number(stats.students || 0);
    prevValues.colleges = Number(stats.colleges || 0);
    prevValues.courses = Number(stats.courses || 0);
    prevValues.trainers = Number(stats.trainers || 0);
    prevValues.domains = Number(stats.domains || 0);
    prevValues.exams = Number(stats.exams || 0);
    prevValues.sessions = Number(stats.sessions || 0);
    prevValues.feedback = Number(stats.feedback_entries || 0);

    if (refs.activeCollegesNote) refs.activeCollegesNote.textContent = `${stats.active_colleges || 0} currently active`;
    if (refs.sectionsNote) refs.sectionsNote.textContent = `Sections: ${stats.sections || 0}`;
    if (refs.subdomainsNote) refs.subdomainsNote.textContent = `Subdomains: ${stats.subdomains || 0}`;
    if (refs.scheduledExamsNote) refs.scheduledExamsNote.textContent = `Scheduled: ${stats.scheduled_exams || 0}`;
    if (refs.todaySessionsNote) refs.todaySessionsNote.textContent = `Today: ${stats.today_sessions || 0}`;
    if (refs.updatedAt) refs.updatedAt.textContent = `Synced ${updatedAt || "just now"}`;
  }

  async function refreshStats(isInitial = false) {
    try {
      const res = await fetch(statsUrl, { headers: { "X-Requested-With": "XMLHttpRequest" } });
      if (!res.ok) throw new Error(`HTTP error ${res.status}`);
      const data = await res.json();
      applyStats(data.stats, data.updated_at);
    } catch (_) {
      if (isInitial) {
        prevValues.students = Number(refs.students?.textContent || 0);
        prevValues.colleges = Number(refs.colleges?.textContent || 0);
        prevValues.courses = Number(refs.courses?.textContent || 0);
        prevValues.trainers = Number(refs.trainers?.textContent || 0);
        prevValues.domains = Number(refs.domains?.textContent || 0);
        prevValues.exams = Number(refs.exams?.textContent || 0);
        prevValues.sessions = Number(refs.sessions?.textContent || 0);
        prevValues.feedback = Number(refs.feedback?.textContent || 0);
      }
    }
  }

  refreshStats(true);
  setInterval(() => refreshStats(false), 30000);

  // --------------------------------------------------------------------------
  // 5. Jump-to-Tab Wiring (Stat Cards & KPI Cards)
  // --------------------------------------------------------------------------
  function activateTabAndScroll(tabName) {
    if (!tabName) return;
    const tabBtn = document.querySelector(`.tracker-tab[data-tab="${tabName}"]`);
    if (tabBtn) {
      document.querySelectorAll(".tracker-tab").forEach(t => t.classList.remove("active"));
      tabBtn.classList.add("active");
      activeTab = tabName;
      renderTrackerTable();
    }
    const tabBar = document.querySelector(".tracker-tab-bar") || trackerSection;
    tabBar?.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  document.querySelectorAll(".interactive-stat[data-jump-tab]").forEach(card => {
    card.addEventListener("click", () => activateTabAndScroll(card.dataset.jumpTab));
  });

  document.querySelectorAll(".tracker-kpi[data-kpi-tab]").forEach(kpi => {
    kpi.addEventListener("click", () => activateTabAndScroll(kpi.dataset.kpiTab));
  });

  if (!trackerSection) return;

  // --------------------------------------------------------------------------
  // 6. Interactive Chart.js Analytics Deck + Funnel Pipeline
  // --------------------------------------------------------------------------
  function renderFallbackBars(dailyList) {
    const chartEl = document.getElementById("trackerTrendChart");
    if (!chartEl) return;
    chartEl.style.display = "flex";
    if (!dailyList.length) {
      chartEl.innerHTML = `<div style="margin:auto;font-size:0.8rem;color:var(--dash-text-muted);">No activity in selected range.</div>`;
      return;
    }
    const slice = dailyList.slice(-31);
    const maxVal = Math.max(
      1,
      ...slice.map(d => Math.max(
        (d.exams_created || 0) + (d.exams_scheduled || 0) + (d.exam_submissions || 0),
        (d.students_registered || 0) + (d.emails_sent || 0) + (d.passwords_set || 0) + (d.logins || 0)
      ))
    );
    chartEl.innerHTML = slice.map(d => {
      const exTotal = (d.exams_created || 0) + (d.exams_scheduled || 0) + (d.exam_submissions || 0);
      const authTotal = (d.students_registered || 0) + (d.emails_sent || 0) + (d.passwords_set || 0) + (d.logins || 0);
      const exH = exTotal > 0 ? Math.max(8, Math.round((exTotal / maxVal) * 74)) : 2;
      const auH = authTotal > 0 ? Math.max(8, Math.round((authTotal / maxVal) * 74)) : 2;
      const shortDate = String(d.date_label || d.date || "").slice(0, 6);
      const tip = `${d.date_label}: ${d.exams_created} created, ${d.exams_scheduled} sched, ${d.exam_submissions} sub | ${d.students_registered} reg, ${d.logins} logins`;
      return `
        <div class="trend-col" title="${escapeHtml(tip)}">
          <div class="trend-bars-pair">
            <div class="trend-bar exams" style="height:${exH}px"></div>
            <div class="trend-bar auth" style="height:${auH}px"></div>
          </div>
          <span class="trend-lbl">${escapeHtml(shortDate)}</span>
        </div>`;
    }).join("");
  }

  function renderFunnelBars(summary) {
    const container = document.getElementById("dashFunnelBars");
    if (!container || !summary) return;
    const reg = Math.max(1, Number(summary.students_registered || 0));
    const steps = [
      { label: "Students Registered", val: Number(summary.students_registered || 0), pct: summary.students_registered ? 100 : 0 },
      { label: "Emails Delivered", val: Number(summary.emails_sent || 0), pct: Math.min(100, Math.round((Number(summary.emails_sent || 0) / reg) * 100)) },
      { label: "Passwords Verified", val: Number(summary.passwords_set || 0), pct: Number(summary.verification_rate_pct ?? 0) },
      { label: "Unique Student Logins", val: Number(summary.unique_logins || 0), pct: Number(summary.login_rate_pct ?? 0) },
      { label: "Students Taken Exam", val: Number(summary.students_taken || 0), pct: Math.min(100, Math.round((Number(summary.students_taken || 0) / reg) * 100)) }
    ];
    container.innerHTML = steps.map(st => `
      <div class="funnel-step">
        <div class="funnel-step-top">
          <span>${escapeHtml(st.label)}</span>
          <span class="funnel-step-pct">${st.val.toLocaleString()} (${st.pct}%)</span>
        </div>
        <div class="funnel-track"><div class="funnel-fill" style="width:${Math.max(4, st.pct)}%"></div></div>
      </div>
    `).join("");
  }

  function renderCharts(t) {
    if (!t) return;
    const dailyList = (t.daily_breakdown || []).slice(-31);
    renderFunnelBars(t.summary || {});

    const canvasMain = document.getElementById("dashActivityChart");
    const canvasFunnel = document.getElementById("dashFunnelChart");
    const fallbackEl = document.getElementById("trackerTrendChart");

    if (typeof Chart === "undefined" || !canvasMain) {
      if (canvasMain) canvasMain.style.display = "none";
      renderFallbackBars(dailyList);
      return;
    }

    if (fallbackEl) fallbackEl.style.display = "none";
    canvasMain.style.display = "block";

    const dark = isDarkThemeActive();
    const tickColor = dark ? "#93a79c" : "#55645c";
    const gridColor = dark ? "rgba(255,255,255,0.08)" : "rgba(15,23,42,0.07)";
    const labels = dailyList.map(d => String(d.date_label || d.date || "").slice(0, 10));

    const dsByMode = {
      exams: [
        {
          label: "Exams Scheduled",
          data: dailyList.map(d => Number(d.exams_scheduled || 0)),
          borderColor: "#008037",
          backgroundColor: "rgba(0, 128, 55, 0.16)",
          tension: 0.35,
          fill: true,
          borderWidth: 2.3
        },
        {
          label: "Exam Submissions",
          data: dailyList.map(d => Number(d.exam_submissions || 0)),
          borderColor: "#10b981",
          backgroundColor: "rgba(16, 185, 129, 0.12)",
          tension: 0.35,
          fill: true,
          borderWidth: 2
        }
      ],
      auth: [
        {
          label: "Students Registered",
          data: dailyList.map(d => Number(d.students_registered || 0)),
          borderColor: "#008037",
          backgroundColor: "rgba(0, 128, 55, 0.16)",
          tension: 0.35,
          fill: true,
          borderWidth: 2.3
        },
        {
          label: "Logins",
          data: dailyList.map(d => Number(d.logins || 0)),
          borderColor: dark ? "#f3f7f4" : "#090d0b",
          backgroundColor: dark ? "rgba(243,247,244,0.08)" : "rgba(9,13,11,0.08)",
          tension: 0.35,
          fill: true,
          borderWidth: 2
        },
        {
          label: "Passwords Set",
          data: dailyList.map(d => Number(d.passwords_set || 0)),
          borderColor: "#34d399",
          backgroundColor: "rgba(52, 211, 153, 0.1)",
          tension: 0.35,
          fill: false,
          borderWidth: 2
        }
      ],
      sessions: [
        {
          label: "Sessions Scheduled",
          data: dailyList.map(d => Number(d.sessions_scheduled || 0)),
          borderColor: "#008037",
          backgroundColor: "rgba(0, 128, 55, 0.16)",
          tension: 0.35,
          fill: true,
          borderWidth: 2.3
        },
        {
          label: "Attendance Present",
          data: dailyList.map(d => Number(d.attendance_present || 0)),
          borderColor: "#10b981",
          backgroundColor: "rgba(16, 185, 129, 0.12)",
          tension: 0.35,
          fill: true,
          borderWidth: 2
        },
        {
          label: "Feedback Submitted",
          data: dailyList.map(d => Number(d.feedback_submitted || 0)),
          borderColor: dark ? "#f3f7f4" : "#090d0b",
          backgroundColor: "transparent",
          tension: 0.35,
          fill: false,
          borderWidth: 2
        }
      ],
      all: [
        {
          label: "Exam Submissions",
          data: dailyList.map(d => Number(d.exam_submissions || 0)),
          borderColor: "#008037",
          backgroundColor: "rgba(0, 128, 55, 0.18)",
          tension: 0.35,
          fill: true,
          borderWidth: 2.4
        },
        {
          label: "User Logins",
          data: dailyList.map(d => Number(d.logins || 0)),
          borderColor: dark ? "#34d399" : "#090d0b",
          backgroundColor: dark ? "rgba(52, 211, 153, 0.12)" : "rgba(9, 13, 11, 0.08)",
          tension: 0.35,
          fill: true,
          borderWidth: 2.2
        },
        {
          label: "Attendance Present",
          data: dailyList.map(d => Number(d.attendance_present || 0)),
          borderColor: "#10b981",
          backgroundColor: "transparent",
          borderDash: [5, 4],
          tension: 0.35,
          fill: false,
          borderWidth: 2
        }
      ]
    };

    if (activityChartInstance) activityChartInstance.destroy();
    activityChartInstance = new Chart(canvasMain, {
      type: "line",
      data: {
        labels,
        datasets: dsByMode[chartMode] || dsByMode.all
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        interaction: { mode: "index", intersect: false },
        plugins: {
          legend: {
            labels: { color: tickColor, boxWidth: 12, font: { weight: "700", size: 11 } }
          }
        },
        scales: {
          x: {
            ticks: { color: tickColor, maxRotation: 0, autoSkip: true, font: { size: 10 } },
            grid: { display: false }
          },
          y: {
            beginAtZero: true,
            ticks: { color: tickColor, precision: 0, font: { size: 10 } },
            grid: { color: gridColor }
          }
        }
      }
    });

    if (canvasFunnel && t.summary) {
      const s = t.summary;
      if (funnelChartInstance) funnelChartInstance.destroy();
      funnelChartInstance = new Chart(canvasFunnel, {
        type: "bar",
        data: {
          labels: ["Created", "Sched", "Taken", "Reg", "Emails", "PW Set", "Logins"],
          datasets: [{
            label: "Volume",
            data: [
              Number(s.exams_created || 0),
              Number(s.exams_scheduled || 0),
              Number(s.exams_taken || 0),
              Number(s.students_registered || 0),
              Number(s.emails_sent || 0),
              Number(s.passwords_set || 0),
              Number(s.logins || 0)
            ],
            backgroundColor: [
              "#008037", "#059669", "#10b981",
              dark ? "#e2e8f0" : "#090d0b",
              "#047857", "#34d399", "#00a848"
            ],
            borderRadius: 6
          }]
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          plugins: { legend: { display: false } },
          scales: {
            x: { ticks: { color: tickColor, font: { size: 10, weight: "700" } }, grid: { display: false } },
            y: { beginAtZero: true, ticks: { color: tickColor, precision: 0, font: { size: 10 } }, grid: { color: gridColor } }
          }
        }
      });
    }
  }

  document.querySelectorAll(".chart-mode-pill").forEach(btn => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".chart-mode-pill").forEach(b => b.classList.remove("active"));
      btn.classList.add("active");
      chartMode = btn.dataset.mode || "all";
      if (trackerState) renderCharts(trackerState);
    });
  });

  // --------------------------------------------------------------------------
  // 7. KPI Rendering, Badges & Tracker Table
  // --------------------------------------------------------------------------
  function renderTrackerKpis(t) {
    if (!t || !t.summary) return;
    const s = t.summary;
    const setTxt = (id, val) => {
      const el = document.getElementById(id);
      if (el) el.textContent = val;
    };
    setTxt("heroSyncRate", `${s.verification_rate_pct ?? 0}% Verified`);
    setTxt("trackerRangeSubtitle", `Showing: ${t.period_label} (${t.start_date} to ${t.end_date}) — ${t.college_name}`);
    setTxt("trk-exams-created", Number(s.exams_created || 0).toLocaleString());
    setTxt("trk-exams-created-sub", `Exams: ${s.regular_exams_created || 0} | Practice: ${s.practice_tests_created || 0}`);
    setTxt("trk-exams-scheduled", Number(s.exams_scheduled || 0).toLocaleString());
    setTxt("trk-exams-scheduled-sub", `Exam: ${s.regular_scheduled || 0} | Practice: ${s.practice_scheduled || 0} | 1-Time: ${s.pre_assessments_scheduled || 0}`);
    setTxt("trk-exams-taken", Number(s.exams_taken || 0).toLocaleString());
    setTxt("trk-exam-submissions-sub", `Submissions: ${s.exam_submissions || 0}`);
    setTxt("trk-students-taken", Number(s.students_taken || 0).toLocaleString());
    setTxt("trk-avg-score-sub", `Avg Score: ${s.avg_score_pct ?? 0}%`);
    setTxt("trk-students-registered", Number(s.students_registered || 0).toLocaleString());
    setTxt("trk-all-students-sub", `All-time total: ${Number(s.total_students_all_time || 0).toLocaleString()}`);
    setTxt("trk-emails-sent", Number(s.emails_sent || 0).toLocaleString());
    setTxt("trk-emails-failed-sub", `Failed: ${s.emails_failed || 0}`);
    setTxt("trk-passwords-set", Number(s.passwords_set || 0).toLocaleString());
    setTxt("trk-ver-rate-sub", `Verification rate: ${s.verification_rate_pct ?? 0}%`);
    setTxt("trk-logins", Number(s.logins || 0).toLocaleString());
    setTxt("trk-unique-logins-sub", `Unique users: ${s.unique_logins || 0} (${s.login_rate_pct ?? 0}%)`);
    setTxt("trk-sessions-scheduled", Number(s.sessions_scheduled || 0).toLocaleString());
    setTxt("trk-sessions-sub", `Done: ${s.sessions_completed || 0} | Att: ${s.attendance_rate_pct ?? 0}% | FB: ${s.student_feedback_submitted || 0}`);

    const a = t.auth_summary || {};
    setTxt("trk-pending-followup", Number(a.total_followup || 0).toLocaleString());
    setTxt("trk-followup-sub", `Unverified: ${a.pending_verification || 0} | Never Logged In: ${a.never_logged_in || 0}`);

    setTxt("tab-count-daily", (t.daily_breakdown || []).length);
    setTxt("tab-count-comparison", (t.period_comparison || []).length);
    setTxt("tab-count-college", (t.college_breakdown || []).length);
    setTxt("tab-count-sessions", (t.sessions_list || []).length);
    setTxt("tab-count-exams", (t.exams_list || []).length);
    setTxt("tab-count-taken", (t.students_taken_list || []).length);
    setTxt("tab-count-registered", (t.registered_students_list || []).length);
    setTxt("tab-count-followup", (t.pending_auth_list || []).length);
    setTxt("tab-count-logs", (t.auth_logs_list || []).length);

    renderCharts(t);

    const dlBtn = document.getElementById("trackerDownloadBtn");
    if (dlBtn) {
      const q = new URLSearchParams({
        period: t.period || "month",
        start_date: t.start_date || "",
        end_date: t.end_date || "",
        college_id: t.college_id || "all"
      });
      dlBtn.href = `${trackerDownloadUrl}?${q.toString()}`;
    }
  }

  function formatBadgeCell(val) {
    const raw = String(val ?? "");
    const tok = raw.trim().toLowerCase();
    if (["yes", "sent", "verified", "submitted", "success", "completed", "active", "created", "scheduled", "started", "valid", "verified & logged in"].includes(tok)) {
      return `<span class="tracker-badge">${escapeHtml(raw)}</span>`;
    }
    if (["no", "failed", "accidental_submit", "inactive", "suspicious", "expired", "paused", "blocked", "email failed", "pending verification", "never logged in"].includes(tok)) {
      return `<span class="tracker-badge warn">${escapeHtml(raw)}</span>`;
    }
    if (["pending", "in_progress", "not logged"].includes(tok)) {
      return `<span class="tracker-badge muted">${escapeHtml(raw)}</span>`;
    }
    return escapeHtml(raw);
  }

  function formatActionHtml(actionMeta) {
    if (actionMeta && actionMeta.canResend && actionMeta.userId) {
      return `<button type="button" class="tracker-inline-action" data-resend-uid="${escapeHtml(actionMeta.userId)}">Resend Email</button>`;
    }
    return `<span style="color:var(--dash-text-muted);font-size:0.75rem;">—</span>`;
  }

  function renderTrackerTable() {
    const thead = document.getElementById("trackerTableHead");
    const tbody = document.getElementById("trackerTableBody");
    if (!thead || !tbody || !trackerState) return;

    const authFilterEl = document.getElementById("trackerAuthFilter");
    if (authFilterEl) {
      authFilterEl.style.display = (activeTab === "registered" || activeTab === "followup") ? "inline-block" : "none";
    }

    const authFilter = authFilterEl ? authFilterEl.value : "all";
    const query = (document.getElementById("trackerSearchInput")?.value || "").trim().toLowerCase();
    const matchesSearch = (vals) => !query || vals.some(v => String(v ?? "").toLowerCase().includes(query));

    let headers = [];
    let rows = [];
    let rawObjects = [];
    let badgeCols = new Set();
    let actionColIdx = -1;

    if (activeTab === "daily") {
      headers = [
        "Date", "Exams Created", "Exams Scheduled", "Exams Taken",
        "Submissions", "Students Taken", "Students Registered",
        "Emails Sent", "Passwords Set", "Logins",
        "Sessions", "Present", "Feedback"
      ];
      const filtered = [...(trackerState.daily_breakdown || [])].reverse().filter(d => matchesSearch([d.date_label, d.date]));
      rawObjects = filtered;
      rows = filtered.map(d => [
        d.date_label, d.exams_created, d.exams_scheduled, d.exams_taken,
        d.exam_submissions, d.students_taken, d.students_registered,
        d.emails_sent, d.passwords_set, d.logins,
        `${d.sessions_completed || 0}/${d.sessions_scheduled || 0}`,
        d.attendance_present || 0, d.feedback_submitted || 0
      ]);
    } else if (activeTab === "comparison") {
      headers = [
        "Time Window", "Range", "Exams Created", "Exams Scheduled", "Exams Taken",
        "Submissions", "Students Taken", "Registered", "Emails Sent", "Passwords Set",
        "Logins", "Sessions", "Attendance (%)"
      ];
      const filtered = (trackerState.period_comparison || []).filter(p => matchesSearch([p.label, p.start_date, p.end_date]));
      rawObjects = filtered;
      rows = filtered.map(p => [
        p.label, `${p.start_date} to ${p.end_date}`, p.exams_created, p.exams_scheduled,
        p.exams_taken, p.exam_submissions, p.students_taken, p.students_registered,
        p.emails_sent, p.passwords_set, p.logins,
        `${p.sessions_completed || 0}/${p.sessions_scheduled || 0}`,
        `${p.attendance_rate_pct ?? 0}%`
      ]);
    } else if (activeTab === "college") {
      headers = [
        "College Name", "Plan Status", "Valid Till", "Seat Usage", "Modules",
        "Registered", "Emails Sent", "Passwords Set", "Logins",
        "Exams Sched", "Students Taken", "Avg Score (%)", "Sessions"
      ];
      badgeCols = new Set([1]);
      const filtered = (trackerState.college_breakdown || []).filter(c => matchesSearch([c.college_name, c.subscription_status]));
      rawObjects = filtered;
      rows = filtered.map(c => [
        c.college_name, c.subscription_status || "Active", c.subscription_end || "Perpetual",
        c.seat_usage || c.total_students_all_time, c.enabled_modules || "10 / 10",
        c.students_registered, c.emails_sent, c.passwords_set, c.logins,
        c.exams_scheduled, c.students_taken, `${c.avg_score_pct}%`,
        `${c.sessions_completed || 0}/${c.sessions_scheduled || 0}`
      ]);
    } else if (activeTab === "sessions") {
      headers = [
        "Date", "Slot", "College", "Class", "Domain / Module", "Trainer",
        "Status", "Present", "Absent", "Attendance (%)", "Report", "Feedback"
      ];
      badgeCols = new Set([6, 10]);
      const filtered = (trackerState.sessions_list || []).filter(r => matchesSearch([r.date, r.college, r.class_label, r.domain_module, r.trainer, r.session_status]));
      rawObjects = filtered;
      rows = filtered.map(r => [
        r.date, r.slot, r.college, r.class_label, r.domain_module, r.trainer,
        r.session_status, r.present, r.absent, `${r.attendance_pct}%`,
        r.report_status, r.feedback_count
      ]);
    } else if (activeTab === "exams") {
      headers = [
        "Category", "Exam / Test Title", "Domain", "College",
        "Target / Specs", "Created / Scheduled At", "Window", "Status", "Students Taken", "Submissions"
      ];
      badgeCols = new Set([7]);
      const filtered = (trackerState.exams_list || []).filter(r => matchesSearch([r.category, r.title, r.domain, r.college, r.course_target, r.status]));
      rawObjects = filtered;
      rows = filtered.map(r => [
        r.category, r.title, r.domain, r.college, r.course_target,
        r.timestamp, r.schedule_window, r.status, r.students_taken, r.submissions
      ]);
    } else if (activeTab === "taken") {
      headers = [
        "Submitted At", "Exam Title", "Type", "Student Name", "USN",
        "Email", "College", "Course", "Year / Sem", "Score", "Percentage (%)", "Status"
      ];
      badgeCols = new Set([11]);
      const filtered = (trackerState.students_taken_list || []).filter(r => matchesSearch([r.exam_title, r.student_name, r.usn, r.email, r.college, r.status]));
      rawObjects = filtered;
      rows = filtered.map(r => [
        r.submitted_at, r.exam_title, r.assessment_type, r.student_name, r.usn,
        r.email, r.college, r.course, r.year_sem, r.score, `${r.percentage}%`, r.status
      ]);
    } else if (activeTab === "registered" || activeTab === "followup") {
      const srcList = activeTab === "followup"
        ? (trackerState.pending_auth_list || [])
        : (trackerState.registered_students_list || []);
      headers = [
        "Student Name", "USN", "Email", "Mobile", "College", "Class",
        "Registered At", "Email Status", "Password Set", "Logins",
        "Last Login", "Exams Taken", "Onboarding Status", "Follow-Up"
      ];
      badgeCols = new Set([7, 8, 12]);
      actionColIdx = 13;
      const filtered = srcList
        .filter(r => authFilter === "all" || r.auth_bucket === authFilter)
        .filter(r => matchesSearch([
          r.student_name, r.usn, r.email, r.college, r.course,
          r.year_sem_sec, r.email_status, r.onboarding_status
        ]));
      rawObjects = filtered;
      rows = filtered.map(r => [
        r.student_name, r.usn, r.email, r.mobile, r.college, r.year_sem_sec,
        r.registered_at, r.email_status, r.password_set, r.login_count,
        r.last_login, r.exams_taken, r.onboarding_status || "",
        { canResend: Boolean(r.can_resend_verification), userId: r.user_id }
      ]);
    } else if (activeTab === "logs") {
      headers = [
        "Timestamp", "Activity", "Email", "Name", "Role", "College", "Status", "Details", "IP"
      ];
      badgeCols = new Set([6]);
      const filtered = (trackerState.auth_logs_list || []).filter(r => matchesSearch([r.action_label, r.email, r.full_name, r.college, r.status, r.details]));
      rawObjects = filtered;
      rows = filtered.map(r => [
        r.timestamp, r.action_label, r.email, r.full_name, r.role,
        r.college, r.status, r.details, r.ip_address
      ]);
    }

    lastHeaders = headers;
    lastRenderedRows = rows.map((cells, idx) => ({ cells, raw: rawObjects[idx] || {} }));

    const rowCountLabel = document.getElementById("trackerVisibleRowsLabel");
    if (rowCountLabel) {
      rowCountLabel.textContent = `${rows.length} row${rows.length === 1 ? "" : "s"}`;
    }

    thead.innerHTML = `<tr>${headers.map(h => `<th>${escapeHtml(h)}</th>`).join("")}</tr>`;
    if (!rows.length) {
      tbody.innerHTML = `<tr><td colspan="${headers.length}" style="text-align:center; padding: 24px;">No records found for this date range / filter.</td></tr>`;
      return;
    }

    tbody.innerHTML = rows.map((r, rowIdx) =>
      `<tr class="clickable-row" data-row-idx="${rowIdx}">${r.map((c, idx) => {
        if (idx === actionColIdx) return `<td>${formatActionHtml(c)}</td>`;
        return `<td>${badgeCols.has(idx) ? formatBadgeCell(c) : escapeHtml(c)}</td>`;
      }).join("")}</tr>`
    ).join("");
  }

  // --------------------------------------------------------------------------
  // 8. Slide-Over Row Detail Inspector Drawer
  // --------------------------------------------------------------------------
  const drawerBackdrop = document.getElementById("dashDrawerBackdrop");
  const drawerEl = document.getElementById("dashDetailDrawer");
  const drawerKicker = document.getElementById("dashDrawerKicker");
  const drawerTitle = document.getElementById("dashDrawerTitle");
  const drawerBody = document.getElementById("dashDrawerBody");
  const drawerFoot = document.getElementById("dashDrawerFoot");

  function closeDrawer() {
    drawerBackdrop?.classList.remove("open");
    drawerEl?.classList.remove("open");
    drawerEl?.setAttribute("aria-hidden", "true");
  }

  function openDrawerForRow(idx) {
    const rec = lastRenderedRows[idx];
    if (!rec || !drawerEl) return;

    const tabLabel = document.querySelector(`.tracker-tab[data-tab="${activeTab}"]`)?.textContent?.trim() || "Record";
    if (drawerKicker) drawerKicker.textContent = tabLabel.replace(/\d+$/, "").trim();
    if (drawerTitle) {
      const titleCandidate = rec.cells[1] && typeof rec.cells[1] !== "object"
        ? `${rec.cells[0]} — ${rec.cells[1]}`
        : String(rec.cells[0] || "Telemetry Record");
      drawerTitle.textContent = titleCandidate.slice(0, 64);
    }

    if (drawerBody) {
      const items = lastHeaders.map((h, i) => {
        const val = rec.cells[i];
        if (val && typeof val === "object") return "";
        return `
          <div class="drawer-kv-item">
            <span class="drawer-kv-label">${escapeHtml(h)}</span>
            <span class="drawer-kv-val">${escapeHtml(val === "" || val === null || val === undefined ? "—" : val)}</span>
          </div>`;
      }).join("");
      drawerBody.innerHTML = `<div class="drawer-kv-grid">${items}</div>`;
    }

    if (drawerFoot) {
      drawerFoot.innerHTML = "";
      const collegeId = rec.raw?.college_id;
      if (collegeId && document.getElementById("trackerCollegeFilter")) {
        const filterBtn = document.createElement("button");
        filterBtn.type = "button";
        filterBtn.className = "dash-btn dash-btn-soft";
        filterBtn.textContent = "Filter Dashboard to College";
        filterBtn.addEventListener("click", () => {
          const sel = document.getElementById("trackerCollegeFilter");
          if (sel) {
            sel.value = String(collegeId);
            closeDrawer();
            applyTrackerFilters();
          }
        });
        drawerFoot.appendChild(filterBtn);
      }

      if (rec.raw?.can_resend_verification && rec.raw?.user_id) {
        const resendBtn = document.createElement("button");
        resendBtn.type = "button";
        resendBtn.className = "dash-btn dash-btn-primary";
        resendBtn.textContent = "Resend Verification Email";
        resendBtn.addEventListener("click", async () => {
          resendBtn.disabled = true;
          resendBtn.textContent = "Sending...";
          const ok = await sendResendEmail(rec.raw.user_id);
          resendBtn.textContent = ok ? "Sent!" : "Failed";
          if (ok) {
            closeDrawer();
            applyTrackerFilters();
          }
        });
        drawerFoot.appendChild(resendBtn);
      }

      const closeBtnFoot = document.createElement("button");
      closeBtnFoot.type = "button";
      closeBtnFoot.className = "dash-btn dash-btn-soft";
      closeBtnFoot.textContent = "Close";
      closeBtnFoot.addEventListener("click", closeDrawer);
      drawerFoot.appendChild(closeBtnFoot);
    }

    drawerBackdrop?.classList.add("open");
    drawerEl.classList.add("open");
    drawerEl.setAttribute("aria-hidden", "false");
  }

  document.getElementById("dashDrawerClose")?.addEventListener("click", closeDrawer);
  drawerBackdrop?.addEventListener("click", closeDrawer);

  // --------------------------------------------------------------------------
  // 9. Tracker API Fetching & Resend Verification Action
  // --------------------------------------------------------------------------
  async function sendResendEmail(uid) {
    try {
      const res = await fetch(trackerResendUrl, {
        method: "POST",
        credentials: "include",
        headers: {
          "Content-Type": "application/json",
          ...(getCSRFToken() ? { "X-CSRFToken": getCSRFToken() } : {})
        },
        body: JSON.stringify({ user_id: uid })
      });
      const data = await res.json().catch(() => ({}));
      if (res.ok && data.status === "success") return true;
      alert(data.message || "Could not resend verification email.");
      return false;
    } catch (_) {
      alert("Network error while sending verification email.");
      return false;
    }
  }

  async function loadTrackerData(period, startDate, endDate, collegeId) {
    const params = new URLSearchParams({
      period: period || "month",
      college_id: collegeId || "all"
    });
    if (period === "custom") {
      if (startDate) params.set("start_date", startDate);
      if (endDate) params.set("end_date", endDate);
    }
    try {
      const res = await fetch(`${trackerApiUrl}?${params.toString()}`, {
        headers: { "X-Requested-With": "XMLHttpRequest" }
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const payload = await res.json();
      if (payload.status === "success" && payload.tracker) {
        trackerState = payload.tracker;
        renderTrackerKpis(trackerState);
        renderTrackerTable();
      }
    } catch (err) {
      console.error("Failed to load tracker data:", err);
      const subEl = document.getElementById("trackerRangeSubtitle");
      if (subEl) subEl.textContent = "Unable to load tracker data for this filter. Please try again.";
    }
  }

  function getTrackerFilterValues() {
    const activePeriod = document.querySelector(".period-pill.active")?.dataset?.period || "month";
    const startDate = document.getElementById("trackerStartDate")?.value;
    const endDate = document.getElementById("trackerEndDate")?.value;
    const collegeId = document.getElementById("trackerCollegeFilter")?.value || "all";
    return { activePeriod, startDate, endDate, collegeId };
  }

  async function applyTrackerFilters() {
    const { activePeriod, startDate, endDate, collegeId } = getTrackerFilterValues();
    const showBtn = document.getElementById("trackerShowDataBtn");
    const refreshBtn = document.getElementById("trackerRefreshBtn");
    if (showBtn) {
      showBtn.disabled = true;
      showBtn.textContent = "Loading...";
    }
    if (refreshBtn) refreshBtn.disabled = true;
    await loadTrackerData(activePeriod, startDate, endDate, collegeId);
    if (showBtn) {
      showBtn.disabled = false;
      showBtn.textContent = "Show Data";
    }
    if (refreshBtn) refreshBtn.disabled = false;
  }

  const initialTrackerEl = document.getElementById("initial-tracker-data");
  if (initialTrackerEl) {
    try {
      trackerState = JSON.parse(initialTrackerEl.textContent || "null");
    } catch (_) {
      trackerState = null;
    }
  }
  if (trackerState) {
    renderTrackerKpis(trackerState);
    renderTrackerTable();
  }

  document.querySelectorAll(".period-pill").forEach(btn => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".period-pill").forEach(p => p.classList.remove("active"));
      btn.classList.add("active");
      const period = btn.dataset.period;
      const customBox = document.getElementById("trackerCustomRange");
      if (customBox) customBox.style.display = period === "custom" ? "flex" : "none";

      const collegeId = document.getElementById("trackerCollegeFilter")?.value || "all";
      if (period !== "custom") {
        loadTrackerData(period, null, null, collegeId);
      }
    });
  });

  document.getElementById("trackerApplyCustomBtn")?.addEventListener("click", () => {
    const { startDate, endDate, collegeId } = getTrackerFilterValues();
    loadTrackerData("custom", startDate, endDate, collegeId);
  });

  document.getElementById("trackerCollegeFilter")?.addEventListener("change", applyTrackerFilters);
  document.getElementById("trackerShowDataBtn")?.addEventListener("click", applyTrackerFilters);
  document.getElementById("trackerRefreshBtn")?.addEventListener("click", applyTrackerFilters);

  document.querySelectorAll(".tracker-tab").forEach(tabBtn => {
    tabBtn.addEventListener("click", () => {
      document.querySelectorAll(".tracker-tab").forEach(t => t.classList.remove("active"));
      tabBtn.classList.add("active");
      activeTab = tabBtn.dataset.tab || "daily";
      renderTrackerTable();
    });
  });

  document.getElementById("trackerSearchInput")?.addEventListener("input", renderTrackerTable);
  document.getElementById("trackerAuthFilter")?.addEventListener("change", renderTrackerTable);

  document.getElementById("trackerTableBody")?.addEventListener("click", async (e) => {
    const resendBtn = e.target.closest("button[data-resend-uid]");
    if (resendBtn) {
      e.stopPropagation();
      const uid = resendBtn.dataset.resendUid;
      if (!uid) return;
      resendBtn.disabled = true;
      resendBtn.textContent = "Sending...";
      const ok = await sendResendEmail(uid);
      if (ok) {
        resendBtn.textContent = "Sent";
        applyTrackerFilters();
      } else {
        resendBtn.disabled = false;
        resendBtn.textContent = "Resend Email";
      }
      return;
    }

    const row = e.target.closest("tr.clickable-row[data-row-idx]");
    if (row) {
      openDrawerForRow(Number(row.dataset.rowIdx));
    }
  });

  // --------------------------------------------------------------------------
  // 10. Quick Command Palette (Ctrl+K)
  // --------------------------------------------------------------------------
  const cmdBackdrop = document.getElementById("dashCommandBackdrop");
  const cmdInput = document.getElementById("cmdSearchInput");
  const cmdListEl = document.getElementById("cmdResultsList");
  const cmdTrigger = document.getElementById("dashCommandTrigger");
  const cmdCloseBtn = document.getElementById("cmdCloseBtn");
  let cmdSelectedIdx = 0;

  function buildCommandItems() {
    const items = [];
    const seen = new Set();

    document.querySelectorAll(".tracker-tab[data-tab]").forEach(tabBtn => {
      const label = tabBtn.textContent.replace(/\d+$/, "").trim();
      const tabKey = tabBtn.dataset.tab;
      items.push({
        label: `Inspect: ${label}`,
        kind: "Tracker Tab",
        run: () => activateTabAndScroll(tabKey)
      });
    });

    items.push(
      { label: "Toggle Cyber Dark / Clean Light Theme", kind: "Theme", run: () => themeToggleBtn?.click() },
      { label: "Refresh Telemetry Data", kind: "Action", run: () => applyTrackerFilters() },
      {
        label: "Download Excel Tracker (.xlsx)",
        kind: "Export",
        run: () => {
          const dl = document.getElementById("trackerDownloadBtn");
          if (dl && dl.href) window.location.href = dl.href;
        }
      }
    );

    document.querySelectorAll(".sidebar a, nav a, .dash-quick a").forEach(link => {
      const href = link.getAttribute("href");
      const text = (link.getAttribute("title") || link.dataset.tooltip || link.textContent || "").replace(/\s+/g, " ").trim();
      if (!href || href.startsWith("#") || !text || seen.has(href)) return;
      seen.add(href);
      items.push({
        label: text,
        kind: "Page",
        run: () => { window.location.href = href; }
      });
    });

    return items;
  }

  let currentCmdMatches = [];

  function renderCommandList() {
    if (!cmdListEl) return;
    const q = (cmdInput?.value || "").trim().toLowerCase();
    const allItems = buildCommandItems();
    currentCmdMatches = allItems.filter(it => !q || it.label.toLowerCase().includes(q) || it.kind.toLowerCase().includes(q)).slice(0, 12);
    if (cmdSelectedIdx >= currentCmdMatches.length) cmdSelectedIdx = 0;

    if (!currentCmdMatches.length) {
      cmdListEl.innerHTML = `<div style="padding:14px;text-align:center;opacity:0.7;font-size:0.84rem;">No matching commands or pages.</div>`;
      return;
    }

    cmdListEl.innerHTML = currentCmdMatches.map((it, idx) => `
      <button type="button" class="cmd-item ${idx === cmdSelectedIdx ? "selected" : ""}" data-cmd-idx="${idx}">
        <span>${escapeHtml(it.label)}</span>
        <span class="cmd-item-kind">${escapeHtml(it.kind)}</span>
      </button>
    `).join("");
  }

  function openCmdPalette() {
    if (!cmdBackdrop) return;
    cmdBackdrop.classList.add("open");
    cmdBackdrop.setAttribute("aria-hidden", "false");
    if (cmdInput) {
      cmdInput.value = "";
      cmdSelectedIdx = 0;
      renderCommandList();
      setTimeout(() => cmdInput.focus(), 20);
    }
  }

  function closeCmdPalette() {
    cmdBackdrop?.classList.remove("open");
    cmdBackdrop?.setAttribute("aria-hidden", "true");
  }

  cmdTrigger?.addEventListener("click", openCmdPalette);
  cmdCloseBtn?.addEventListener("click", closeCmdPalette);
  cmdBackdrop?.addEventListener("click", (e) => {
    if (e.target === cmdBackdrop) closeCmdPalette();
  });

  cmdInput?.addEventListener("input", () => {
    cmdSelectedIdx = 0;
    renderCommandList();
  });

  cmdListEl?.addEventListener("click", (e) => {
    const btn = e.target.closest("button[data-cmd-idx]");
    if (!btn) return;
    const item = currentCmdMatches[Number(btn.dataset.cmdIdx)];
    if (item) {
      closeCmdPalette();
      item.run();
    }
  });

  document.addEventListener("keydown", (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
      e.preventDefault();
      if (cmdBackdrop?.classList.contains("open")) closeCmdPalette();
      else openCmdPalette();
      return;
    }
    if (e.key === "Escape") {
      closeCmdPalette();
      closeDrawer();
      return;
    }
    if (!cmdBackdrop?.classList.contains("open")) return;
    if (e.key === "ArrowDown") {
      e.preventDefault();
      cmdSelectedIdx = (cmdSelectedIdx + 1) % Math.max(1, currentCmdMatches.length);
      renderCommandList();
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      cmdSelectedIdx = (cmdSelectedIdx - 1 + currentCmdMatches.length) % Math.max(1, currentCmdMatches.length);
      renderCommandList();
    } else if (e.key === "Enter" && currentCmdMatches[cmdSelectedIdx]) {
      e.preventDefault();
      const item = currentCmdMatches[cmdSelectedIdx];
      closeCmdPalette();
      item.run();
    }
  });
});
