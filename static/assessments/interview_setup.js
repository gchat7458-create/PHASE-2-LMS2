(() => {
  const form = document.querySelector("[data-exam-ai-interview-file-picker]");
  const resumeInput = form?.querySelector("#resume_file");
  if (!form || !resumeInput || window.parent === window) return;

  let pickerPending = false;
  let pickerBlurred = false;
  let releaseTimer = null;

  const sendPickerEvent = (type) => {
    window.parent.postMessage(
      {
        type,
        scheduledExamId: form.dataset.scheduledExamId,
        questionId: form.dataset.questionId,
      },
      window.location.origin,
    );
  };

  const releasePicker = () => {
    if (!pickerPending) return;
    pickerPending = false;
    pickerBlurred = false;
    window.clearTimeout(releaseTimer);
    releaseTimer = null;
    sendPickerEvent("exam-ai-interview-file-picker-closed");
  };

  resumeInput.addEventListener("click", () => {
    pickerPending = true;
    pickerBlurred = false;
    window.clearTimeout(releaseTimer);
    sendPickerEvent("exam-ai-interview-file-picker-open");
    releaseTimer = window.setTimeout(releasePicker, 120000);
  });

  resumeInput.addEventListener("change", releasePicker);
  resumeInput.addEventListener("cancel", releasePicker);
  window.addEventListener("blur", () => {
    if (pickerPending) pickerBlurred = true;
  });
  window.addEventListener("focus", () => {
    if (pickerPending && pickerBlurred) releasePicker();
  });
})();
