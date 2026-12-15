(() => {
  const submissionForms = document.querySelectorAll(
    ".studio-answer-form, .studio-retry-form, .end-interview-form, .interview-console-skip-form",
  );
  submissionForms.forEach((form) => {
    form.addEventListener("submit", (event) => {
      if (event.defaultPrevented) return;
      if (form.dataset.submitting === "true") {
        event.preventDefault();
        return;
      }
      form.dataset.submitting = "true";
      const buttons = [
        ...form.querySelectorAll("button[type='submit']"),
        ...(form.id
          ? document.querySelectorAll(`button[form="${form.id}"]`)
          : []),
      ];
      const label = form.classList.contains("studio-answer-form")
        ? "Sending answer…"
        : form.classList.contains("interview-console-skip-form")
          ? "Skipping…"
          : form.classList.contains("studio-retry-form")
            ? "Retrying…"
            : form.classList.contains("end-interview-form")
              ? "Finishing interview…"
              : "Building interview…";
      buttons.forEach((button) => {
        button.disabled = true;
        button.textContent = label;
      });
    });
  });

  const retryButton = document.querySelector("[data-retry-after]");
  const retrySeconds = Number(retryButton?.dataset.retryAfter || 0);
  if (retryButton && Number.isFinite(retrySeconds) && retrySeconds > 0) {
    const retryLabel = retryButton.textContent.trim();
    const retryDeadline = Date.now() + retrySeconds * 1000;
    const updateRetryButton = () => {
      const secondsLeft = Math.ceil((retryDeadline - Date.now()) / 1000);
      if (secondsLeft <= 0) {
        retryButton.disabled = false;
        retryButton.textContent = retryLabel;
        window.clearInterval(retryTimer);
        return;
      }
      retryButton.disabled = true;
      retryButton.textContent = `Retry in ${secondsLeft}s`;
    };
    const retryTimer = window.setInterval(updateRetryButton, 250);
    updateRetryButton();
  }

  const panel = document.querySelector(".virtual-interview");
  const embeddedExamInterview = panel?.dataset.embeddedExam === "true";
  if (embeddedExamInterview && window.parent !== window) {
    const postExamMessage = (type, extra = {}) => {
      window.parent.postMessage(
        {
          type,
          scheduledExamId: panel.dataset.scheduledExamId,
          questionId: panel.dataset.examQuestionId,
          ...extra,
        },
        window.location.origin,
      );
    };

    postExamMessage("exam-ai-interview-ready");

    if (panel.dataset.completed === "true") {
      postExamMessage("exam-ai-interview-completed", {
        score: panel.dataset.evaluationScore,
      });
    }

    document.querySelectorAll("[data-return-to-exam]").forEach((link) => {
      link.addEventListener("click", (event) => {
        event.preventDefault();
        postExamMessage("exam-ai-interview-close");
      });
    });

    if (panel.dataset.completed !== "true") {
      ["copy", "cut", "paste"].forEach((eventName) => {
        document.addEventListener(
          eventName,
          (event) => {
            event.preventDefault();
            postExamMessage("exam-ai-interview-security-violation", {
              reason: `interview ${eventName}`,
            });
          },
          true,
        );
      });
    }
  }
  if (!panel || panel.dataset.completed === "true") return;

  const fullscreenButton = document.querySelector("#interview-fullscreen");
  const status = document.querySelector("#interview-focus-status");
  const warning = document.querySelector("#interview-focus-warning");
  const activityUrl = panel.dataset.activityUrl;
  const csrfToken = document.querySelector(
    'input[name="csrfmiddlewaretoken"]',
  )?.value;
  const monitorFocus = panel.dataset.monitorFocus === "true";
  const staffVisibilityNote = monitorFocus
    ? " Staff can see focus changes for this assigned interview."
    : "";
  let wasFullscreen = false;
  let wasHidden = false;

  const showTrackingError = (error) => {
    status.textContent =
      "Interview activity could not be updated; staff monitoring may be delayed.";
    console.error("Could not update interview activity.", error);
  };

  const reportActivity = async (event) => {
    if (!activityUrl || !csrfToken) {
      showTrackingError(new Error("Missing interview activity URL or CSRF token."));
      return;
    }

    try {
      const response = await fetch(activityUrl, {
        method: "POST",
        credentials: "same-origin",
        keepalive: event !== "heartbeat",
        headers: {
          "Content-Type": "application/x-www-form-urlencoded;charset=UTF-8",
          "X-CSRFToken": csrfToken,
        },
        body: new URLSearchParams({ event }),
      });
      if (!response.ok) {
        throw new Error(`Activity endpoint returned HTTP ${response.status}.`);
      }
    } catch (error) {
      showTrackingError(error);
    }
  };

  const updateFullscreen = () => {
    const isFullscreen = document.fullscreenElement === panel;
    if (fullscreenButton) {
      fullscreenButton.textContent = isFullscreen
        ? "Exit fullscreen"
        : "Enter fullscreen";
      fullscreenButton.setAttribute("aria-pressed", String(isFullscreen));
    }
    status.textContent = isFullscreen
      ? "Fullscreen is on."
      : "Fullscreen is off.";

    if (isFullscreen && !wasFullscreen) {
      wasFullscreen = true;
      if (monitorFocus) reportActivity("fullscreen_enter");
    } else if (!isFullscreen && wasFullscreen) {
      wasFullscreen = false;
      if (monitorFocus) reportActivity("fullscreen_exit");
      warning.textContent = `Fullscreen ended. You can re-enter it.${staffVisibilityNote}`;
      warning.hidden = false;
    }
  };

  fullscreenButton?.addEventListener("click", async () => {
    if (document.fullscreenElement === panel) {
      await document.exitFullscreen();
      return;
    }
    if (!panel.requestFullscreen) {
      status.textContent =
        "Fullscreen is not supported by this browser. You can continue in the interview page.";
      return;
    }
    try {
      await panel.requestFullscreen();
    } catch (error) {
      status.textContent =
        "Fullscreen could not start. Check browser permissions or continue in the interview page.";
      console.error("Could not enter interview fullscreen.", error);
    }
  });

  document.addEventListener("fullscreenchange", updateFullscreen);
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) {
      wasHidden = true;
      if (monitorFocus) reportActivity("tab_hidden");
      return;
    }

    if (monitorFocus && wasHidden) reportActivity("tab_visible");
    if (wasHidden) {
      warning.textContent =
        `You left the interview tab. Please return when ready.${staffVisibilityNote}`;
      warning.hidden = false;
      wasHidden = false;
    }
    if (monitorFocus) reportActivity("heartbeat");
  });

  if (monitorFocus) {
    reportActivity("heartbeat");
    window.setInterval(() => {
      if (!document.hidden) reportActivity("heartbeat");
    }, 20000);
  }
})();
