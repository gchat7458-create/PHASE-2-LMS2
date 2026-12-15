(() => {
  const panel = document.querySelector(".virtual-interview");
  if (!panel) return;

  const modeButton = document.querySelector("#voice-mode");
  const speakButton = document.querySelector("#speak-question");
  const recordButton = document.querySelector("#record-answer");
  const languageField = document.querySelector("#recognition-language");
  const cameraButton = document.querySelector("#camera-toggle");
  const video = document.querySelector("#candidate-video");
  const cameraPlaceholder = document.querySelector("#camera-placeholder");
  const cameraStatus = document.querySelector("#camera-status");
  const status = document.querySelector("#voice-status");
  const answerField = document.querySelector("#answer");
  const pauseButton = document.querySelector("#interview-pause");
  const micSignal = document.querySelector("#interview-mic-signal");
  const wordCount = document.querySelector("#interview-word-count");
  const paceSignal = document.querySelector("#interview-pace-signal");
  const fillerSignal = document.querySelector("#interview-filler-signal");
  const cameraSignal = document.querySelector("#interview-camera-signal");
  const responseSignal = document.querySelector("#interview-response-signal");
  const transcriptState = document.querySelector("#interview-transcript-state");
  const question = document.querySelector("#current-question");
  const timer = document.querySelector("#interview-timer");
  const cameraConsent = document.querySelector("#camera-consent");
  const cameraBadge = document.querySelector("#camera-sharing-badge");
  const cameraMode = panel.dataset.cameraMode || "local";
  const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  const storageKey = `prepwise-voice-interview-${panel.dataset.interviewId}`;

  let recognition = null;
  let cameraStream = null;
  let liveRoom = null;
  let liveCameraTrack = null;
  let listening = false;
  let recognitionStartedAt = 0;
  let lastRecordingDurationMs = 0;
  let paceUpdateTimer = null;
  let initialAnswer = "";
  let recognitionSegments = [];
  let recognitionError = "";
  let faceModel = null;
  let faceDetectionTimer = null;
  let faceViolationWindow = null;
  let lastViolationAt = 0;
  let controlsPaused = false;

  const countWords = (text) => text.trim() ? text.trim().split(/\s+/).length : 0;
  const getDictatedText = () => recognitionSegments
    .map((segment) => segment?.transcript || "")
    .filter(Boolean)
    .join(" ")
    .trim();

  if (cameraSignal) {
    cameraSignal.textContent = cameraMode === "shared" ? "Not shared" : "Off · local";
  }

  if (timer) {
    const startedAt = Date.parse(timer.dataset.startedAt);
    if (!Number.isNaN(startedAt)) {
      const updateTimer = () => {
        const elapsed = Math.max(0, Math.floor((Date.now() - startedAt) / 1000));
        timer.textContent = `${String(Math.floor(elapsed / 60)).padStart(2, "0")}:${String(elapsed % 60).padStart(2, "0")}`;
      };
      updateTimer();
      window.setInterval(updateTimer, 1000);
    }
  }

  const setStatus = (message, state = "ready") => {
    if (status) status.textContent = message;
    panel.dataset.voiceState = state;
    if (micSignal) {
      micSignal.textContent = state === "listening"
        ? "Listening"
        : state === "speaking"
          ? "Question audio"
          : SpeechRecognition
            ? "Available"
            : "Type only";
    }
    if (transcriptState) {
      transcriptState.textContent = state === "listening"
        ? "LISTENING"
        : answerField?.value.trim()
          ? "DRAFT"
          : "READY";
    }
  };

  const updateAnswerSignals = () => {
    if (!answerField) return;
    const text = answerField.value.trim();
    const words = countWords(text);
    const dictatedWords = countWords(getDictatedText());
    const elapsedMs = listening
      ? performance.now() - recognitionStartedAt
      : lastRecordingDurationMs;
    const fillers = text.match(/\b(?:um+|uh+|erm+|er+|hmm+)\b/gi) || [];

    if (wordCount) wordCount.textContent = `${words} ${words === 1 ? "word" : "words"}`;
    if (paceSignal) {
      paceSignal.textContent = elapsedMs > 0
        ? `${Math.round(dictatedWords * 60000 / elapsedMs)} WPM`
        : "—";
    }
    if (fillerSignal) fillerSignal.textContent = String(fillers.length);
    if (responseSignal) {
      responseSignal.textContent = listening ? "Listening" : text ? "Draft ready" : "Waiting";
    }
    if (transcriptState && !listening) transcriptState.textContent = text ? "DRAFT" : "READY";
  };

  answerField?.addEventListener("input", updateAnswerSignals);
  updateAnswerSignals();

  const speakQuestion = () => {
    if (!("speechSynthesis" in window) || !question) {
      setStatus("Spoken questions are not supported in this browser. You can still answer by text or microphone.");
      return;
    }
    const started = window.prepwiseSpeechVoice?.speak(
      question.innerText || question.textContent,
      "en-IN",
      {
        onstart: ({ voice, isIndianEnglishFemaleVoice }) => {
          const voiceStatus = isIndianEnglishFemaleVoice
            ? "Your interviewer is speaking in an Indian English female voice…"
            : voice
              ? `Using your browser's closest available English voice: ${voice.name}.`
              : "Using your browser's default speech voice.";
          setStatus(voiceStatus, "speaking");
        },
        onend: () => setStatus("Your turn. Select Record answer and speak, or type your answer."),
        onerror: () => setStatus("Could not play the question. Select Hear question or continue by text."),
      },
    );
    if (!started) {
      setStatus("Spoken questions are not supported in this browser. You can still answer by text or microphone.");
    }
  };

  const resetCameraUI = () => {
    if (!cameraButton || !video || !cameraPlaceholder) return;
    video.srcObject = null;
    video.hidden = true;
    cameraPlaceholder.hidden = false;
    cameraButton.setAttribute("aria-pressed", "false");
    cameraButton.innerHTML = cameraMode === "shared"
      ? '<span aria-hidden="true">▣</span> Share camera with admin'
      : '<span aria-hidden="true">▣</span> Turn on camera';
    if (cameraBadge) {
      cameraBadge.textContent = cameraMode === "shared" ? "Not shared" : "Only visible to you";
    }
    if (cameraSignal) {
      cameraSignal.textContent = cameraMode === "shared" ? "Not shared" : "Off · local";
    }
    panel.classList.remove("camera-active");
  };

  const postActivity = (event, extra = {}) => {
    const activityUrl = panel.dataset.activityUrl;
    if (!activityUrl) return;
    const csrfToken = document.querySelector('input[name="csrfmiddlewaretoken"]')?.value;
    const body = new URLSearchParams({ event, ...extra });
    fetch(activityUrl, {
      method: "POST",
      credentials: "same-origin",
      headers: {
        "Content-Type": "application/x-www-form-urlencoded",
        "X-CSRFToken": csrfToken || "",
        Accept: "application/json",
      },
      body,
    }).catch((error) => console.error("Could not record interview activity.", error));
  };

  const stopFaceDetection = () => {
    if (faceDetectionTimer) window.clearInterval(faceDetectionTimer);
    faceDetectionTimer = null;
    faceViolationWindow = null;
  };

  const startFaceDetection = async () => {
    if (!window.PrepwiseFaceDetector || cameraMode !== "shared") return;
    try {
      faceModel = await window.PrepwiseFaceDetector.initialize();
      if (cameraStatus) cameraStatus.textContent = "Camera is live. Multiple-face monitoring is active.";
      stopFaceDetection();
      faceDetectionTimer = window.setInterval(async () => {
        if (!video || video.readyState < 2 || !faceModel) return;
        try {
          const faces = await window.PrepwiseFaceDetector.estimateFaces(faceModel, video);
          const now = Date.now();
          if (faces.length > 1) {
            if (!faceViolationWindow) faceViolationWindow = now;
            postActivity("face_status", { status: "multiple_faces" });
            if (now - faceViolationWindow >= 5000 && now - lastViolationAt >= 15000) {
              lastViolationAt = now;
              postActivity("multi_face");
              if (cameraBadge) cameraBadge.textContent = "Multiple people detected";
              cameraStatus.textContent = "Multiple faces detected. 5 points will be deducted for this violation.";
            }
          } else if (faces.length === 1) {
            faceViolationWindow = null;
            postActivity("face_status", { status: "single_face" });
            if (cameraBadge) cameraBadge.textContent = "Sharing live";
          } else {
            faceViolationWindow = null;
            postActivity("face_status", { status: "no_face" });
            if (cameraBadge) cameraBadge.textContent = "Face not detected";
          }
        } catch (error) {
          console.error("Face monitoring frame failed.", error);
        }
      }, 1000);
    } catch (error) {
      console.error("Face detector could not initialize.", error);
      if (cameraStatus) cameraStatus.textContent = "Camera is live, but automatic face monitoring is unavailable.";
    }
  };

  const stopCamera = () => {
    stopFaceDetection();
    cameraStream?.getTracks().forEach((track) => track.stop());
    cameraStream = null;
    if (liveCameraTrack) {
      liveCameraTrack.detach(video);
      liveCameraTrack.stop();
      liveCameraTrack = null;
    }
    const room = liveRoom;
    liveRoom = null;
    if (room) room.disconnect().catch((error) => console.error("Could not disconnect the live camera.", error));
    resetCameraUI();
  };

  cameraButton?.addEventListener("click", async () => {
    if (cameraStream || liveRoom) {
      if (cameraMode !== "shared") {
        stopCamera();
        cameraStatus.textContent = "Camera is off.";
      } else {
        cameraStatus.textContent = "Camera sharing is required for this assigned interview.";
      }
      return;
    }

    if (!navigator.mediaDevices?.getUserMedia) {
      cameraStatus.textContent = "Camera preview is unavailable in this browser or connection.";
      cameraStatus.classList.remove("visually-hidden");
      if (cameraSignal) cameraSignal.textContent = "Unavailable";
      return;
    }

    cameraButton.disabled = true;
    cameraStatus.textContent = "Requesting camera permission…";
    cameraStatus.classList.remove("visually-hidden");
    try {
      if (cameraMode === "shared") {
        if (!cameraConsent?.checked) {
          cameraStatus.textContent = "Check the consent box before sharing your camera.";
          return;
        }
        if (panel.dataset.livekitAvailable !== "true" || !window.PrepwiseLiveKit) {
          cameraStatus.textContent = "Live camera monitoring is not configured. You can continue without sharing video.";
          return;
        }
        const csrfToken = document.querySelector('input[name="csrfmiddlewaretoken"]')?.value;
        const response = await fetch(panel.dataset.livekitTokenUrl, {
          method: "POST",
          credentials: "same-origin",
          cache: "no-store",
          headers: {
            "Content-Type": "application/x-www-form-urlencoded",
            "X-CSRFToken": csrfToken || "",
            Accept: "application/json",
          },
          body: new URLSearchParams({
            csrfmiddlewaretoken: csrfToken || "",
            consent: "share_camera",
          }),
        });
        const tokenData = await response.json();
        if (!response.ok) throw new Error(tokenData.error || "Could not authorize camera sharing.");
        if (!cameraConsent.checked) throw new Error("Camera sharing consent was withdrawn.");
        const { Room, RoomEvent, Track, VideoPresets } = window.PrepwiseLiveKit;
        const room = new Room({ adaptiveStream: true, dynacast: true });
        liveRoom = room;
        await room.connect(tokenData.url, tokenData.token);
        if (liveRoom !== room || !cameraConsent.checked) {
          throw new Error("Camera sharing consent was withdrawn.");
        }
        await room.localParticipant.setCameraEnabled(true, {
          resolution: VideoPresets.h360.resolution,
          frameRate: 15,
          facingMode: "user",
        });
        liveCameraTrack = room.localParticipant.getTrackPublication(Track.Source.Camera)?.track;
        if (!liveCameraTrack) throw new Error("The camera track could not be published.");
        room.on(RoomEvent.Disconnected, () => {
          if (liveRoom === room) stopCamera();
        });
        liveCameraTrack.attach(video);
      } else {
        cameraStream = await navigator.mediaDevices.getUserMedia({ video: true, audio: false });
        video.srcObject = cameraStream;
      }
      video.hidden = false;
      cameraPlaceholder.hidden = true;
      cameraButton.setAttribute("aria-pressed", "true");
      cameraButton.innerHTML = cameraMode === "shared"
        ? '<span aria-hidden="true">●</span> Camera required · Sharing live'
        : '<span aria-hidden="true">■</span> Turn off camera';
      cameraStatus.textContent = cameraMode === "shared"
        ? "Your live camera is being shared with the assigned administrator. Camera audio is off."
        : "Camera preview is on. Video stays on this device.";
      if (cameraBadge) cameraBadge.textContent = cameraMode === "shared" ? "Sharing live" : "Only visible to you";
      if (cameraSignal) {
        cameraSignal.textContent = cameraMode === "shared" ? "On · shared" : "On · local";
      }
      panel.classList.add("camera-active");
      if (cameraMode === "shared") startFaceDetection();
    } catch (error) {
      stopCamera();
      const cameraErrors = {
        NotAllowedError: "Camera permission was denied. Allow camera access in your browser settings.",
        NotFoundError: "No camera was found. Connect a camera or continue without video.",
        NotReadableError: "The camera is already in use by another application.",
      };
      cameraStatus.textContent = cameraErrors[error.name] || error.message || "Could not start the camera. You can continue without video.";
      if (cameraSignal) cameraSignal.textContent = "Unavailable";
    } finally {
      cameraButton.disabled = false;
    }
  });
  cameraConsent?.addEventListener("change", () => {
    if (cameraConsent.checked) {
      if (!liveRoom && cameraMode === "shared") cameraButton?.click();
    } else if (liveRoom) {
      stopCamera();
    }
  });

  if (cameraMode === "shared") {
    window.addEventListener("DOMContentLoaded", () => {
      window.setTimeout(() => {
        if (
          panel.dataset.livekitAvailable === "true" &&
          window.PrepwiseLiveKit &&
          cameraConsent?.checked &&
          !liveRoom &&
          !cameraStream
        ) {
          cameraButton?.click();
        }
      }, 250);
    });
  }

  if (cameraMode === "shared") {
    const interviewForms = document.querySelectorAll(
      ".studio-answer-form, .end-interview-form, .interview-console-skip-form",
    );
    interviewForms.forEach((form) => {
      form.addEventListener("submit", (event) => {
        if (!liveRoom && !cameraStream) {
          event.preventDefault();
          cameraStatus.textContent = "Keep your camera on and share it before continuing this assigned interview.";
          cameraStatus.classList.remove("visually-hidden");
          cameraButton?.scrollIntoView({ behavior: "smooth", block: "center" });
        }
      });
    });
  }

  const updateTranscript = () => {
    const dictatedText = getDictatedText();
    answerField.value = [initialAnswer, dictatedText].filter(Boolean).join(" ");
  };

  if (!SpeechRecognition && recordButton) {
    recordButton.hidden = true;
    languageField?.closest(".transcription-language")?.setAttribute("hidden", "");
    setStatus("Voice answers are not supported in this browser. Try a supported browser or type your answer.");
  }
  if (!("speechSynthesis" in window)) {
    if (speakButton) speakButton.hidden = true;
    if (modeButton) modeButton.hidden = true;
    setStatus("Spoken questions are not supported in this browser. You can still answer by text or microphone.");
  }

  modeButton?.addEventListener("click", () => {
    if (controlsPaused) return;
    if (sessionStorage.getItem(storageKey) === "enabled") {
      sessionStorage.removeItem(storageKey);
      modeButton.setAttribute("aria-pressed", "false");
      modeButton.querySelector("strong").textContent = "Voice mode";
      if (listening) recognition.stop();
      window.speechSynthesis.cancel();
      setStatus("Voice mode paused. You can still use the text interview.");
      return;
    }

    sessionStorage.setItem(storageKey, "enabled");
    modeButton.setAttribute("aria-pressed", "true");
    modeButton.querySelector("strong").textContent = "Voice mode on";
    speakQuestion();
  });

  speakButton?.addEventListener("click", speakQuestion);

  recordButton?.addEventListener("click", () => {
    if (!SpeechRecognition || controlsPaused) return;

    if (listening) {
      recognition.stop();
      setStatus("Finishing your recording…");
      return;
    }

    recognition = new SpeechRecognition();
    recognition.lang = languageField?.value || "en-IN";
    recognition.continuous = true;
    recognition.interimResults = true;
    initialAnswer = answerField.value.trim();
    recognitionSegments = [];
    recognitionError = "";

    recognition.onstart = () => {
      listening = true;
      recognitionStartedAt = performance.now();
      lastRecordingDurationMs = 0;
      paceUpdateTimer = window.setInterval(updateAnswerSignals, 500);
      if (micSignal) micSignal.textContent = "Listening";
      if (transcriptState) transcriptState.textContent = "LISTENING";
      recordButton.querySelector(".mic-label").textContent = "Stop listening";
      recordButton.setAttribute("aria-pressed", "true");
      setStatus("Listening… Speak your answer, then select Stop recording.", "listening");
    };

    recognition.onresult = (event) => {
      for (let index = event.resultIndex; index < event.results.length; index += 1) {
        const transcript = event.results[index][0].transcript.trim();
        recognitionSegments[index] = { transcript, isFinal: event.results[index].isFinal };
      }
      updateTranscript();
      updateAnswerSignals();
    };

    recognition.onerror = (event) => {
      const errorMessages = {
        "not-allowed": "Microphone permission was denied. Allow microphone access in your browser or type your answer.",
        "no-speech": "No speech was detected. Try again or type your answer.",
        "audio-capture": "No microphone was found. Connect a microphone or type your answer.",
        network: "Browser speech recognition is unavailable right now. Try again or type your answer.",
      };
      recognitionError = errorMessages[event.error] || "Speech recognition stopped unexpectedly. You can try again or type your answer.";
      setStatus(recognitionError);
    };

    recognition.onend = () => {
      listening = false;
      if (paceUpdateTimer) window.clearInterval(paceUpdateTimer);
      paceUpdateTimer = null;
      lastRecordingDurationMs = recognitionStartedAt
        ? performance.now() - recognitionStartedAt
        : 0;
      recognitionStartedAt = 0;
      recordButton.querySelector(".mic-label").textContent = "Answer by voice";
      recordButton.setAttribute("aria-pressed", "false");
      updateTranscript();
      updateAnswerSignals();
      if (controlsPaused) {
        setStatus("Controls paused. Your draft is saved on this page.", "paused");
        return;
      }
      const dictatedText = getDictatedText();
      if (recognitionError) {
        if (dictatedText) {
          setStatus(`${recognitionError} A draft was kept; review it carefully before sending.`);
        }
      } else if (dictatedText) {
        setStatus("Draft transcript ready. Check names, numbers, and technical terms; edit it before sending.");
      } else if (initialAnswer) {
        setStatus("No speech was transcribed. Your typed answer is still here; try again or send it.");
      } else {
        setStatus("No speech was transcribed. Try again or type your answer.");
      }
    };

    try {
      recognition.start();
    } catch {
      setStatus("Could not start speech recognition. Check microphone permissions or type your answer.");
    }
  });

  if (modeButton && sessionStorage.getItem(storageKey) === "enabled" && !modeButton.hidden) {
    modeButton.setAttribute("aria-pressed", "true");
    modeButton.querySelector("strong").textContent = "Voice mode on";
    window.setTimeout(speakQuestion, 300);
  }

  pauseButton?.addEventListener("click", () => {
    controlsPaused = !controlsPaused;
    pauseButton.setAttribute("aria-pressed", String(controlsPaused));
    pauseButton.querySelector("span").textContent = controlsPaused ? "Resume controls" : "Pause controls";
    panel.classList.toggle("interview-controls-paused", controlsPaused);
    [
      answerField,
      recordButton,
      languageField,
      speakButton,
      modeButton,
      document.querySelector(".interview-console-skip"),
      document.querySelector(".interview-console-answer-form .studio-submit"),
    ].forEach((control) => {
      if (control) control.disabled = controlsPaused;
    });
    if (controlsPaused && listening) {
      recognition.stop();
      setStatus("Controls paused. Your draft is saved on this page.", "paused");
    } else {
      setStatus("Controls resumed. Review your answer before submitting.");
    }
  });

  document.querySelectorAll(".studio-answer-form, .end-interview-form, .interview-console-skip-form").forEach((form) => {
    form.addEventListener("submit", (event) => {
      if (listening) {
        event.preventDefault();
        recognition.stop();
        setStatus("Recording stopped. Review the transcript before sending your answer.");
        return;
      }
      window.speechSynthesis?.cancel();
      stopCamera();
    });
  });

  window.addEventListener("pagehide", () => {
    if (listening) recognition.stop();
    window.speechSynthesis?.cancel();
    stopCamera();
  });
})();
