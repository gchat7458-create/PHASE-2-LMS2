(() => {
  const monitor = document.querySelector(".live-monitor");
  if (!monitor) return;

  const grid = document.querySelector("#student-feed-grid");
  const updated = document.querySelector("#monitor-updated");
  const participantCount = document.querySelector("#monitor-participant-count");
  const connectButton = document.querySelector("#monitor-connect");
  const selectedName = document.querySelector("#selected-student-name");
  const selectedEmail = document.querySelector("#selected-student-email");
  const selectedStatus = document.querySelector("#selected-student-status");
  const selectedProgress = document.querySelector("#selected-student-progress");
  const selectedReview = document.querySelector("#selected-review-link");
  const selectedVideo = document.querySelector("#selected-feed-video");
  const selectedPlaceholder = document.querySelector("#selected-feed-placeholder");
  const transcript = document.querySelector("#selected-transcript");
  const transcriptCount = document.querySelector("#selected-transcript-count");
  const alertList = document.querySelector("#monitor-alert-list");
  const statusLabels = {
    not_started: "Not started",
    in_progress: "In progress",
    ai_pending: "AI response pending",
    away: "Tab away",
    inactive: "Inactive",
    completed: "Completed",
  };
  const statusClasses = {
    completed: "console-state-active",
    in_progress: "console-state-active",
    not_started: "console-state-inactive",
    ai_pending: "console-state-inactive",
    away: "console-state-inactive",
    inactive: "console-state-inactive",
  };
  const participants = new Map();
  const tiles = new Map();
  const videoTracks = new Map();
  let selectedStudentEmail = "";
  let selectedTrack = null;
  let liveRoom = null;
  let refreshing = false;
  let monitorAccessDenied = false;
  let refreshInterval = null;

  const stopForAccessDenied = () => {
    monitorAccessDenied = true;
    if (refreshInterval) {
      window.clearInterval(refreshInterval);
      refreshInterval = null;
    }
    updated.textContent = "Staff access required. Live monitoring has stopped.";
    connectButton.disabled = true;
    connectButton.textContent = "Staff access required";
    const notice = document.createElement("p");
    notice.className = "monitor-empty";
    notice.textContent = "Sign in with an authorized staff account to monitor this interview.";
    grid.replaceChildren(notice);
    if (liveRoom) {
      liveRoom.disconnect().catch((error) => {
        console.error("Could not disconnect the unauthorized interview monitor.", error);
      });
      liveRoom = null;
    }
  };

  const formatDate = (value) => {
    if (!value) return "—";
    const date = new Date(value);
    return Number.isNaN(date.getTime()) ? "—" : date.toLocaleString();
  };

  const createTile = (participant) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "student-feed-tile";

    const video = document.createElement("video");
    video.autoplay = true;
    video.muted = true;
    video.playsInline = true;
    video.hidden = true;
    const placeholder = document.createElement("span");
    placeholder.className = "student-feed-placeholder";
    const name = document.createElement("strong");
    name.className = "student-feed-name";
    const status = document.createElement("span");
    status.className = "student-feed-status";
    const progress = document.createElement("small");
    progress.className = "student-feed-progress";

    button.append(video, placeholder, name, status, progress);
    button.addEventListener("click", () => selectStudent(participant.email));
    const tile = { button, video, placeholder, name, status, progress, track: null };
    tiles.set(participant.email, tile);
    return tile;
  };

  const updateTile = (participant) => {
    const tile = tiles.get(participant.email) || createTile(participant);
    const nextTrack = participant.participant_identity
      ? videoTracks.get(participant.participant_identity) || null
      : null;
    if (tile.track !== nextTrack) {
      tile.track?.detach(tile.video);
      tile.track = nextTrack;
      if (nextTrack) nextTrack.attach(tile.video);
    }

    tile.button.dataset.selected = String(participant.email === selectedStudentEmail);
    tile.button.dataset.status = participant.status;
    tile.button.setAttribute("aria-label", `View ${participant.student}'s interview`);
    tile.button.setAttribute("aria-pressed", String(participant.email === selectedStudentEmail));
    tile.name.textContent = participant.student;
    tile.status.textContent = statusLabels[participant.status] || "Unknown";
    tile.progress.textContent = `${participant.questions_asked}/${participant.question_limit} questions`;
    if (participant.face_violation_count) {
      tile.progress.textContent += ` · ${participant.face_violation_count} face violation${participant.face_violation_count === 1 ? "" : "s"}`;
    }
    tile.placeholder.textContent = tile.track
      ? ""
      : participant.camera_sharing_consented
        ? "Waiting for camera feed"
        : "Camera not shared";
    tile.placeholder.hidden = Boolean(tile.track);
    tile.video.hidden = !tile.track;
    return tile.button;
  };

  const renderTranscript = (participant) => {
    transcript.replaceChildren();
    const messages = participant?.messages || [];
    transcriptCount.textContent = `${messages.length} messages`;
    if (!messages.length) {
      const empty = document.createElement("p");
      empty.className = "monitor-empty";
      empty.textContent = participant ? "No transcript messages yet." : "Select a student to see their interview transcript.";
      transcript.append(empty);
      return;
    }
    for (const message of messages) {
      const entry = document.createElement("article");
      entry.className = `monitor-transcript-entry ${message.speaker === "candidate" ? "candidate-entry" : ""}`;
      const speaker = document.createElement("strong");
      speaker.textContent = message.speaker === "candidate" ? "Student" : "AI interviewer";
      const content = document.createElement("p");
      content.textContent = message.content;
      const time = document.createElement("small");
      time.textContent = formatDate(message.created_at);
      entry.append(speaker, content, time);
      transcript.append(entry);
    }
  };

  const updateSelectedStudent = () => {
    const participant = participants.get(selectedStudentEmail);
    selectedReview.hidden = true;

    if (!participant) {
      if (selectedTrack) selectedTrack.detach(selectedVideo);
      selectedTrack = null;
      selectedVideo.hidden = true;
      selectedPlaceholder.hidden = false;
      selectedName.textContent = "No student selected";
      selectedEmail.textContent = "Choose a tile to view the transcript.";
      selectedStatus.textContent = "Waiting";
      selectedStatus.className = "console-state";
      selectedProgress.textContent = "No interview selected.";
      selectedPlaceholder.textContent = "Select a student to inspect their interview.";
      renderTranscript(null);
      return;
    }

    selectedName.textContent = participant.student;
    selectedEmail.textContent = participant.email;
    selectedStatus.textContent = statusLabels[participant.status] || "Unknown";
    selectedStatus.className = `console-state ${statusClasses[participant.status] || ""}`;
    selectedProgress.textContent =
      `${participant.questions_asked}/${participant.question_limit} questions · ` +
      `${participant.answers_submitted} answers · Last seen ${formatDate(participant.last_seen_at)} · ` +
      `${participant.tab_switch_count} tab changes · ${participant.fullscreen_exit_count} fullscreen exits · ` +
      `${participant.face_violation_count || 0} multiple-face violations`;
    selectedReview.href = participant.review_url || "#";
    selectedReview.hidden = !participant.review_url;
    const identity = participant.participant_identity;
    const nextTrack = identity ? videoTracks.get(identity) || null : null;
    if (selectedTrack !== nextTrack) {
      selectedTrack?.detach(selectedVideo);
      selectedTrack = nextTrack;
      if (selectedTrack) selectedTrack.attach(selectedVideo);
    }
    if (selectedTrack) {
      selectedVideo.hidden = false;
      selectedPlaceholder.hidden = true;
    } else {
      selectedPlaceholder.textContent = participant.camera_sharing_consented
        ? "Waiting for the student's camera feed."
        : "The student has not opted in to camera sharing.";
    }
    renderTranscript(participant);
  };

  const selectStudent = (email) => {
    selectedStudentEmail = email;
    for (const [studentEmail, tile] of tiles) {
      const selected = studentEmail === email;
      tile.button.dataset.selected = String(selected);
      tile.button.setAttribute("aria-pressed", String(selected));
    }
    updateSelectedStudent();
  };

  const renderAlerts = () => {
    const alerts = [];
    for (const participant of participants.values()) {
      for (const alert of participant.alerts || []) {
        alerts.push({
          ...alert,
          student: participant.student,
          studentEmail: participant.email,
        });
      }
    }
    alerts.sort((left, right) => Date.parse(right.created_at) - Date.parse(left.created_at));
    alertList.replaceChildren();
    if (!alerts.length) {
      const empty = document.createElement("p");
      empty.className = "monitor-empty";
      empty.textContent = "No AI follow-up suggestions yet.";
      alertList.append(empty);
      return;
    }
    for (const alert of alerts.slice(0, 12)) {
      const item = document.createElement("article");
      item.className = "monitor-alert";
      item.setAttribute("role", "button");
      item.tabIndex = 0;
      const heading = document.createElement("div");
      heading.className = "monitor-alert-heading";
      const label = document.createElement("strong");
      label.textContent = alert.label;
      const time = document.createElement("small");
      time.textContent = formatDate(alert.created_at);
      const student = document.createElement("span");
      student.textContent = alert.student;
      const message = document.createElement("p");
      message.textContent = alert.message;
      heading.append(label, time);
      item.append(heading, student, message);
      item.addEventListener("click", () => selectStudent(alert.studentEmail));
      item.addEventListener("keydown", (event) => {
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          selectStudent(alert.studentEmail);
        }
      });
      alertList.append(item);
    }
  };

  const renderParticipants = (data) => {
    participants.clear();
    for (const participant of data.participants) {
      participants.set(participant.email, participant);
    }
    participantCount.textContent = `${data.participants.length} assigned`;

    const activeEmails = new Set(data.participants.map((participant) => participant.email));
    for (const [email, tile] of tiles) {
      if (!activeEmails.has(email)) {
        tile.track?.detach(tile.video);
        tile.button.remove();
        tiles.delete(email);
      }
    }
    const fragment = document.createDocumentFragment();
    for (const participant of data.participants) {
      fragment.append(updateTile(participant));
    }
    if (!data.participants.length) {
      const empty = document.createElement("p");
      empty.className = "monitor-empty";
      empty.textContent = "No students are assigned to this interview.";
      fragment.append(empty);
    }
    grid.replaceChildren(fragment);

    if (!participants.has(selectedStudentEmail)) {
      selectedStudentEmail = data.participants[0]?.email || "";
    }
    updateSelectedStudent();
    renderAlerts();
  };

  const addRemoteVideo = (track, participant) => {
    const identity = participant.identity;
    videoTracks.set(identity, track);
    renderParticipants({ participants: Array.from(participants.values()) });
  };

  const removeRemoteVideo = (track, participant) => {
    const identity = participant.identity;
    if (videoTracks.get(identity) === track) videoTracks.delete(identity);
    track.detach();
    renderParticipants({ participants: Array.from(participants.values()) });
  };

  const connectLiveCameras = async () => {
    if (monitorAccessDenied) return;
    if (liveRoom) {
      const room = liveRoom;
      liveRoom = null;
      await room.disconnect();
      videoTracks.clear();
      renderParticipants({ participants: Array.from(participants.values()) });
      connectButton.textContent = "Connect live cameras";
      updated.textContent = "Live cameras disconnected.";
      return;
    }
    if (!window.PrepwiseLiveKit) {
      updated.textContent = "LiveKit browser client is unavailable.";
      return;
    }

    connectButton.disabled = true;
    let room = null;
    try {
      const response = await fetch(monitor.dataset.tokenUrl, {
        credentials: "same-origin",
        cache: "no-store",
        headers: { Accept: "application/json" },
      });
      if (response.status === 401 || response.status === 403) {
        stopForAccessDenied();
        return;
      }
      const tokenData = await response.json();
      if (!response.ok) throw new Error(tokenData.error || "Could not authorize live monitoring.");

      const { Room, RoomEvent, Track } = window.PrepwiseLiveKit;
      room = new Room({ adaptiveStream: true, dynacast: true });
      liveRoom = room;
      room.on(RoomEvent.TrackSubscribed, (track, publication, participant) => {
        if (track.kind === Track.Kind.Video) addRemoteVideo(track, participant);
      });
      room.on(RoomEvent.TrackUnsubscribed, (track, publication, participant) => {
        if (track.kind === Track.Kind.Video) removeRemoteVideo(track, participant);
      });
      room.on(RoomEvent.ParticipantDisconnected, (participant) => {
        videoTracks.delete(participant.identity);
        renderParticipants({ participants: Array.from(participants.values()) });
      });
      room.on(RoomEvent.Disconnected, () => {
        if (liveRoom === room) {
          liveRoom = null;
          videoTracks.clear();
          renderParticipants({ participants: Array.from(participants.values()) });
          connectButton.textContent = "Connect live cameras";
        }
      });
      await room.connect(tokenData.url, tokenData.token);
      connectButton.textContent = "Disconnect live cameras";
      updated.textContent = "Connected; students appear when they opt in.";
      for (const participant of room.remoteParticipants.values()) {
        for (const publication of participant.videoTrackPublications.values()) {
          if (publication.track) addRemoteVideo(publication.track, participant);
        }
      }
    } catch (error) {
      if (room) await room.disconnect().catch((disconnectError) => {
        console.error("Could not close the failed live camera connection.", disconnectError);
      });
      liveRoom = null;
      connectButton.textContent = "Connect live cameras";
      updated.textContent = error.message || "Could not connect live cameras.";
      console.error("Could not connect live interview cameras.", error);
    } finally {
      connectButton.disabled = monitorAccessDenied;
    }
  };

  const refresh = async () => {
    if (monitorAccessDenied || refreshing || document.hidden) return;
    refreshing = true;
    try {
      const response = await fetch(monitor.dataset.monitorUrl, {
        credentials: "same-origin",
        cache: "no-store",
        headers: { Accept: "application/json" },
      });
      if (response.status === 401 || response.status === 403) {
        stopForAccessDenied();
        return;
      }
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const data = await response.json();
      renderParticipants(data);
      if (!liveRoom) updated.textContent = `Updated ${formatDate(data.updated_at)}`;
    } catch (error) {
      updated.textContent = "Live update failed. Refresh the page to retry.";
      console.error("Could not refresh interview monitor.", error);
    } finally {
      refreshing = false;
    }
  };

  connectButton?.addEventListener("click", connectLiveCameras);
  window.addEventListener("pagehide", () => {
    if (liveRoom) liveRoom.disconnect();
  });
  refresh();
  if (monitor.dataset.livekitConfigured === "true") {
    window.setTimeout(() => {
      if (!liveRoom) connectLiveCameras();
    }, 300);
  }
  refreshInterval = window.setInterval(refresh, 5000);
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden) refresh();
  });
})();
