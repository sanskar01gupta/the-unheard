import { loadState, saveState, clearState } from "./store.js?v=3";
import * as api from "./api.js?v=3";
import {
  speechSupported,
  createRecognizer,
  speak,
  stopSpeaking,
  startMeter,
  dictate,
} from "./voice.js?v=3";

const $ = (sel) => document.querySelector(sel);
const $$ = (sel) => Array.from(document.querySelectorAll(sel));

const saved = loadState();

const state = {
  profile: { ...saved.profile },
  sessions: Array.isArray(saved.sessions) ? saved.sessions : [],
  thoughts: Array.isArray(saved.thoughts) ? saved.thoughts : [],
  history: [],
  turn: 0,
  step: 1,
  muted: false,
  active: false,
  speaking: false,
  wantListen: false,
  readingSaved: false,
  timerId: null,
  liveSince: 0,
  lastSpeech: 0,
  hintLevel: 0,
  draft: null,
  recognizer: null,
  stopMeter: null,
  quickRecognizer: null,
};

const TABS = {
  home: "s-home",
  thoughts: "s-thoughts",
  history: "s-history",
  profile: "s-profile",
};

/* ---------------- shell ---------------- */

function show(screenId) {
  $$(".screen").forEach((el) => el.classList.toggle("is-active", el.id === screenId));

  const isTab = Object.values(TABS).includes(screenId);
  $("#nav").hidden = !isTab;

  // A toast from the previous screen should not follow the person around.
  clearTimeout(toastTimer);
  $("#toast").classList.remove("is-on");

  if (isTab) {
    const name = Object.keys(TABS).find((key) => TABS[key] === screenId);
    $$(".nav-item, .tertiary-link").forEach((btn) => {
      btn.classList.toggle("is-active", btn.dataset.tab === name);
    });
  }
}

function setTab(name) {
  show(TABS[name]);
  if (name === "home") renderHome();
  if (name === "thoughts") renderThoughts();
  if (name === "history") renderHistory();
  if (name === "profile") syncProfileUI();
}

let toastTimer = null;

function toast(message, ms = 3400) {
  const el = $("#toast");
  el.textContent = message;
  el.classList.add("is-on");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove("is-on"), ms);
}

/* ---------------- profile ---------------- */

function displayName() {
  const raw = (state.profile.name || "").trim();
  if (!raw) return "";
  return raw.charAt(0).toUpperCase() + raw.slice(1);
}

function collectProfile() {
  $$(".js-name").forEach((input) => {
    if (input.value.trim()) state.profile.name = input.value.trim();
  });

  $$(".chips").forEach((group) => {
    const key = group.dataset.group;
    const on = Array.from(group.querySelectorAll(".chip.is-on")).map((c) => c.dataset.value);
    if (group.dataset.mode === "multi") {
      if (on.length) state.profile[key] = on;
    } else if (on.length) {
      state.profile[key] = on[0];
    }
  });
}

function restoreChips() {
  $$(".chips").forEach((group) => {
    const value = state.profile[group.dataset.group];
    if (!value) return;
    const set = new Set(Array.isArray(value) ? value : [value]);
    group.querySelectorAll(".chip").forEach((chip) => {
      chip.classList.toggle("is-on", set.has(chip.dataset.value));
    });
  });
}

function syncProfileUI() {
  $$(".js-name").forEach((input) => {
    if (input.value !== (state.profile.name || "")) input.value = state.profile.name || "";
  });
  restoreChips();
}

function greet() {
  const name = displayName();
  $("#home-greeting").textContent = name
    ? `Good evening, ${name}.`
    : "Good evening.";
}

function speakLang() {
  const lang = state.profile.language;
  if (!lang || lang === "hinglish") return "en-IN";
  return lang;
}

function persistProfile() {
  saveState(state);
}

/* ---------------- onboarding ---------------- */

function setStep(step) {
  state.step = step;
  $$(".onboard-step").forEach((el) => {
    el.classList.toggle("is-active", Number(el.dataset.step) === step);
  });
  $$("#onboard-dots i").forEach((dot, i) => dot.classList.toggle("on", i === step - 1));
  $("#btn-onboard-back").hidden = step === 1;
  $("#btn-onboard-next").textContent = step === 4 ? "Meet you inside" : "Continue";
  $(".screen--onboard").scrollTop = 0;
}

function finishOnboarding() {
  collectProfile();
  if (!state.profile.language) state.profile.language = "en-IN";
  state.profile.onboarded = true;
  persistProfile();
  restoreChips();
  setTab("home");
}

/* ---------------- home ---------------- */

function miniEmpty(text) {
  const el = document.createElement("div");
  el.className = "mini mini--empty";
  const p = document.createElement("p");
  p.textContent = text;
  el.appendChild(p);
  return el;
}

function miniRow(text, meta, onClick, preview) {
  const el = document.createElement("button");
  el.type = "button";
  el.className = "mini";

  const body = document.createElement("div");
  const p = document.createElement("p");
  p.textContent = text;
  body.appendChild(p);

  if (preview) {
    const small = document.createElement("small");
    small.textContent = preview;
    body.appendChild(small);
  }

  const span = document.createElement("span");
  span.textContent = meta;

  el.append(body, span);
  el.addEventListener("click", onClick);
  return el;
}

function renderHome() {
  greet();
}

/* ---------------- dates ---------------- */

function shortDate(iso) {
  try {
    return new Date(iso).toLocaleDateString("en-IN", { day: "numeric", month: "short" });
  } catch {
    return "";
  }
}

function formatDate(iso) {
  try {
    return new Date(iso).toLocaleString("en-IN", {
      day: "numeric",
      month: "short",
      hour: "numeric",
      minute: "2-digit",
    });
  } catch {
    return "";
  }
}

/* ---------------- thoughts ---------------- */

function pushThought(text) {
  state.thoughts.unshift({ id: Date.now(), text, date: new Date().toISOString() });
  persistProfile();
  renderThoughts();
  renderHome();
}

function renderThoughts() {
  const list = $("#thoughts-list");
  list.innerHTML = "";
  $("#thoughts-empty").hidden = state.thoughts.length > 0;

  state.thoughts.forEach((thought) => {
    const row = document.createElement("div");
    row.className = "thought";

    const body = document.createElement("div");
    const p = document.createElement("p");
    p.textContent = thought.text;
    const small = document.createElement("small");
    small.textContent = shortDate(thought.date);
    body.append(p, small);

    const del = document.createElement("button");
    del.type = "button";
    del.className = "thought-del";
    del.setAttribute("aria-label", "Delete thought");
    del.textContent = "✕";
    del.addEventListener("click", () => {
      state.thoughts = state.thoughts.filter((t) => t.id !== thought.id);
      persistProfile();
      renderThoughts();
      renderHome();
    });

    row.append(body, del);
    list.appendChild(row);
  });
}

function openThoughtSheet() {
  $("#sheet-thought").hidden = false;
  $("#thought-input").value = "";
  setTimeout(() => $("#thought-input").focus(), 120);
}

function closeThoughtSheet() {
  $("#sheet-thought").hidden = true;
}

function saveThought() {
  const value = $("#thought-input").value.trim();
  if (!value) {
    toast("Write something first, even a few words.");
    return;
  }
  pushThought(value);
  closeThoughtSheet();
  toast("Saved to your thoughts.");
}

/* ---------------- history ---------------- */

function renderHistory() {
  const list = $("#history-list");
  list.innerHTML = "";
  $("#history-empty").hidden = state.sessions.length > 0;

  state.sessions.forEach((session) => {
    const item = document.createElement("button");
    item.type = "button";
    item.className = "h-item";

    const title = document.createElement("strong");
    title.textContent = session.title || "A conversation";

    const when = document.createElement("span");
    when.textContent = formatDate(session.date);

    const preview = document.createElement("p");
    preview.textContent = (session.lines && session.lines[0]) || "";

    item.append(title, when, preview);
    item.addEventListener("click", () => openSaved(session));
    list.appendChild(item);
  });
}

function openSaved(session) {
  state.readingSaved = true;
  state.draft = { title: session.title, lines: session.lines, date: session.date };
  renderReflection(state.draft, true);
  show("s-reflection");
}

/* ---------------- conversation ---------------- */

function setStatus(text) {
  $("#live-status").textContent = text;
}

function addTurn(role, text) {
  const thread = $("#live-thread");
  const turn = document.createElement("div");
  turn.className = `turn turn--${role}`;

  const p = document.createElement("p");
  p.textContent = text;
  turn.appendChild(p);

  if (role === "ai") {
    const actions = document.createElement("div");
    actions.className = "turn-actions";

    const replay = document.createElement("button");
    replay.type = "button";
    replay.className = "turn-action";
    replay.textContent = "Replay";
    replay.addEventListener("click", () => {
      state.speaking = true;
      setStatus("Speaking…");
      $("#live-hint").textContent = "Tap the mic to interrupt.";
      speak(text, { lang: speakLang() }).then(() => {
        state.speaking = false;
        setStatus("I'm listening…");
        $("#live-hint").textContent = "Speak naturally. English, Hindi or Hinglish.";
      });
    });

    const stop = document.createElement("button");
    stop.type = "button";
    stop.className = "turn-action";
    stop.textContent = "Stop";
    stop.addEventListener("click", () => {
      stopSpeaking();
      state.speaking = false;
      setStatus("I'm listening…");
    });

    actions.append(replay, stop);
    turn.appendChild(actions);
  }

  thread.appendChild(turn);

  while (thread.children.length > 14) thread.removeChild(thread.firstChild);
  thread.scrollTop = thread.scrollHeight;
  return turn;
}

function startTimer() {
  state.liveSince = Date.now();
  state.lastSpeech = Date.now();
  state.hintLevel = 0;
  clearInterval(state.timerId);

  state.timerId = setInterval(() => {
    const elapsed = Math.floor((Date.now() - state.liveSince) / 1000);
    $("#live-timer").textContent =
      `${String(Math.floor(elapsed / 60)).padStart(2, "0")}:${String(elapsed % 60).padStart(2, "0")}`;

    if (!state.active) return;

    const quiet = Math.floor((Date.now() - state.lastSpeech) / 1000);
    if (quiet > 24 && state.hintLevel < 2) {
      state.hintLevel = 2;
      $("#live-hint").textContent = "No rush. End whenever you are ready.";
    } else if (quiet > 10 && state.hintLevel < 1) {
      state.hintLevel = 1;
      $("#live-hint").textContent = "Take your time. There's no rush.";
    }
  }, 1000);
}

function openingLine() {
  const name = displayName();
  const who = name ? `, ${name}` : "";
  return `I'm here${who}. Start wherever you like. Take it one piece at a time.`;
}

/* ----- wave ----- */

const WAVE_PATTERN = [
  0.30, 0.55, 0.80, 1.00, 0.70, 0.42, 0.88, 0.52, 0.28, 0.74, 0.95, 0.58,
  0.38, 0.78, 0.48, 0.92, 0.62, 0.34, 0.68, 0.44, 0.84, 0.54, 0.30, 0.60,
];

function startWave() {
  const bars = $$("#wave i");
  stopWave();

  state.stopMeter = startMeter((level) => {
    const amp = Math.max(0, Math.min(1, level * 2.4));
    bars.forEach((bar, i) => {
      const height = 4 + Math.round(WAVE_PATTERN[i % WAVE_PATTERN.length] * amp * 56);
      bar.style.height = `${height}px`;
    });
  });
}

function stopWave() {
  if (state.stopMeter) {
    state.stopMeter();
    state.stopMeter = null;
  }
  $$("#wave i").forEach((bar) => {
    bar.style.height = "";
  });
  $("#orb").classList.remove("is-live");
}

/* ----- voice ----- */

function voiceUnavailable(message) {
  state.wantListen = false;
  setStatus("Type instead");
  $("#text-fallback").hidden = false;
  $("#btn-retry-voice").hidden = false;
  $("#live-hint").textContent = "Voice is unavailable right now. You can type instead.";
  $("#orb").classList.remove("is-live");
  toast(message, 5200);
}

let micGranted = false;

async function ensureMic() {
  if (micGranted) return true;
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) return true;

  try {
    const status = await navigator.permissions.query({ name: "microphone" });
    if (status.state === "denied") {
      voiceUnavailable("Microphone is blocked. Allow it in the address bar, or type instead.");
      return false;
    }
  } catch {
    /* permissions API unavailable */
  }

  try {
    const pending = navigator.mediaDevices.getUserMedia({ audio: true });
    const stream = await Promise.race([
      pending,
      new Promise((_, reject) => setTimeout(() => reject(new Error("mic-timeout")), 5000)),
    ]);
    stream.getTracks().forEach((track) => track.stop());
    micGranted = true;
    return true;
  } catch (error) {
    if (error && error.message === "mic-timeout") return true;
    voiceUnavailable(
      error && error.name === "NotAllowedError"
        ? "Microphone is blocked. Allow it in the address bar, or type instead."
        : "No microphone found. You can type instead."
    );
    return false;
  }
}

function handleSpeechError(error) {
  if (error === "no-speech" || error === "aborted") return;

  if (error === "not-allowed" || error === "service-not-allowed") {
    voiceUnavailable("Microphone is blocked. Allow it in the address bar, or type instead.");
    return;
  }
  if (error === "audio-capture" || error === "network") {
    voiceUnavailable("No microphone reachable. You can type instead.");
    return;
  }
  toast("Voice hiccup. Tap the mic to try again.");
}

function handleSpeechEnd() {
  $("#orb").classList.remove("is-live");
  if (!state.active || !state.wantListen) return;
  setTimeout(() => {
    if (state.active && state.wantListen && state.recognizer) state.recognizer.start();
  }, 400);
}

async function beginListening() {
  setStatus("I'm listening…");
  $("#live-hint").textContent = "Speak naturally. English, Hindi or Hinglish.";
  state.lastSpeech = Date.now();
  state.hintLevel = 0;

  if (!speechSupported) {
    $("#text-fallback").hidden = false;
    setStatus("Type instead");
    return;
  }

  const ready = await ensureMic();
  if (!ready || !state.active) return;

  state.wantListen = true;

  if (!state.recognizer) {
    state.recognizer = createRecognizer({
      lang: speakLang(),
      onUtterance: (text) => {
        state.lastSpeech = Date.now();
        sendToAI(text);
      },
      onInterim: (text) => {
        state.lastSpeech = Date.now();
        $("#live-interim").textContent = text;
      },
      onError: handleSpeechError,
      onEnd: handleSpeechEnd,
    });
  }

  if (state.recognizer) {
    state.recognizer.setLang(speakLang());
    state.recognizer.start();
  }

  $("#orb").classList.add("is-live");
  $("#btn-live-mic").classList.remove("is-paused");
  startWave();
}

async function sendToAI(text) {
  const clean = (text || "").trim();
  if (!clean) return;

  state.wantListen = false;
  $("#live-interim").textContent = "";
  $("#btn-retry-voice").hidden = true;
  if (state.recognizer) state.recognizer.abort();

  addTurn("user", clean);
  state.history.push({ role: "user", content: clean });

  setStatus("Thinking…");
  $("#orb").classList.remove("is-live");
  stopWave();

  let data;
  try {
    data = await api.respond({
      text: clean,
      profile: state.profile,
      history: state.history.slice(0, -1),
      turn: state.turn,
    });
  } catch {
    data = { reply: "I lost the connection for a second. Say that once more?", end: false };
  }

  state.turn += 1;
  addTurn("ai", data.reply);
  state.history.push({ role: "assistant", content: data.reply });

  if (data.end) {
    endConversation();
    return;
  }

  if (!state.muted) {
    state.speaking = true;
    setStatus("Speaking…");
    $("#live-hint").textContent = "Tap the mic to interrupt.";
    await speak(data.reply, { lang: speakLang() });
    state.speaking = false;
    $("#live-hint").textContent = "Speak naturally. English, Hindi or Hinglish.";
  }

  if (state.active) beginListening();
}

function startConversation() {
  state.history = [];
  state.turn = 0;
  state.active = true;
  state.readingSaved = false;
  state.speaking = false;
  $("#live-thread").innerHTML = "";
  $("#live-interim").textContent = "";
  $("#text-fallback").hidden = speechSupported;
  $("#btn-retry-voice").hidden = true;

  show("s-live");
  startTimer();
  setStatus("I'm listening…");
  addTurn("ai", openingLine());
  beginListening();
}

async function endConversation() {
  if (!state.active) return;

  state.active = false;
  state.wantListen = false;
  state.speaking = false;
  if (state.recognizer) state.recognizer.abort();
  stopSpeaking();
  stopWave();
  clearInterval(state.timerId);
  setStatus("Reflecting…");

  let data;
  try {
    data = await api.reflect({ profile: state.profile, history: state.history });
  } catch {
    data = {
      title: "A conversation",
      lines: [
        "You showed up and said something out loud.",
        "That counts, even if it felt small.",
        "Nothing here was judged.",
      ],
    };
  }

  state.draft = data;
  state.readingSaved = false;
  renderReflection(data, false);
  show("s-reflection");
}

/* ---------------- reflection ---------------- */

function renderReflection(data, readOnly) {
  $("#reflect-title").textContent = readOnly
    ? data.title || "A conversation"
    : "Thank you for sharing that with me.";
  $("#reflect-sub").textContent = readOnly
    ? formatDate(data.date || new Date().toISOString())
    : "Sometimes saying something out loud is a good place to begin.";

  const list = $("#reflect-lines");
  list.innerHTML = "";
  (data.lines || []).forEach((line) => {
    const li = document.createElement("li");
    li.textContent = line;
    list.appendChild(li);
  });

  $("#btn-reflect-save").textContent = readOnly ? "Close" : "Save this reflection";
  $("#btn-reflect-later").hidden = readOnly;
  $("#btn-reflect-discard").hidden = readOnly;
}

function persistSession() {
  if (!state.draft) return;
  state.sessions.unshift({
    id: Date.now(),
    title: state.draft.title,
    lines: state.draft.lines,
    date: new Date().toISOString(),
  });
  persistProfile();
  state.draft = null;
}

function onReflectSave() {
  if (state.readingSaved) {
    goHome();
    return;
  }
  persistSession();
  toast("Saved. It will be here when you need it.");
  goHome();
}

function onReflectLater() {
  if (state.readingSaved) return;
  const title = (state.draft && state.draft.title) || "today's conversation";
  persistSession();
  pushThought(`Follow up on: ${title}`);
  toast("Saved, and added to your thoughts.");
  setTab("thoughts");
}

function onReflectDiscard() {
  state.draft = null;
  goHome();
}

function goHome() {
  state.active = false;
  state.wantListen = false;
  if (state.recognizer) state.recognizer.abort();
  stopSpeaking();
  stopWave();
  clearInterval(state.timerId);
  setTab("home");
}

/* ---------------- mute ---------------- */

function setMutedUI() {
  const button = $("#btn-mute");
  button.setAttribute("aria-pressed", state.muted ? "true" : "false");
  button.title = state.muted ? "Unmute the voice" : "Mute the voice";
}

function toggleMute() {
  state.muted = !state.muted;
  if (state.muted) {
    stopSpeaking();
    state.speaking = false;
  }
  setMutedUI();
}

/* ---------------- install ---------------- */

let deferredInstall = null;

window.addEventListener("beforeinstallprompt", (event) => {
  event.preventDefault();
  deferredInstall = event;
});

async function installApp() {
  if (deferredInstall) {
    deferredInstall.prompt();
    deferredInstall = null;
    return;
  }
  toast("Open your browser menu and choose 'Add to Home screen' or 'Install app'.", 5200);
}

/* ---------------- delete ---------------- */

function deleteEverything() {
  const ok = window.confirm(
    "Delete every conversation, thought and preference stored in this browser? This cannot be undone."
  );
  if (!ok) return;
  clearState();
  window.location.reload();
}

/* ---------------- wiring ---------------- */

function startDictate(button, target, append) {
  if (state.quickRecognizer) {
    state.quickRecognizer();
    state.quickRecognizer = null;
    button.classList.remove("is-on");
    return;
  }

  button.classList.add("is-on");
  toast("Listening… say it out loud.", 2200);

  state.quickRecognizer = dictate({
    lang: speakLang(),
    onResult(text) {
      button.classList.remove("is-on");
      state.quickRecognizer = null;
      const clean = (text || "").trim();
      if (!clean) return;
      target.value = append && target.value.trim()
        ? `${target.value.trim()} ${clean}`
        : clean;
      target.dispatchEvent(new Event("input", { bubbles: true }));
    },
    onError(error) {
      button.classList.remove("is-on");
      state.quickRecognizer = null;
      if (error !== "no-speech" && error !== "aborted" && error !== "unsupported") {
        toast("Couldn't catch that. You can type it instead.");
      }
    },
  });
}

function wire() {
  $("#btn-start").addEventListener("click", () => {
    setStep(1);
    show("s-onboard");
  });

  $("#btn-onboard-next").addEventListener("click", () => {
    if (state.step === 4) {
      finishOnboarding();
      return;
    }
    collectProfile();
    setStep(state.step + 1);
  });

  $("#btn-onboard-back").addEventListener("click", () => setStep(Math.max(1, state.step - 1)));
  $("#btn-onboard-skip").addEventListener("click", finishOnboarding);
  $("#btn-onboard-voice").addEventListener("click", () => {
    startDictate($("#btn-onboard-voice"), $("#in-name"), false);
  });
  $("#btn-thought-voice").addEventListener("click", () => {
    startDictate($("#btn-thought-voice"), $("#thought-input"), true);
  });

  $$(".js-name").forEach((input) => {
    input.addEventListener("input", () => {
      state.profile.name = input.value.trim();
      $$(".js-name").forEach((other) => {
        if (other !== input) other.value = input.value;
      });
      if (state.profile.onboarded) {
        persistProfile();
        greet();
      }
    });
  });

  $$(".chips").forEach((group) => {
    group.addEventListener("click", (event) => {
      const chip = event.target.closest(".chip");
      if (!chip) return;

      if (group.dataset.mode === "multi") {
        chip.classList.toggle("is-on");
      } else {
        group.querySelectorAll(".chip").forEach((other) => {
          if (other !== chip) other.classList.remove("is-on");
        });
        chip.classList.toggle("is-on");
      }

      const key = group.dataset.group;
      if (!group.querySelector(".chip.is-on")) {
        state.profile[key] = group.dataset.mode === "multi" ? [] : "";
      }
      collectProfile();
      restoreChips();

      if (state.profile.onboarded) persistProfile();
    });
  });

  $("#btn-mic").addEventListener("click", startConversation);
  $("#btn-new-thought").addEventListener("click", openThoughtSheet);

  $$(".nav-item, .tertiary-link").forEach((btn) => {
    btn.addEventListener("click", () => setTab(btn.dataset.tab));
  });

  $("#btn-live-mic").addEventListener("click", () => {
    if (state.speaking) {
      stopSpeaking();
      state.speaking = false;
      beginListening();
      return;
    }
    if (state.wantListen) {
      state.wantListen = false;
      if (state.recognizer) state.recognizer.abort();
      stopWave();
      $("#btn-live-mic").classList.add("is-paused");
      setStatus("Paused");
      $("#live-hint").textContent = "Paused. Tap the mic when you are ready.";
    } else {
      beginListening();
    }
  });

  $("#btn-mute").addEventListener("click", toggleMute);
  $("#btn-end").addEventListener("click", endConversation);
  $("#btn-retry-voice").addEventListener("click", () => {
    $("#btn-retry-voice").hidden = true;
    beginListening();
  });

  $("#text-form").addEventListener("submit", (event) => {
    event.preventDefault();
    const input = $("#in-text");
    const value = input.value.trim();
    if (!value) return;
    input.value = "";
    sendToAI(value);
  });

  $("#btn-reflect-save").addEventListener("click", onReflectSave);
  $("#btn-reflect-later").addEventListener("click", onReflectLater);
  $("#btn-reflect-discard").addEventListener("click", onReflectDiscard);
  $("#btn-reflect-close").addEventListener("click", goHome);

  $("#sheet-backdrop").addEventListener("click", closeThoughtSheet);
  $("#btn-thought-cancel").addEventListener("click", closeThoughtSheet);
  $("#btn-thought-save").addEventListener("click", saveThought);

  $("#btn-install").addEventListener("click", installApp);
  $("#btn-delete-data").addEventListener("click", deleteEverything);
}

/* ---------------- boot ---------------- */

function init() {
  wire();
  restoreChips();
  setMutedUI();

  if ("serviceWorker" in navigator && window.isSecureContext) {
    navigator.serviceWorker.register("/sw.js?v=3").catch(() => {});
  }

  if (state.profile.onboarded) {
    setTab("home");
  } else {
    show("s-welcome");
  }

  if (!speechSupported) {
    $("#live-hint").textContent = "This browser cannot listen. Type instead.";
  }
}

init();
