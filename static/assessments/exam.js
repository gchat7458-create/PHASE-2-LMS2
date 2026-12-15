(() => {
  const shell = document.querySelector("#exam-shell");
  const form = document.querySelector("#exam-form");
  if (!shell || !form) return;

  const questions = [...form.querySelectorAll("[data-exam-question]")];
  const navigationButtons = [...form.querySelectorAll("[data-question-index]")];
  const previousButton = document.querySelector("#previous-question");
  const nextButton = document.querySelector("#next-question");
  const currentQuestionNumber = document.querySelector("#current-question-number");
  const answeredCount = document.querySelector("#answered-count");
  const progress = document.querySelector("#exam-progress");
  const fullscreenButton = document.querySelector("#exam-fullscreen");
  const announcement = document.querySelector("#exam-announcement");
  const submitButton = document.querySelector("#submit-exam");
  const timer = document.querySelector("#exam-timer");
  let currentIndex = 0;
  const fullscreenSupported = Boolean(shell.requestFullscreen && document.exitFullscreen);
  if (!fullscreenSupported) {
    fullscreenButton.disabled = true;
    fullscreenButton.querySelector(".fullscreen-label").textContent = "Fullscreen unavailable";
  }
  if (!questions.length) return;

  const isAnswered = (question) =>
    Boolean(question.querySelector('input[type="radio"]:checked'));

  const updateProgress = () => {
    const answered = questions.filter(isAnswered).length;
    answeredCount.textContent = answered;
    progress.setAttribute("aria-valuenow", answered);
    progress.querySelector("span").style.width = `${questions.length ? (answered / questions.length) * 100 : 0}%`;

    navigationButtons.forEach((button, index) => {
      button.classList.toggle("is-answered", isAnswered(questions[index]));
    });
  };

  const showQuestion = (index, shouldFocus = false) => {
    currentIndex = Math.max(0, Math.min(index, questions.length - 1));
    questions.forEach((question, questionIndex) => {
      const active = questionIndex === currentIndex;
      question.hidden = !active;
      question.classList.toggle("is-current", active);
    });
    navigationButtons.forEach((button, buttonIndex) => {
      const active = buttonIndex === currentIndex;
      button.classList.toggle("is-current", active);
      if (active) button.setAttribute("aria-current", "step");
      else button.removeAttribute("aria-current");
    });
    currentQuestionNumber.textContent = currentIndex + 1;
    previousButton.disabled = currentIndex === 0;
    nextButton.disabled = currentIndex === questions.length - 1;
    nextButton.innerHTML = currentIndex === questions.length - 1
      ? 'Last question <span aria-hidden="true">✓</span>'
      : 'Next question <span aria-hidden="true">→</span>';
    if (shouldFocus) {
      questions[currentIndex].querySelector("h1").focus({ preventScroll: true });
    }
  };

  navigationButtons.forEach((button) => {
    button.addEventListener("click", () => {
      showQuestion(Number(button.dataset.questionIndex), true);
    });
  });

  previousButton.addEventListener("click", () => showQuestion(currentIndex - 1, true));
  nextButton.addEventListener("click", () => showQuestion(currentIndex + 1, true));
  form.addEventListener("change", (event) => {
    if (event.target.matches('input[type="radio"]')) updateProgress();
  });

  const updateTimer = () => {
    const startedAt = Date.parse(timer.dataset.startedAt);
    if (Number.isNaN(startedAt)) return;
    const seconds = Math.max(0, Math.floor((Date.now() - startedAt) / 1000));
    const hours = Math.floor(seconds / 3600);
    const minutes = Math.floor((seconds % 3600) / 60);
    const remainingSeconds = seconds % 60;
    timer.textContent = hours
      ? `${String(hours).padStart(2, "0")}:${String(minutes).padStart(2, "0")}:${String(remainingSeconds).padStart(2, "0")}`
      : `${String(minutes).padStart(2, "0")}:${String(remainingSeconds).padStart(2, "0")}`;
  };

  updateTimer();
  window.setInterval(updateTimer, 1000);
  updateProgress();
  showQuestion(0);

  fullscreenButton.addEventListener("click", async () => {
    if (!fullscreenSupported) return;
    try {
      if (document.fullscreenElement) {
        await document.exitFullscreen();
      } else {
        await shell.requestFullscreen();
      }
    } catch {
      announcement.textContent = "Fullscreen could not be opened. You can continue in the full-page exam view.";
    }
  });

  document.addEventListener("fullscreenchange", () => {
    if (!fullscreenSupported) return;
    const active = document.fullscreenElement === shell;
    fullscreenButton.setAttribute("aria-pressed", String(active));
    fullscreenButton.querySelector(".fullscreen-label").textContent =
      active ? "Exit fullscreen" : "Enter fullscreen";
  });

  form.addEventListener("submit", (event) => {
    const unanswered = questions.filter((question) => !isAnswered(question)).length;
    const confirmation = unanswered
      ? `${unanswered} ${unanswered === 1 ? "question is" : "questions are"} unanswered. Submit the exam anyway?`
      : "Submit your exam now? You cannot change your answers afterward.";

    if (!window.confirm(confirmation)) {
      event.preventDefault();
      return;
    }

    submitButton.disabled = true;
    submitButton.textContent = "Submitting exam…";
  });

  shell.addEventListener("keydown", (event) => {
    if (event.altKey || event.ctrlKey || event.metaKey) return;
    if (event.target.matches("input, textarea, select, button")) return;
    if (event.key === "ArrowRight" && currentIndex < questions.length - 1) {
      showQuestion(currentIndex + 1, true);
    } else if (event.key === "ArrowLeft" && currentIndex > 0) {
      showQuestion(currentIndex - 1, true);
    }
  });
})();
