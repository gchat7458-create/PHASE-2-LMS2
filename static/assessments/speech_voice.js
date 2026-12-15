(() => {
  const femaleVoiceName = /\b(?:female|woman|heera|aditi|neerja|veena|priya|swara|ananya|kajal)\b/i;
  const indianEnglishLanguage = /^en[-_]in(?:$|[-_])/i;
  const englishLanguage = /^en[-_]/i;

  const normalizeLanguage = (language) => (language || "en-IN").toLowerCase().replace(/_/g, "-");
  const isIndianEnglishFemaleVoice = (voice) => (
    indianEnglishLanguage.test(voice.lang)
    && femaleVoiceName.test(voice.name)
  );

  const selectVoice = (voices, language) => {
    const requestedLanguage = normalizeLanguage(language);
    const requestedBase = requestedLanguage.split("-")[0];
    const candidates = englishLanguage.test(requestedLanguage)
      ? voices.filter((voice) => englishLanguage.test(voice.lang))
      : voices.filter((voice) => normalizeLanguage(voice.lang).split("-")[0] === requestedBase);

    const scoreVoice = (voice) => {
      const voiceLanguage = normalizeLanguage(voice.lang);
      const isEnglishRequest = englishLanguage.test(requestedLanguage);
      const isFemaleNamed = femaleVoiceName.test(voice.name);
      return (isEnglishRequest
        ? (isFemaleNamed ? 300 : 0)
          + (indianEnglishLanguage.test(voice.lang) ? 200 : 0)
          + (voiceLanguage === requestedLanguage ? 50 : 0)
        : (voiceLanguage === requestedLanguage ? 300 : 100)
          + (isFemaleNamed ? 50 : 0))
        + (/\b(?:natural|neural|online)\b/i.test(voice.name) ? 5 : 0)
        + (voice.default ? 1 : 0);
    };

    return [...candidates].sort((left, right) => scoreVoice(right) - scoreVoice(left))[0] || null;
  };

  const cleanText = (text) => String(text || "")
    .replace(/\[([^\]]+)\]\([^)]+\)/g, "$1")
    .replace(/^\s{0,3}#{1,6}\s*/gm, "")
    .replace(/(^|\s)#{1,6}(?=\s|[A-Za-z])/g, "$1")
    .replace(/^\s*(?:[-+*]|\d+[.)])\s+/gm, "")
    .replace(/^\s*>\s?/gm, "")
    .replace(/(\*\*|__)(.+?)\1/g, "$2")
    .replace(/~~(.+?)~~/g, "$1")
    .replace(/`([^`]+)`/g, "$1")
    .replace(/(^|[^*])\*([^*]+)\*(?!\*)/g, "$1$2")
    .replace(/(^|[^_])_([^_]+)_(?!_)/g, "$1$2")
    .replace(/[ \t]*\n[ \t]*/g, " ")
    .replace(/\s+/g, " ")
    .trim();

  const speak = (text, language = "en-IN", handlers = {}) => {
    const synthesis = window.speechSynthesis;
    if (!synthesis || typeof window.SpeechSynthesisUtterance !== "function") return false;

    synthesis.cancel();
    const speakWithVoices = (voices) => {
      const voice = selectVoice(voices, language);
      const utterance = new window.SpeechSynthesisUtterance(cleanText(text));
      utterance.lang = language || "en-IN";
      utterance.rate = 0.95;
      if (voice) utterance.voice = voice;
      utterance.onstart = () => handlers.onstart?.({
        voice,
        isIndianEnglishFemaleVoice: voice ? isIndianEnglishFemaleVoice(voice) : false,
      });
      utterance.onend = () => handlers.onend?.();
      utterance.onerror = () => handlers.onerror?.();
      synthesis.speak(utterance);
    };

    const voices = synthesis.getVoices();
    if (voices.length) {
      speakWithVoices(voices);
      return true;
    }

    let settled = false;
    let voiceLoadTimeout = null;
    const speakWhenReady = () => {
      if (settled) return;
      const availableVoices = synthesis.getVoices();
      if (!availableVoices.length && !voiceLoadTimeout) return;
      settled = true;
      synthesis.removeEventListener?.("voiceschanged", speakWhenReady);
      if (voiceLoadTimeout) window.clearTimeout(voiceLoadTimeout);
      speakWithVoices(availableVoices);
    };
    synthesis.addEventListener?.("voiceschanged", speakWhenReady);
    voiceLoadTimeout = window.setTimeout(speakWhenReady, 1200);
    return true;
  };

  window.prepwiseSpeechVoice = Object.freeze({ cleanText, speak });
})();
