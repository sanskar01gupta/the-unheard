const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;

export const speechSupported = Boolean(Recognition);

const UA = navigator.userAgent || "";
export const isIOS =
  /iPhone|iPad|iPod/i.test(UA) ||
  (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
export const isWebKit =
  isIOS || (/Safari/i.test(UA) && !/Chrome|CriOS|Edg|OPR|SamsungBrowser/i.test(UA));
export const isMobile =
  isIOS || /Android|iPhone|iPad|iPod|Mobile|SamsungBrowser/i.test(UA);

/**
 * Wraps the browser recogniser so the rest of the app never touches it.
 * Emits one "utterance" per natural pause, not per fragment.
 */
export function createRecognizer({ lang = "en-IN", onUtterance, onInterim, onError, onEnd, onStart }) {
  if (!Recognition) return null;

  const rec = new Recognition();
  rec.lang = lang;
  // Mobile recognisers are unreliable in continuous mode: Chrome Android
  // often stops delivering results, and iOS ends the session at every pause
  // anyway. One short session at a time, restarted by the app, is reliable.
  rec.continuous = isMobile ? false : !isWebKit;
  rec.interimResults = true;
  rec.maxAlternatives = 1;

  let buffer = "";
  let interim = "";
  let settle = null;
  let lastWasInterim = false;
  let langFallbackUsed = false;
  let retryWithFallback = false;

  // A natural pause should not cut a thought in half. A finalised phrase settles
  // quickly; speech that is still only interim gets a longer window so the
  // browser can finish it before we hand the thought over.
  const FINAL_SETTLE_MS = 1800;
  const INTERIM_SETTLE_MS = 2800;

  function clearSettle() {
    clearTimeout(settle);
    settle = null;
  }

  function flush() {
    clearSettle();
    const text = (buffer || interim).trim();
    buffer = "";
    interim = "";
    lastWasInterim = false;
    if (text) onUtterance && onUtterance(text);
  }

  function schedule() {
    clearSettle();
    settle = setTimeout(flush, lastWasInterim ? INTERIM_SETTLE_MS : FINAL_SETTLE_MS);
  }

  rec.onresult = (event) => {
    let live = "";
    let sawFinal = false;
    for (let i = event.resultIndex; i < event.results.length; i += 1) {
      const result = event.results[i];
      const transcript = result[0].transcript || "";
      if (result.isFinal) {
        buffer = `${buffer} ${transcript}`.trim();
        sawFinal = true;
      } else {
        live += transcript;
      }
    }

    interim = live.trim();
    if (interim) onInterim && onInterim(interim);
    lastWasInterim = Boolean(interim) || !sawFinal;
    if (buffer || interim) schedule();
  };

  rec.onstart = () => {
    onStart && onStart();
  };

  rec.onerror = (event) => {
    const error = (event && event.error) || "unknown";
    // Some iOS builds reject en-IN for recognition. Switch once to en-US and
    // let onend restart the session with the fallback language.
    if (error === "language-not-supported" && !langFallbackUsed) {
      langFallbackUsed = true;
      retryWithFallback = true;
      rec.lang = "en-US";
      return;
    }
    onError && onError(error);
  };

  rec.onend = () => {
    flush();
    if (retryWithFallback) {
      retryWithFallback = false;
      try {
        rec.start();
        return;
      } catch {
        /* fall through to the app's restart */
      }
    }
    onEnd && onEnd();
  };

  return {
    start() {
      try {
        rec.start();
        return true;
      } catch {
        // Already running is fine; anything else means the mic never opened.
        return false;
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
      clearSettle();
      buffer = "";
      interim = "";
      lastWasInterim = false;
      retryWithFallback = false;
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

/**
 * Voice output. Picks a companion voice that matches the person's choice:
 * "male" or "female". Friendly = in-language first, warmer pitch, slower pace.
 */

/* ---------------- neural server voice ---------------- */

const TTS_TIMEOUT_MS = 9000;
// 10 ms of silence. Played inside a tap to unlock audio on iOS/Android.
const SILENT_WAV =
  "data:audio/wav;base64,UklGRnQAAABXQVZFZm10IBAAAAABAAEAQB8AAEAfAAABAAgAZGF0YVAAAACAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgA==";

let audioElement = null;
let audioObjectUrl = "";
let audioUnlocked = false;
let audioFinish = null;
let speechToken = 0;
let ttsAbort = null;
let ttsMeta = null;
let ttsMetaRequested = false;
let ttsFailures = 0;
let ttsDisabledUntil = 0;
// Once a language has a neural provider, stay on it for the session. The
// server uses this to avoid changing voice when a provider has a slow moment.
const ttsProviderLocks = { en: "", hi: "" };

function ttsFamily(lang) {
  return (lang || "en").toLowerCase().startsWith("hi") ? "hi" : "en";
}

function getAudioElement() {
  if (!audioElement) {
    audioElement = new Audio();
    audioElement.preload = "auto";
    audioElement.setAttribute("playsinline", "");
  }
  return audioElement;
}

function releaseAudioUrl() {
  if (!audioObjectUrl) return;
  try {
    URL.revokeObjectURL(audioObjectUrl);
  } catch {
    /* ignore */
  }
  audioObjectUrl = "";
}

/**
 * iOS/Safari only allow audio that was first started inside a tap. A silent
 * clip on the shared element unlocks every later reply from the same element.
 */
function unlockAudio() {
  if (audioUnlocked) return;
  audioUnlocked = true;
  try {
    const audio = getAudioElement();
    audio.muted = true;
    audio.src = SILENT_WAV;
    const attempt = audio.play();
    const settle = () => {
      try {
        audio.pause();
        audio.currentTime = 0;
      } catch {
        /* ignore */
      }
      audio.muted = false;
    };
    if (attempt && attempt.then) {
      attempt.then(settle).catch(() => {
        audio.muted = false;
      });
    } else {
      settle();
    }
  } catch {
    /* ignore */
  }
}

function loadTtsMeta() {
  if (ttsMetaRequested) return;
  ttsMetaRequested = true;
  fetch("/api/tts")
    .then((response) => (response.ok ? response.json() : null))
    .then((data) => {
      if (!data || !data.voices) {
        ttsDisabledUntil = Date.now() + 120000;
        return;
      }
      ttsMeta = data.voices;
      if (!Array.isArray(data.providers) || !data.providers.length) {
        ttsDisabledUntil = Date.now() + 120000;
      }
      window.dispatchEvent(new CustomEvent("unheard:voice-meta"));
    })
    .catch(() => {
      // No server voice here. Use browser speech without a long wait.
      ttsDisabledUntil = Date.now() + 120000;
    });
}

loadTtsMeta();

function serverVoiceName(lang, gender) {
  if (!ttsMeta) return "";
  const family = (lang || "en-IN").toLowerCase().startsWith("hi") ? "hi" : "en";
  const set = ttsMeta[family] || ttsMeta.en;
  if (!set) return "";
  return (gender === "female" ? set.female : set.male) || "";
}

async function fetchServerVoice(text, lang, gender, signal, preferred) {
  const body = { text, lang, gender };
  if (preferred) body.provider = preferred;

  const response = await fetch("/api/tts", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal,
  });

  if (!response.ok) return null;
  const type = (response.headers.get("Content-Type") || "").toLowerCase();
  if (!type.startsWith("audio/")) return null;
  const blob = await response.blob();
  if (!blob.size) return null;
  return {
    blob,
    provider: (response.headers.get("X-TTS-Provider") || "").toLowerCase(),
    voice: response.headers.get("X-TTS-Voice") || "",
  };
}

function playServerVoice(blob, token) {
  return new Promise((resolve) => {
    const audio = getAudioElement();
    releaseAudioUrl();
    audioObjectUrl = URL.createObjectURL(blob);
    audio.muted = false;
    audio.src = audioObjectUrl;

    let settled = false;
    let cap = 0;
    const finish = (ok) => {
      if (settled) return;
      settled = true;
      clearTimeout(cap);
      audioFinish = null;
      audio.onended = null;
      audio.onerror = null;
      resolve(ok);
    };
    audioFinish = finish;

    // A stuck element must never block the conversation forever.
    cap = setTimeout(() => {
      try {
        audio.pause();
      } catch {
        /* ignore */
      }
      finish(true);
    }, 45000);

    audio.onended = () => {
      releaseAudioUrl();
      finish(true);
    };
    audio.onerror = () => {
      releaseAudioUrl();
      finish(false);
    };

    if (token !== speechToken) {
      finish(true);
      return;
    }

    let attempt = null;
    try {
      attempt = audio.play();
    } catch {
      finish(false);
      return;
    }
    if (attempt && attempt.then) {
      attempt
        .then(() => {
          // A stop that landed while play() was starting still counts as done.
          if (token !== speechToken) {
            try {
              audio.pause();
            } catch {
              /* ignore */
            }
            finish(true);
          }
        })
        .catch(() => {
          releaseAudioUrl();
          finish(false);
        });
    }
  });
}

let voices = [];
let voicesSettled = false;
let resolveVoices;
const voicesReady = new Promise((resolve) => {
  resolveVoices = resolve;
});

function settleVoices() {
  if (voicesSettled) return;
  voicesSettled = true;
  resolveVoices();
}

function loadVoices() {
  if (!("speechSynthesis" in window)) {
    settleVoices();
    return;
  }
  voices = window.speechSynthesis.getVoices() || [];
  if (voices.length) settleVoices();
}

if ("speechSynthesis" in window) {
  loadVoices();
  window.speechSynthesis.onvoiceschanged = loadVoices;
  // Some browsers never fire voiceschanged. Do not wait forever.
  setTimeout(() => {
    loadVoices();
    settleVoices();
  }, 2500);
} else {
  settleVoices();
}

/**
 * iOS/Safari only allow the FIRST speak() inside a real tap/click handler.
 * Call this synchronously from a gesture: it opens a muted utterance so every
 * later reply can speak after an API request. Re-prime if the engine has been
 * idle for a while, because some iOS versions lock the audio session again.
 */
let primedAt = 0;
let primeConfirmed = false;
export function primeSpeech() {
  // Unlock the shared audio element first, even when browser speech is the
  // fallback. Both paths then work after an async reply.
  unlockAudio();
  if (!("speechSynthesis" in window)) return;
  try {
    const synth = window.speechSynthesis;
    loadVoices();
    if (synth.paused) synth.resume();
    // Re-prime if the engine was never confirmed or the session has gone cold.
    if (primeConfirmed && Date.now() - primedAt < 30000) return;
    primedAt = Date.now();

    const unlock = new SpeechSynthesisUtterance(" ");
    unlock.volume = 0;
    unlock.rate = 1;
    unlock.lang = "en-US";
    unlock.onstart = () => {
      primeConfirmed = true;
    };
    unlock.onend = () => {
      primeConfirmed = true;
    };
    synth.speak(unlock);
  } catch {
    /* ignore */
  }
}

const MALE_HINTS = [
  "ravi", "rishi", "hemant", "prabhat", "david", "mark", "george", "daniel", "alex",
  "guy", "ryan", "james", "thomas", "oliver", "arthur", "andrew", "brian",
  "christopher", "eric", "roger", "steffan", "male",
];
const FEMALE_HINTS = [
  "heera", "kalpana", "aditi", "swara", "neerja", "lekha", "veena", "kanya",
  "zira", "susan", "samantha", "karen", "moira", "tessa", "victoria", "fiona",
  "serena", "jenny", "aria", "sonia", "natasha", "libby", "michelle", "emma",
  "ava", "female",
];

function genderOf(name) {
  const n = (name || "").toLowerCase();
  // Check female first: "female" contains "male".
  if (FEMALE_HINTS.some((hint) => n.includes(hint))) return "female";
  if (MALE_HINTS.some((hint) => n.includes(hint))) return "male";
  return "";
}

function scoreVoice(voice, lang, gender) {
  const name = (voice.name || "").toLowerCase();
  const voiceLang = (voice.lang || "").toLowerCase();
  const target = (lang || "en-IN").toLowerCase();
  const family = target.split("-")[0];
  let score = 0;

  if (voiceLang === target) score += 60;
  else if (voiceLang.startsWith(`${family}-`)) score += 30;
  else if (voiceLang.startsWith("en")) score += 10;

  const voiceGender = genderOf(name);
  if (voiceGender === gender) score += 45;
  else if (voiceGender && voiceGender !== gender) score -= 30;

  if (/natural|neural/.test(name)) score += 40;
  if (/google/.test(name)) score += 20;
  if (/online/.test(name)) score += 14;
  if (!voice.localService) score += 6;
  if (/desktop/.test(name)) score -= 12;
  if (/compact|espeak|robot|synthetic/.test(name)) score -= 28;
  if (/aria|jenny|neerja|prabhat|swara|madhur|aditi|kalpana|ravi|heera|samantha|ava|serena/.test(name)) {
    score += 10;
  }

  return score;
}

export function pickVoice(lang, gender = "male") {
  if (!voices.length) loadVoices();
  if (!voices.length) return null;

  const want = gender === "female" ? "female" : "male";
  const ranked = voices
    .map((voice) => ({ voice, score: scoreVoice(voice, lang, want) }))
    .sort((a, b) => b.score - a.score);

  const best = ranked[0];
  if (best && best.score < 20) {
    const rightGender = ranked.find(({ voice }) => genderOf(voice.name) === want);
    if (rightGender) return rightGender.voice;
  }
  return best ? best.voice : null;
}

/** Human-readable label for the chosen companion voice. */
export function voiceName(lang, gender = "male") {
  const neural = serverVoiceName(lang, gender);
  if (neural) return neural;
  const voice = pickVoice(lang, gender);
  if (!voice) return "System default";
  const name = (voice.name || "").replace(/^Microsoft |^Google /, "");
  return `${name} · ${voice.lang}`;
}

/** Script-aware: Devanagari replies should not be read by an English voice. */
function effectiveLang(text, lang) {
  if (/[\u0900-\u097F]/.test(text || "")) return "hi-IN";
  if (!lang || lang.toLowerCase().startsWith("hi")) return "en-IN";
  return lang;
}

/**
 * Chrome cuts a single utterance at ~15s. Keep each chunk comfortably under it.
 * Break at sentence ends first, then at commas, so a long thought gets a
 * natural breath instead of being sliced mid-phrase.
 */
function splitSpeech(text, max = 170) {
  const clean = (text || "").replace(/\s+/g, " ").trim();
  if (!clean) return [];
  if (clean.length <= max) return [clean];

  const sentences = clean.match(/[^.!?।]+[.!?।]*/g) || [clean];
  const pieces = [];

  sentences.forEach((sentence) => {
    const s = sentence.trim();
    if (!s) return;
    if (s.length <= max * 1.2) {
      pieces.push(s);
      return;
    }
    const clauses = s.match(/[^,;:—–]+[,;:—–]*/g) || [s];
    let current = "";
    clauses.forEach((clause) => {
      const c = clause.trim();
      if (!c) return;
      if (!current) current = c;
      else if (`${current} ${c}`.length <= max) current = `${current} ${c}`;
      else {
        pieces.push(current);
        current = c;
      }
    });
    if (current) pieces.push(current);
  });

  // Merge very small pieces so the voice does not stop every few words.
  const chunks = [];
  pieces.forEach((piece) => {
    if (!piece) return;
    const last = chunks.length - 1;
    if (last >= 0 && `${chunks[last]} ${piece}`.length <= max) {
      chunks[last] = `${chunks[last]} ${piece}`;
    } else {
      chunks.push(piece);
    }
  });

  return chunks.flatMap((chunk) =>
    chunk.length <= max * 1.5
      ? [chunk]
      : chunk.match(new RegExp(`.{1,${max}}(\\s|$)`, "g")).map((s) => s.trim())
  );
}

function speakChunk(synth, text, lang, gender, retry = false) {
  return new Promise((resolve) => {
    const baseLang = effectiveLang(text, lang);
    // If the first attempt never started, fall back to the most widely
    // available English locale before giving up.
    const targetLang =
      retry && baseLang.toLowerCase().startsWith("en") ? "en-US" : baseLang;
    const voice = retry ? null : pickVoice(targetLang, gender);
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.lang = voice ? voice.lang : targetLang;
    if (voice) utterance.voice = voice;
    // Slightly under natural pace, with a warmer pitch. Short lines are given
    // a touch more room so a greeting never sounds clipped or rushed.
    utterance.rate = text.length <= 60 ? 0.86 : 0.9;
    utterance.pitch = gender === "female" ? 1.0 : 0.95;
    utterance.volume = 1;

    let done = false;
    let started = false;
    let watchdog = 0;
    let cap = 0;

    const finish = (spoke) => {
      if (done) return;
      done = true;
      clearTimeout(watchdog);
      clearTimeout(cap);
      resolve(Boolean(spoke || started));
    };

    utterance.onstart = () => {
      started = true;
    };
    utterance.onend = () => finish(true);
    utterance.onerror = (event) => {
      // "interrupted" is what cancel() reports; it is not a real failure.
      const error = event && event.error;
      finish(started || error === "interrupted");
    };

    // Some Android/iOS builds silently drop an utterance after cancel().
    // If it never starts, cancel it and retry once with the default voice.
    watchdog = setTimeout(() => {
      if (done || started || synth.speaking || synth.pending) return;
      done = true;
      try {
        synth.cancel();
      } catch {
        /* ignore */
      }
      if (retry) {
        resolve(false);
        return;
      }
      setTimeout(() => {
        speakChunk(synth, text, lang, gender, true).then(resolve);
      }, 80);
    }, 2200);

    // Hard cap so a stuck utterance can never block the conversation.
    cap = setTimeout(() => finish(started), 18000);

    try {
      if (synth.paused) synth.resume();
      synth.speak(utterance);
    } catch {
      finish(false);
    }
  });
}

async function speakBrowser(text, { lang = "en-IN", gender = "male", token = 0 } = {}) {
  if (!("speechSynthesis" in window) || !text) return false;

  // On phones getVoices() can stay empty for a while. Do not hold the reply
  // hostage: speak with the engine default if the list never settles.
  await Promise.race([
    voicesReady,
    new Promise((resolve) => setTimeout(resolve, isMobile ? 700 : 1500)),
  ]);

  if (token && token !== speechToken) return true;

  const synth = window.speechSynthesis;
  const chunks = splitSpeech(text);
  if (!chunks.length) return false;

  try {
    if (synth.paused) synth.resume();
    // Only cancel when something is actually queued. An unconditional cancel
    // right before speak() is a known Android/iOS way to lose the utterance.
    if (synth.speaking || synth.pending) {
      synth.cancel();
      await new Promise((resolve) => setTimeout(resolve, isMobile ? 160 : 60));
    }
  } catch {
    /* ignore */
  }

  let spoke = false;
  for (let i = 0; i < chunks.length; i += 1) {
    if (token && token !== speechToken) return true;
    const ok = await speakChunk(synth, chunks[i], lang, gender);
    spoke = spoke || ok;
    // A short breath between chunks; the voice feels less machine-gun.
    if (i < chunks.length - 1) {
      await new Promise((resolve) => setTimeout(resolve, 120));
    }
  }
  return spoke;
}

export async function speak(text, { lang = "en-IN", gender = "male" } = {}) {
  if (!text) return false;

  // Runs inside the tap when there is one, before any await.
  unlockAudio();

  const token = ++speechToken;

  // Prefer the server's neural voice. If it is slow, unavailable or blocked,
  // the browser voice below keeps the conversation working.
  let blob = null;
  const family = ttsFamily(lang);
  const preferred = ttsProviderLocks[family];
  const canTryServer = Date.now() >= ttsDisabledUntil;

  if (canTryServer) {
    try {
      const controller = new AbortController();
      ttsAbort = controller;
      const timer = setTimeout(() => controller.abort(), TTS_TIMEOUT_MS);
      try {
        const fetched = await fetchServerVoice(
          text,
          lang,
          gender,
          controller.signal,
          preferred
        );
        if (fetched) {
          blob = fetched.blob;
          if (fetched.provider) ttsProviderLocks[family] = fetched.provider;
        }
      } finally {
        clearTimeout(timer);
        if (ttsAbort === controller) ttsAbort = null;
      }
    } catch {
      blob = null;
    }
  }

  if (token !== speechToken) return true;

  if (blob) {
    ttsFailures = 0;
    ttsDisabledUntil = 0;
  } else if (canTryServer) {
    // A single provider hiccup should not exile the session to the browser
    // voice for two minutes. After three consecutive failures, pause briefly
    // and then try the same neural provider again.
    ttsFailures += 1;
    if (ttsFailures >= 3) {
      ttsFailures = 0;
      ttsDisabledUntil = Date.now() + 10000;
    }
  }

  if (blob) {
    const played = await playServerVoice(blob, token);
    if (played) return true;
    if (token !== speechToken) return true;
  }

  return speakBrowser(text, { lang, gender, token });
}

export function stopSpeaking() {
  speechToken += 1;

  if (ttsAbort) {
    try {
      ttsAbort.abort();
    } catch {
      /* ignore */
    }
    ttsAbort = null;
  }

  if (audioFinish) {
    const finish = audioFinish;
    audioFinish = null;
    finish(true);
  }

  if (audioElement) {
    try {
      audioElement.pause();
      audioElement.currentTime = 0;
    } catch {
      /* ignore */
    }
  }
  releaseAudioUrl();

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
