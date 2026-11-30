const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;

export const speechSupported = Boolean(Recognition);

/**
 * Wraps the browser recogniser so the rest of the app never touches it.
 * Emits one "utterance" per natural pause, not per fragment.
 */
export function createRecognizer({ lang = "en-IN", onUtterance, onInterim, onError, onEnd }) {
  if (!Recognition) return null;

  const rec = new Recognition();
  rec.lang = lang;
  rec.continuous = true;
  rec.interimResults = true;
  rec.maxAlternatives = 1;

  let buffer = "";
  let settle = null;

  function flush() {
    clearTimeout(settle);
    const text = buffer.trim();
    buffer = "";
    if (text) onUtterance && onUtterance(text);
  }

  rec.onresult = (event) => {
    let interim = "";
    for (let i = event.resultIndex; i < event.results.length; i += 1) {
      const result = event.results[i];
      const transcript = result[0].transcript || "";
      if (result.isFinal) {
        buffer = `${buffer} ${transcript}`.trim();
      } else {
        interim += transcript;
      }
    }

    if (interim) onInterim && onInterim(interim);

    clearTimeout(settle);
    settle = setTimeout(flush, 1400);
  };

  rec.onerror = (event) => {
    onError && onError(event.error || "unknown");
  };

  rec.onend = () => {
    flush();
    onEnd && onEnd();
  };

  return {
    start() {
      try {
        rec.start();
      } catch {
        /* already started: ignore */
      }
    },
    stop() {
      try {
        rec.stop();
      } catch {
        /* ignore */
      }
    },
    abort() {
      clearTimeout(settle);
      buffer = "";
      try {
        rec.abort();
      } catch {
        /* ignore */
      }
    },
    setLang(next) {
      rec.lang = next;
    },
  };
}

/** One-shot dictation for short text fields. Returns a stop function. */
export function dictate({ lang = "en-IN", onResult, onError } = {}) {
  if (!Recognition) {
    onError && onError("unsupported");
    return () => {};
  }

  const rec = new Recognition();
  rec.lang = lang;
  rec.continuous = false;
  rec.interimResults = false;
  rec.maxAlternatives = 1;

  rec.onresult = (event) => {
    const text = (event.results[0] && event.results[0][0] && event.results[0][0].transcript || "").trim();
    if (text) onResult && onResult(text);
  };
  rec.onerror = (event) => onError && onError(event.error || "unknown");

  try {
    rec.start();
  } catch {
    onError && onError("start-failed");
  }

  return () => {
    try { rec.abort(); } catch { /* ignore */ }
  };
}

let voices = [];

function loadVoices() {
  if (!("speechSynthesis" in window)) return;
  voices = window.speechSynthesis.getVoices() || [];
}

if ("speechSynthesis" in window) {
  loadVoices();
  window.speechSynthesis.onvoiceschanged = loadVoices;
}

function pickVoice(lang) {
  if (!voices.length) loadVoices();
  const exact = voices.find((v) => v.lang && v.lang.toLowerCase() === lang.toLowerCase());
  if (exact) return exact;
  const family = lang.split("-")[0].toLowerCase();
  return (
    voices.find((v) => v.lang && v.lang.toLowerCase().startsWith(family)) ||
    voices.find((v) => v.lang && v.lang.toLowerCase().startsWith("en-in")) ||
    null
  );
}

export function speak(text, { lang = "en-IN" } = {}) {
  return new Promise((resolve) => {
    if (!("speechSynthesis" in window) || !text) {
      resolve();
      return;
    }

    window.speechSynthesis.cancel();

    const utterance = new SpeechSynthesisUtterance(text);
    utterance.rate = 0.96;
    utterance.pitch = 0.98;

    const voice = pickVoice(lang);
    if (voice) utterance.voice = voice;

    let done = false;
    const finish = () => {
      if (done) return;
      done = true;
      resolve();
    };

    utterance.onend = finish;
    utterance.onerror = finish;
    setTimeout(finish, 16000);

    window.speechSynthesis.speak(utterance);
  });
}

export function stopSpeaking() {
  if ("speechSynthesis" in window) window.speechSynthesis.cancel();
}

/**
 * Real microphone level, 0..1. Returns a stop function.
 * If the mic is unavailable the callback simply never fires, so the caller
 * can keep its idle animation running.
 */
export function startMeter(onLevel) {
  let context = null;
  let stream = null;
  let frame = 0;
  let stopped = false;
  let analyser = null;
  let data = null;

  (async () => {
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      if (stopped) {
        stream.getTracks().forEach((track) => track.stop());
        return;
      }

      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      context = new AudioCtx();
      const source = context.createMediaStreamSource(stream);
      analyser = context.createAnalyser();
      analyser.fftSize = 256;
      analyser.smoothingTimeConstant = 0.75;
      source.connect(analyser);
      data = new Uint8Array(analyser.frequencyBinCount);

      const loop = () => {
        if (stopped) return;
        analyser.getByteFrequencyData(data);
        let sum = 0;
        for (let i = 0; i < data.length; i += 1) sum += data[i];
        onLevel(Math.min(1, sum / data.length / 70));
        frame = requestAnimationFrame(loop);
      };
      loop();
    } catch {
      /* no meter available */
    }
  })();

  return () => {
    stopped = true;
    cancelAnimationFrame(frame);
    if (stream) stream.getTracks().forEach((track) => track.stop());
    if (context && context.state !== "closed") {
      context.close().catch(() => {});
    }
  };
}
