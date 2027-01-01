(function () {
  "use strict";

  const root = document.querySelector("[data-etg-voice]");
  if (!root) return;

  const input = document.querySelector("#etg-ai-message");
  const listenButton = root.querySelector("[data-voice-listen]");
  const stopButton = root.querySelector("[data-voice-stop]");
  const languageSelect = root.querySelector("[data-voice-language]");
  const voiceSelect = root.querySelector("[data-voice-choice]");
  const rateInput = root.querySelector("[data-voice-rate]");
  const status = root.querySelector("[data-voice-status]");
  const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  let recognition = null;
  let listening = false;

  function announce(message) {
    if (status) status.textContent = message;
  }

  function stopSpeaking() {
    if ("speechSynthesis" in window) window.speechSynthesis.cancel();
  }

  function stopListening() {
    if (recognition && listening) {
      try { recognition.stop(); } catch (_error) { /* already stopped */ }
    }
    listening = false;
    if (listenButton) listenButton.disabled = !SpeechRecognition;
  }

  function populateVoices() {
    if (!("speechSynthesis" in window) || !voiceSelect) return;
    const previous = voiceSelect.value;
    const voices = window.speechSynthesis.getVoices();
    voiceSelect.replaceChildren();
    const automatic = document.createElement("option");
    automatic.value = "";
    automatic.textContent = "Automatic device voice";
    voiceSelect.appendChild(automatic);
    voices.forEach(function (voice, index) {
      const option = document.createElement("option");
      option.value = String(index);
      option.textContent = voice.name + " (" + voice.lang + ")";
      voiceSelect.appendChild(option);
    });
    if (previous && Array.from(voiceSelect.options).some(option => option.value === previous)) {
      voiceSelect.value = previous;
    }
  }

  if (!SpeechRecognition) {
    listenButton.disabled = true;
    announce("Voice typing is not supported by this browser. You can still use Read aloud where available.");
  } else {
    recognition = new SpeechRecognition();
    recognition.continuous = false;
    recognition.interimResults = false;
    recognition.maxAlternatives = 1;
    recognition.onstart = function () {
      listening = true;
      listenButton.disabled = true;
      announce("Listening. Speak now; your words will appear in the message box and will not be sent automatically.");
    };
    recognition.onresult = function (event) {
      const transcript = event.results && event.results[0] && event.results[0][0]
        ? event.results[0][0].transcript.trim() : "";
      if (transcript && input) {
        input.value = input.value.trim()
          ? input.value.replace(/\s+$/, "") + " " + transcript
          : transcript;
        input.dispatchEvent(new Event("input", { bubbles: true }));
        input.focus();
        announce("Voice text added. Review it, then press Save message to send.");
      } else {
        announce("No speech was recognised. Please try again or type your message.");
      }
    };
    recognition.onerror = function (event) {
      const messages = {
        "not-allowed": "Microphone permission was denied. Check your browser permissions.",
        "service-not-allowed": "The browser speech service is unavailable or blocked.",
        "no-speech": "No speech was detected. Please try again.",
        "audio-capture": "No microphone was found or it is unavailable.",
        "network": "The browser speech service reported a network error."
      };
      announce(messages[event.error] || "Voice input stopped: " + event.error + ".");
    };
    recognition.onend = function () {
      listening = false;
      listenButton.disabled = false;
    };
  }

  listenButton.addEventListener("click", function () {
    if (!recognition) return;
    stopSpeaking();
    recognition.lang = languageSelect.value || "en-UG";
    try {
      recognition.start();
    } catch (_error) {
      announce("Voice input is already starting. Wait a moment and try again.");
    }
  });

  stopButton.addEventListener("click", function () {
    stopListening();
    stopSpeaking();
    announce("Voice activity stopped.");
  });

  function speak(text) {
    if (!("speechSynthesis" in window)) {
      announce("Read aloud is not supported by this browser.");
      return;
    }
    const cleanText = (text || "").trim();
    if (!cleanText) return;
    stopListening();
    stopSpeaking();
    const utterance = new SpeechSynthesisUtterance(cleanText);
    utterance.lang = languageSelect.value || "en-UG";
    utterance.rate = Number(rateInput.value || 1);
    const selectedIndex = voiceSelect.value;
    const voices = window.speechSynthesis.getVoices();
    if (selectedIndex !== "" && voices[Number(selectedIndex)]) {
      utterance.voice = voices[Number(selectedIndex)];
      utterance.lang = utterance.voice.lang || utterance.lang;
    }
    utterance.onstart = function () { announce("Reading the assistant response aloud."); };
    utterance.onend = function () { announce("Finished reading the response."); };
    utterance.onerror = function () { announce("The device could not play this response."); };
    window.speechSynthesis.speak(utterance);
  }

  root.querySelectorAll("[data-voice-speak]").forEach(function (button) {
    button.addEventListener("click", function () {
      const target = button.closest("[data-voice-message]");
      const text = target && target.querySelector("[data-voice-text]");
      if (text) speak(text.textContent);
    });
  });

  if ("speechSynthesis" in window) {
    populateVoices();
    window.speechSynthesis.onvoiceschanged = populateVoices;
  } else {
    root.querySelectorAll("[data-voice-speak]").forEach(button => { button.disabled = true; });
    announce("Read aloud is not supported by this browser.");
  }

  window.addEventListener("pagehide", function () {
    stopListening();
    stopSpeaking();
  });
})();