const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;

export const speechSupported = Boolean(Recognition);

const UA = navigator.userAgent || "";
export const isIOS =
  /iPhone|iPad|iPod/i.test(UA) ||
  (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
export const isWebKit =
  isIOS || (/Safari/i.test(UA) && !/Chrome|CriOS|Edg|OPR|SamsungBrowser/i.test(UA));
export const isMobile =
  /Android|iPhone|iPad|iPod|Mobile|SamsungBrowser/i.test(UA);

/**
 * Wraps the browser recogniser so the rest of the app never touches it.
 * Emits one "utterance" per natural pause, not per fragment.
 */
export function createRecognizer({ lang = "en-IN", onUtterance, onInterim, onError, onEnd }) {
  if (!Recognition) return null;

  const rec = new Recognition();
  rec.lang = lang;
  // iOS/Safari ignores continuous finals: run one session per pause instead,
  // and let the app restart it. Chromium keeps one long session.
  rec.continuous = !isWebKit;
  rec.interimResults = true;
  rec.maxAlternatives = 1;

  let buffer = "";
  let interim = "";
  let settle = null;
  let lastWasInterim = false;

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
      clearSettle();
      buffer = "";
      interim = "";
      lastWasInterim = false;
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
 * Call this synchronously from a gesture: it opens a muted, instant utterance
 * so every later reply can speak after an API request.
 */
let primed = false;
export function primeSpeech() {
  if (!("speechSynthesis" in window)) return;
  try {
    const synth = window.speechSynthesis;
    loadVoices();
    if (synth.paused) synth.resume();
    if (primed) return;
    primed = true;

    const unlock = new SpeechSynthesisUtterance(" ");
    unlock.volume = 0;
    unlock.rate = 10;
    unlock.lang = "en-IN";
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

function speakChunk(synth, text, lang, gender) {
  return new Promise((resolve) => {
    const targetLang = effectiveLang(text, lang);
    const voice = pickVoice(targetLang, gender);
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.lang = voice ? voice.lang : targetLang;
    if (voice) utterance.voice = voice;
    // Slightly under natural pace, with a warmer pitch. Short lines are given
    // a touch more room so a greeting never sounds clipped or rushed.
    utterance.rate = text.length <= 60 ? 0.86 : 0.9;
    utterance.pitch = gender === "female" ? 1.0 : 0.95;
    utterance.volume = 1;

    let done = false;
    const finish = () => {
      if (done) return;
      done = true;
      resolve();
    };

    utterance.onend = finish;
    utterance.onerror = finish;
    setTimeout(finish, 18000);

    try {
      if (synth.paused) synth.resume();
      synth.speak(utterance);
    } catch {
      finish();
    }
  });
}

export async function speak(text, { lang = "en-IN", gender = "male" } = {}) {
  if (!("speechSynthesis" in window) || !text) return;

  await voicesReady;

  const synth = window.speechSynthesis;
  const chunks = splitSpeech(text);
  if (!chunks.length) return;

  try {
    if (synth.paused) synth.resume();
    synth.cancel();
  } catch {
    /* ignore */
  }

  // Chrome can drop an utterance queued in the same tick as cancel().
  // A slightly longer beat also stops the first syllable being clipped.
  await new Promise((resolve) => setTimeout(resolve, 90));

  for (let i = 0; i < chunks.length; i += 1) {
    await speakChunk(synth, chunks[i], lang, gender);
    // A short breath between chunks; the voice feels less machine-gun.
    if (i < chunks.length - 1) {
      await new Promise((resolve) => setTimeout(resolve, 120));
    }
  }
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
