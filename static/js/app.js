import {
  loadState,
  saveState,
  clearState,
  loadLock,
  saveLock,
  clearLock,
} from "./store.js?v=40";
import * as api from "./api.js?v=40";
import { localRespond, localReflect, topicOf } from "./fallback.js?v=40";
import {
  speechSupported,
  createRecognizer,
  speak,
  stopSpeaking,
  startMeter,
  dictate,
  voiceName,
  primeSpeech,
  isMobile,
} from "./voice.js?v=40";

const $ = (sel) => document.querySelector(sel);
const $$ = (sel) => Array.from(document.querySelectorAll(sel));

const saved = loadState();

const state = {
  profile: { ...saved.profile },
  sessions: Array.isArray(saved.sessions) ? saved.sessions : [],
  thoughts: Array.isArray(saved.thoughts) ? saved.thoughts : [],
  thoughtFilter: "All",
  filtersExpanded: false,
  history: [],
  turn: 0,
  step: 1,
  muted: false,
  active: false,
  speaking: false,
  wantListen: false,
  readingSaved: false,
  resumeSessionId: null,
  timerId: null,
  liveSince: 0,
  lastSpeech: 0,
  hintLevel: 0,
  startNudge: 0,
  followupLevel: 0,
  followupShown: [],
  safetyHold: false,
  safetySeen: false,
  listenHold: false,
  hasSpoken: false,
  draft: null,
  recognizer: null,
  stopMeter: null,
  quickRecognizer: null,
  lock: loadLock(),
  lockMode: "set",
  locked: false,
  // Conversation lifecycle. The server is stateless; this state travels with
  // each request and is never written to storage.
  phase: "idle",
  conversation: null,
  caseChoices: [],
  mapTopics: [],
  mapMode: "inventory",
  topicLabels: {},
  responding: false,
  replyToken: 0,
  silenceStage: 0,
  lastSentText: "",
  lastSentAt: 0,
  requestController: null,
};

// A companion voice, not a stranger's default. Male unless they choose otherwise.
if (!state.profile.voice) state.profile.voice = "male";

const TABS = {
  home: "s-home",
  thoughts: "s-thoughts",
  history: "s-history",
  profile: "s-profile",
};

const PHASES = {
  IDLE: "idle",
  READY: "ready",
  LISTENING: "listening",
  PROCESSING: "processing",
  RESPONDING: "responding",
  TOPIC_SELECTION: "topic_selection",
  EXPLORATION: "exploration",
  SILENCE_NUDGE: "silence_nudge",
  CLOSING: "closing",
  REFLECTION: "reflection",
  COMPLETED: "completed",
  ERROR: "error",
};

function setPhase(phase) {
  state.phase = phase;
  document.body.dataset.phase = phase;
}

/* ---------------- shell ---------------- */

function show(screenId) {
  $$(".screen").forEach((el) => el.classList.toggle("is-active", el.id === screenId));
  document.body.dataset.screen = screenId;

  // Every screen opens at its own beginning; never inherit the previous scroll.
  const active = document.getElementById(screenId);
  if (active) active.scrollTop = 0;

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
  // Only read the screen the person is actually looking at. Onboarding and
  // Profile both hold copies of the same chip groups; stale hidden chips must
  // never overwrite a fresh choice.
  $$(".js-name").forEach((input) => {
    if (!input.closest(".screen.is-active")) return;
    if (input.value.trim()) state.profile.name = input.value.trim();
  });

  $$(".chips").forEach((group) => {
    if (!group.closest(".screen.is-active")) return;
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

/** If a reply is written in Devanagari, speak Hindi even if the profile says
 * English. Language can change mid-conversation; the voice should follow. */
function langForText(text) {
  if (/[\u0900-\u097F]/.test(text || "")) return "hi-IN";
  return speakLang();
}

function voiceGender() {
  return state.profile.voice === "female" ? "female" : "male";
}

const VOICE_SAMPLES = {
  "hi-IN": "नमस्ते। मैं यहाँ हूँ। जब आप तैयार हों, धीरे-धीरे बताइए।",
  default: "Hi. I'm here. Whenever you're ready, take your time.",
};

function voiceSample() {
  return VOICE_SAMPLES[speakLang()] || VOICE_SAMPLES.default;
}

function previewVoice() {
  updateVoiceNotes();
  speak(voiceSample(), { lang: speakLang(), gender: voiceGender() });
}

function updateVoiceNotes() {
  const label = voiceName(speakLang(), voiceGender());
  $$(".voice-note").forEach((el) => {
    el.textContent = `Your companion: ${label}`;
  });
}

function persistProfile() {
  saveState(state);
}

/* ---------------- app lock ---------------- */

async function hashPin(pin) {
  const value = `unheard:${pin}`;
  if (window.crypto && crypto.subtle) {
    try {
      const digest = await crypto.subtle.digest(
        "SHA-256",
        new TextEncoder().encode(value)
      );
      return Array.from(new Uint8Array(digest))
        .map((byte) => byte.toString(16).padStart(2, "0"))
        .join("");
    } catch {
      /* fall through to the local fallback */
    }
  }
  return btoa(value);
}

function syncLockUI() {
  const on = Boolean(state.lock.enabled);
  $("#lock-status").textContent = on
    ? "App lock is on. You'll need your PIN each time you open The Unheard."
    : "App lock is off. Add a 4-digit PIN to keep this space private.";
  $("#btn-lock-toggle").textContent = on ? "Turn off app lock" : "Turn on app lock";
  $("#btn-lock-change").hidden = !on;
  $("#btn-lock-now").hidden = !on;
}

function stopLiveWork() {
  state.active = false;
  state.wantListen = false;
  state.speaking = false;
  state.responding = false;
  state.replyToken += 1;
  if (state.requestController) {
    try { state.requestController.abort(); } catch { /* ignore */ }
    state.requestController = null;
  }
  if (state.recognizer) state.recognizer.abort();
  stopSpeaking();
  stopWave();
  hideNudges();
  hideTopicMap();
  clearInterval(state.timerId);
  setPhase(PHASES.IDLE);
}

function showLock() {
  state.locked = true;
  $("#lock-error").hidden = true;
  $("#lock-unlock-pin").value = "";
  show("s-lock");
  setTimeout(() => $("#lock-unlock-pin").focus(), 60);
}

async function unlockApp(event) {
  if (event) event.preventDefault();
  const input = $("#lock-unlock-pin");
  const error = $("#lock-error");
  const pin = input.value.trim();

  if (!/^\d{4}$/.test(pin)) {
    error.textContent = "Enter the 4-digit PIN.";
    error.hidden = false;
    return;
  }

  if ((await hashPin(pin)) !== state.lock.hash) {
    error.textContent = "That PIN doesn't match. Try again.";
    error.hidden = false;
    input.value = "";
    input.focus();
    return;
  }

  state.locked = false;
  error.hidden = true;
  if (state.profile.onboarded) setTab("home");
  else show("s-welcome");
}

function openLockSheet(mode) {
  state.lockMode = mode;
  const setting = mode !== "off";
  $("#lock-sheet-title").textContent =
    mode === "off" ? "Turn off app lock" : mode === "change" ? "Change your PIN" : "Set an app lock";
  $("#lock-sheet-copy").textContent =
    mode === "off"
      ? "Enter your current PIN to remove the lock."
      : "Choose a 4-digit PIN. You'll need it each time you open The Unheard.";
  $("#lock-pin").placeholder = setting ? "New 4-digit PIN" : "Current PIN";
  $("#lock-pin").setAttribute("aria-label", setting ? "New 4-digit PIN" : "Current PIN");
  $("#lock-pin").value = "";
  $("#lock-pin-confirm").value = "";
  $("#lock-pin-confirm").hidden = !setting;
  $("#lock-sheet-error").hidden = true;
  $("#btn-lock-save").textContent = mode === "off" ? "Turn off" : "Save PIN";
  $("#sheet-lock").hidden = false;
  setTimeout(() => $("#lock-pin").focus(), 60);
}

function closeLockSheet() {
  $("#sheet-lock").hidden = true;
}

async function saveLockPin() {
  const pin = $("#lock-pin").value.trim();
  const confirmPin = $("#lock-pin-confirm").value.trim();
  const error = $("#lock-sheet-error");

  if (!/^\d{4}$/.test(pin)) {
    error.textContent = "Use exactly 4 digits.";
    error.hidden = false;
    return;
  }

  if (state.lockMode === "off") {
    if ((await hashPin(pin)) !== state.lock.hash) {
      error.textContent = "That PIN doesn't match.";
      error.hidden = false;
      return;
    }
    state.lock = { enabled: false, hash: "" };
    saveLock(state.lock);
    syncLockUI();
    closeLockSheet();
    toast("App lock turned off.");
    return;
  }

  if (pin !== confirmPin) {
    error.textContent = "The two PINs don't match.";
    error.hidden = false;
    return;
  }

  state.lock = { enabled: true, hash: await hashPin(pin) };
  saveLock(state.lock);
  syncLockUI();
  closeLockSheet();
  toast(state.lockMode === "change" ? "PIN updated." : "App lock is on.");
}

// Re-lock when the app has been out of view for a while.
let hiddenAt = 0;
document.addEventListener("visibilitychange", () => {
  if (document.hidden) {
    hiddenAt = Date.now();
    return;
  }
  const away = hiddenAt ? Date.now() - hiddenAt : 0;
  if (state.lock.enabled && away > 60000 && !state.locked) {
    stopLiveWork();
    showLock();
  }
  // Returning is not a pause to nudge. Let the quiet time start again.
  if (state.active && away > 30000) {
    state.lastSpeech = Date.now();
    state.hintLevel = 0;
    $("#btn-end-gentle").hidden = true;
  }
  hiddenAt = 0;
});

/* ---------------- onboarding ---------------- */

function setStep(step) {
  state.step = step;
  $$(".onboard-step").forEach((el) => {
    el.classList.toggle("is-active", Number(el.dataset.step) === step);
  });
  $$("#onboard-dots i").forEach((dot, i) => dot.classList.toggle("on", i < step));
  $("#btn-onboard-back").hidden = step === 1;
  $("#btn-onboard-next").textContent = step === 4 ? "Meet you inside" : "Continue";
  $(".screen--onboard").scrollTop = 0;
}

function finishOnboarding() {
  collectProfile();
  if (!state.profile.language) state.profile.language = "en-IN";
  if (!state.profile.voice) state.profile.voice = "male";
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

// Lightweight, on-device labelling for notes. Only the three strongest tags are
// kept on a card; every other category stays reachable from the filter row.
const THOUGHT_TAGS = [
  { tag: "Work", test: /\b(work|office|job|boss|manager|colleague|deadline|client|career|meeting|project|salary|promotion|appraisal|startup|business)\b/i },
  { tag: "Family", test: /\b(family|mother|mom|father|dad|parents|brother|sister|in-laws)\b/i },
  { tag: "Fatherhood", test: /\b(my kid|my son|my daughter|my child|parenting|as a father|being a dad)\b/i },
  { tag: "Relationships", test: /\b(wife|husband|spouse|partner|marriage|girlfriend|boyfriend|relationship|divorce)\b/i },
  { tag: "Money", test: /\b(money|loan|emi|debt|rent|financial|savings|expenses|broke|salary)\b/i },
  { tag: "Health", test: /\b(health|sleep|insomnia|tired|exhausted|body|pain|sick|doctor|anxiety|anxious|stress|stressed|panic)\b/i },
  { tag: "Self-worth", test: /\b(failure|worthless|not good enough|hate myself|burden|imposter|confidence|useless|loser)\b/i },
  { tag: "Loneliness", test: /\b(alone|lonely|loneliness|nobody|no one|isolated|unseen|empty)\b/i },
  { tag: "Anger", test: /\b(angry|anger|frustrated|irritated|rage|fight|snap|snapped|snapping)\b/i },
  { tag: "Friendship", test: /\b(friend|friends|friendship|buddy|yaar|dost)\b/i },
  { tag: "Studies", test: /\b(exam|exams|college|study|studies|marks|semester|course)\b/i },
  { tag: "Gratitude", test: /\b(grateful|thankful|gratitude|happy|proud|glad|blessed)\b/i },
  { tag: "Hope", test: /\b(hope|hopeful|better|healing|try again|forward|future)\b/i },
  { tag: "Reflection", test: /\b(realise|realize|realised|realized|understand|learn|notice|thinking|thought|wonder)\b/i },
  { tag: "Today", test: /\b(today|tonight|this morning|right now|lately)\b/i },
];

function thoughtTags(text) {
  const matches = THOUGHT_TAGS.filter((rule) => rule.test.test(text)).map((rule) => rule.tag);
  return Array.from(new Set(matches)).slice(0, 3);
}

function pushThought(text) {
  state.thoughts.unshift({ id: Date.now(), text, date: new Date().toISOString() });
  persistProfile();
  renderThoughts();
  renderHome();
}

function renderThoughtFilters() {
  const wrap = $("#thought-filters");
  if (!wrap) return;

  if (!state.thoughts.length) {
    wrap.hidden = true;
    wrap.innerHTML = "";
    return;
  }

  const counts = new Map();
  state.thoughts.forEach((thought) => {
    thoughtTags(thought.text).forEach((tag) => {
      counts.set(tag, (counts.get(tag) || 0) + 1);
    });
  });

  if (state.thoughtFilter !== "All" && !counts.has(state.thoughtFilter)) {
    state.thoughtFilter = "All";
  }

  wrap.hidden = false;
  wrap.innerHTML = "";

  const entries = [["All", state.thoughts.length], ...Array.from(counts.entries()).sort((a, b) => b[1] - a[1])];
  const limit = 6;
  const needsToggle = entries.length > limit;
  const selectedIndex = entries.findIndex(([tag]) => tag === state.thoughtFilter);

  // Keep the active filter visible; otherwise the row stays short and calm.
  if (needsToggle && !state.filtersExpanded && selectedIndex >= limit) {
    state.filtersExpanded = true;
  }
  const shown = needsToggle && !state.filtersExpanded ? entries.slice(0, limit) : entries;

  const addFilter = (tag, count) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "thought-filter";
    btn.classList.toggle("is-on", state.thoughtFilter === tag);
    btn.setAttribute("aria-pressed", String(state.thoughtFilter === tag));
    btn.append(document.createTextNode(tag));
    const n = document.createElement("span");
    n.textContent = count;
    btn.appendChild(n);
    btn.addEventListener("click", () => {
      state.thoughtFilter = tag;
      renderThoughts();
    });
    wrap.appendChild(btn);
  };

  shown.forEach(([tag, count]) => addFilter(tag, count));

  if (needsToggle) {
    const more = document.createElement("button");
    more.type = "button";
    more.className = "thought-filter thought-filter--more";
    more.setAttribute("aria-expanded", String(state.filtersExpanded));
    more.textContent = state.filtersExpanded ? "Less" : `+${entries.length - limit} more`;
    more.addEventListener("click", () => {
      state.filtersExpanded = !state.filtersExpanded;
      renderThoughts();
    });
    wrap.appendChild(more);
  }
}

function tagChip(tag) {
  const chip = document.createElement("button");
  chip.type = "button";
  chip.className = "thought-tag";
  chip.textContent = tag;
  chip.title = `Show ${tag} notes`;
  chip.addEventListener("click", () => {
    state.thoughtFilter = tag;
    renderThoughts();
  });
  return chip;
}

function renderThoughts() {
  const list = $("#thoughts-list");
  list.innerHTML = "";
  renderThoughtFilters();

  const visible = state.thoughtFilter === "All"
    ? state.thoughts
    : state.thoughts.filter((thought) => thoughtTags(thought.text).includes(state.thoughtFilter));

  $("#thoughts-empty").hidden = visible.length > 0;
  const emptyTitle = $("#thoughts-empty-title");
  if (emptyTitle) {
    emptyTitle.textContent = state.thoughtFilter === "All"
      ? "No thoughts here yet."
      : `No notes tagged ${state.thoughtFilter} yet.`;
  }

  visible.forEach((thought) => {
    const row = document.createElement("div");
    row.className = "thought";

    const body = document.createElement("div");
    const p = document.createElement("p");
    p.textContent = thought.text;

    const meta = document.createElement("div");
    meta.className = "thought-meta";
    const small = document.createElement("small");
    small.textContent = shortDate(thought.date);
    meta.appendChild(small);

    const tags = thoughtTags(thought.text);
    if (tags.length) {
      const tagWrap = document.createElement("div");
      tagWrap.className = "thought-tags";

      const shown = tags.slice(0, 2);
      const extra = tags.slice(2);
      shown.forEach((tag) => tagWrap.appendChild(tagChip(tag)));

      if (extra.length) {
        extra.forEach((tag) => {
          const chip = tagChip(tag);
          chip.hidden = true;
          tagWrap.appendChild(chip);
        });
        const more = document.createElement("button");
        more.type = "button";
        more.className = "thought-tag thought-tag--more";
        more.textContent = `+${extra.length}`;
        more.setAttribute("aria-label", `Show ${extra.length} more tags`);
        more.addEventListener("click", () => {
          extra.forEach((tag) => {
            const chip = tagWrap.querySelector(`.thought-tag[title="Show ${tag} notes"]`);
            if (chip) chip.hidden = false;
          });
          more.remove();
        });
        tagWrap.appendChild(more);
      }

      meta.appendChild(tagWrap);
    }

    body.append(p, meta);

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
    const row = document.createElement("div");
    row.className = "h-row";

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

    const del = document.createElement("button");
    del.type = "button";
    del.className = "thought-del h-del";
    del.setAttribute("aria-label", "Delete this saved conversation");
    del.title = "Delete this conversation";
    del.textContent = "✕";
    del.addEventListener("click", () => deleteSession(session));

    row.append(item, del);
    list.appendChild(row);
  });
}

function deleteSession(session) {
  const title = session.title || "this conversation";
  if (!window.confirm(`Delete "${title}"? This cannot be undone.`)) return;
  state.sessions = state.sessions.filter((item) => item !== session);
  persistProfile();
  renderHistory();
  toast("Conversation deleted.");
}

function openSaved(session) {
  state.readingSaved = true;
  state.draft = { ...session };
  renderReflection(state.draft, true);
  show("s-reflection");
}

function resumeConversationState(resume) {
  if (!resume || typeof resume !== "object") return null;
  const active = typeof resume.active_topic === "string" ? resume.active_topic : "";
  const pending = Array.isArray(resume.pending_topics)
    ? resume.pending_topics.filter(Boolean).slice(0, 6)
    : [];
  if (!active && !pending.length) return null;
  return {
    phase: "exploration",
    active_topic: active,
    pending_topics: pending,
    explored_topics: Array.isArray(resume.explored_topics)
      ? resume.explored_topics.filter(Boolean).slice(0, 8)
      : [],
    depth: Math.min(Number(resume.depth) || 0, 2),
    why_count: 0,
    drill: false,
    drill_case: "",
    close_offered: false,
    emotion: typeof resume.emotion === "string" ? resume.emotion : "",
    clarify: false,
    followup: true,
    pause_offered: false,
    escalations: 0,
  };
}

function continuationOpener(saved) {
  const resume = saved && saved.resume ? saved.resume : {};
  const focus = resume.active_label
    || (resume.active_topic ? topicLabelFor(resume.active_topic) : "");
  if (focus) {
    return `We can pick up where we left off. ${displayLabel(focus)} was still on your mind last time. What has changed since then?`;
  }
  return "We can pick up where we left off. What has stayed with you since then?";
}

function continueSavedConversation() {
  const saved = state.draft;
  if (!saved) return;
  const resume = saved.resume || null;
  startConversation();
  state.resumeSessionId = saved.id ?? null;
  if (resume && resume.topic_labels) {
    state.topicLabels = { ...state.topicLabels, ...resume.topic_labels };
  }
  state.conversation = resumeConversationState(resume);
  state.history = [];
  state.turn = 0;
  state.hasSpoken = false;
  $("#live-thread").innerHTML = "";
  const opener = continuationOpener(saved);
  addTurn("ai", opener);
  state.history.push({ role: "assistant", content: opener });
  $("#live-hint").textContent = "Picking up where we left off.";
  toast("Continuing your saved conversation.");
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
    replay.addEventListener("click", async () => {
      // A tap is the one moment iOS always allows audio to start.
      primeSpeech();
      if (state.recognizer) state.recognizer.abort();
      state.wantListen = false;
      stopWave();
      state.speaking = true;
      setStatus("Speaking…");
      $("#live-hint").textContent = "Tap the mic to interrupt.";
      let spoke = false;
      try {
        spoke = await speak(text, { lang: langForText(text), gender: voiceGender() });
      } finally {
        state.speaking = false;
      }
      if (!spoke) {
        toast("I couldn't play the voice. Check your volume and silent mode.", 5200);
        setStatus("Paused");
        $("#live-hint").textContent = "Tap the mic when you're ready.";
        return;
      }
      if (state.active) {
        setStatus("I'm listening…");
        $("#live-hint").textContent = "Speak naturally. English, Hindi or Hinglish.";
        beginListening();
      }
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

/* ----- topic map (review, order, choose) ----- */

function displayLabel(text) {
  const clean = String(text || "").trim();
  return clean ? clean[0].toUpperCase() + clean.slice(1) : clean;
}

function topicLabelFor(key) {
  if (state.topicLabels[key]) return displayLabel(state.topicLabels[key]);
  const found = state.mapTopics.find((item) => item.key === key);
  return found ? displayLabel(found.label) : displayLabel(key);
}

function hideTopicMap() {
  const panel = $("#topic-map");
  if (!panel) return;
  panel.hidden = true;
  $("#topic-map-list").innerHTML = "";
  state.mapTopics = [];
}

/** A quiet way back to subjects that were mentioned but parked. */
function updateParkedButton() {
  const button = $("#btn-parked");
  if (!button) return;
  const pending = state.conversation && Array.isArray(state.conversation.pending_topics)
    ? state.conversation.pending_topics.filter((key) => key && key !== "general")
    : [];
  button.hidden =
    pending.length === 0 ||
    state.phase === PHASES.TOPIC_SELECTION ||
    !$("#topic-map").hidden;
}

function openParkedTopics() {
  const pending = state.conversation && Array.isArray(state.conversation.pending_topics)
    ? state.conversation.pending_topics
    : [];
  const rows = pending
    .filter((key) => key && key !== "general")
    .map((key) => ({ key, label: topicLabelFor(key) }));
  if (!rows.length) return;
  renderTopicMap(rows, "parked");
}

function renderTopicMap(topics, mode = "inventory") {
  const panel = $("#topic-map");
  const list = $("#topic-map-list");
  if (!panel || !list) return;

  const seen = new Set();
  const rows = [];
  (topics || []).forEach((item) => {
    const key = item && item.key;
    if (!key || key === "general" || seen.has(key)) return;
    seen.add(key);
    rows.push({ key, label: displayLabel(item.label || topicLabelFor(key)) });
  });
  if (!rows.length || (rows.length < 2 && mode !== "parked")) {
    hideTopicMap();
    return;
  }

  state.mapMode = mode;
  state.mapTopics = rows;
  $(".topic-map-title").textContent =
    mode === "parked" ? "Still here" : "A few things on your mind";
  $(".topic-map-sub").textContent = mode === "parked"
    ? "You mentioned these earlier. We can go to one, or stay where we are."
    : "Put them in the order you want. We don't have to open them all.";
  list.innerHTML = "";
  rows.forEach((row, index) => {
    const li = document.createElement("li");
    li.className = "topic-row";

    const name = document.createElement("span");
    name.className = "topic-name";
    name.textContent = row.label;

    const actions = document.createElement("div");
    actions.className = "topic-actions";

    const up = document.createElement("button");
    up.type = "button";
    up.className = "topic-move";
    up.textContent = "↑";
    up.setAttribute("aria-label", `Move ${row.label} up`);
    up.disabled = index === 0;
    up.addEventListener("click", () => moveTopic(index, -1));

    const down = document.createElement("button");
    down.type = "button";
    down.className = "topic-move";
    down.textContent = "↓";
    down.setAttribute("aria-label", `Move ${row.label} down`);
    down.disabled = index === rows.length - 1;
    down.addEventListener("click", () => moveTopic(index, 1));

    const start = document.createElement("button");
    start.type = "button";
    start.className = "topic-start";
    start.textContent = "Start here";
    start.addEventListener("click", () => chooseTopic(row.key));

    actions.append(up, down, start);
    li.append(name, actions);
    list.appendChild(li);
  });

  panel.hidden = false;
  $("#live-hint").textContent = mode === "parked"
    ? "We can go back to one of these, or stay where we are."
    : "These are yours to order. Or just keep speaking.";
  const freeButton = $("#btn-topic-free");
  freeButton.hidden = false;
  freeButton.textContent = mode === "parked"
    ? "Stay where we are"
    : "I'd rather keep talking freely";
  setPhase(PHASES.TOPIC_SELECTION);
  updateParkedButton();
}

function moveTopic(index, delta) {
  const next = index + delta;
  if (next < 0 || next >= state.mapTopics.length) return;
  const copy = state.mapTopics.slice();
  const [item] = copy.splice(index, 1);
  copy.splice(next, 0, item);
  renderTopicMap(copy, state.mapMode || "inventory");
}

async function chooseTopic(key) {
  if (!key) return;
  hideTopicMap();
  state.hasSpoken = true;
  state.lastSentText = "";
  await sendToAI("", {
    control: {
      type: "select_topic",
      topic: key,
      order: state.mapTopics.map((item) => item.key),
    },
    silentUser: true,
    expectedTopic: key,
  });
}

function keepTalkingFreely() {
  hideTopicMap();
  state.hasSpoken = true;
  state.lastSentText = "";
  sendToAI("", { control: { type: "free" }, silentUser: true });
}

/* ----- three angles, then a seven-question drill ----- */

function casesFor(topic) {
  const fromServer = Array.isArray(state.caseChoices) ? state.caseChoices : [];
  if (fromServer.length) return fromServer;
  const fallback = {
    work: [
      { id: "people", label: "The people at work" },
      { id: "pressure", label: "The pressure itself" },
      { id: "cost", label: "What it costs outside work" },
    ],
    family: [
      { id: "home", label: "What happens at home" },
      { id: "role", label: "The role you carry" },
      { id: "words", label: "What you can't say to them" },
    ],
    health: [
      { id: "body", label: "What your body is doing" },
      { id: "rest", label: "What rest would take" },
      { id: "ignored", label: "What you've been ignoring" },
    ],
    general: [
      { id: "happened", label: "Something that happened" },
      { id: "replay", label: "Something you keep replaying" },
      { id: "unsaid", label: "Something you haven't said yet" },
    ],
  };
  return fallback[topic] || fallback.general;
}

function showCaseChoices(topic, prompt = "") {
  const cases = casesFor(topic);
  if (!cases.length) return;
  const options = cases.map((item) => ({
    label: item.label,
    onClick: () => startDrill(topic, item),
  }));
  options.push({ label: "Leave it here", onClick: leaveConversation, quiet: true });
  showNudges(
    prompt || "If it helps, we can follow one of these - or leave it here.",
    options,
    false,
    { label: "Next question", onClick: nextQuestion }
  );
}

async function nextQuestion() {
  hideNudges();
  state.hasSpoken = true;
  state.lastSentText = "";
  await sendToAI("", {
    control: { type: "next_question" },
    silentUser: true,
  });
}

async function startDrill(topic, item) {
  hideNudges();
  state.hasSpoken = true;
  state.silenceStage = 0;
  state.lastSentText = "";
  await sendToAI("", {
    control: { type: "drill", topic: topic || "general", case: item && item.id },
    silentUser: true,
  });
}

function leaveConversation() {
  // The fourth choice is an exit, never another question.
  hideNudges();
  hideTopicMap();
  endConversation();
}

function startTimer() {
  state.liveSince = Date.now();
  state.lastSpeech = Date.now();
  state.hintLevel = 0;
  state.startNudge = 0;
  state.silenceStage = 0;
  state.followupLevel = 0;
  state.safetyHold = false;
  state.listenHold = false;
  clearInterval(state.timerId);

  state.timerId = setInterval(() => {
    const elapsed = Math.floor((Date.now() - state.liveSince) / 1000);
    $("#live-timer").textContent =
      `${String(Math.floor(elapsed / 60)).padStart(2, "0")}:${String(elapsed % 60).padStart(2, "0")}`;

    if (!state.active) return;

    // A backgrounded tab is not a silence to fill. Wait until they return.
    if (document.hidden) return;

    // Never talk over the companion, never nudge while it is thinking, and
    // never offer more choices once the session is closing.
    if (state.speaking || state.responding) return;
    if (state.phase === PHASES.CLOSING || state.phase === PHASES.REFLECTION) return;

    const quiet = Math.floor((Date.now() - state.lastSpeech) / 1000);
    const atStart = !state.hasSpoken && !state.history.some((m) => m.role === "user");

    if (atStart) {
      // Silence is not failure. First space, then a spoken nudge, then broad
      // doors, then three concrete angles and an exit. Never a loop.
      if (quiet >= 28 && state.silenceStage < 3) {
        state.silenceStage = 3;
        setPhase(PHASES.SILENCE_NUDGE);
        $("#live-hint").textContent = "No rush. This is yours to choose.";
        const topic = (state.conversation && state.conversation.active_topic) || "general";
        showCaseChoices(topic);
      } else if (quiet >= 12 && state.silenceStage < 2) {
        state.silenceStage = 2;
        setPhase(PHASES.SILENCE_NUDGE);
        $("#live-hint").textContent = "No rush. Pick a place to start, or just speak.";
        showStartCategories();
      } else if (quiet >= 8 && state.silenceStage < 1) {
        state.silenceStage = 1;
        setPhase(PHASES.SILENCE_NUDGE);
        $("#live-hint").textContent = "Take your time. There's no rush.";
      }
      return;
    }

    // During a drill, silence is part of thinking. Keep the question count,
    // and still offer a way forward, another angle, or an exit.
    if (state.conversation && state.conversation.drill) {
      const count = Math.max(1, Math.min(7, Number(state.conversation.why_count) || 1));
      const topic = state.conversation.active_topic || "general";
      if (quiet >= 12 && state.followupLevel < 1) {
        state.followupLevel = 1;
        setPhase(PHASES.SILENCE_NUDGE);
        $("#live-hint").textContent = `Question ${count} of 7. Take your time.`;
        showCaseChoices(
          topic,
          "Take your time. Ask for another question, choose an angle, or leave it here."
        );
      }
      if (quiet >= 90 && state.hintLevel < 3) {
        state.hintLevel = 3;
        $("#live-hint").textContent = "We can stop here whenever you're ready.";
        hideNudges();
        $("#btn-end-gentle").hidden = false;
      }
      return;
    }

    // A long pause is a natural place to offer a soft exit. The conversation
    // is never ended for them; the door is only shown.
    if (quiet >= 90 && state.hintLevel < 3) {
      state.hintLevel = 3;
      $("#live-hint").textContent =
        "Whenever you're ready, we can close gently.";
      hideNudges();
      $("#btn-end-gentle").hidden = false;
    } else if (quiet >= 45 && state.hintLevel < 2) {
      state.hintLevel = 2;
      $("#live-hint").textContent =
        "We can stop here, or stay a little longer. Both are okay.";
    } else if (quiet >= 12 && state.hintLevel < 1) {
      state.hintLevel = 1;
      $("#live-hint").textContent = "Take your time. There's no rush.";
    }

    // After they have spoken, a pause is a natural place for one gentle set of
    // options. Three angles plus an exit, all local rules, no model call.
    if (
      quiet >= 16 &&
      state.followupLevel < 1 &&
      !state.safetyHold &&
      !state.listenHold &&
      !(state.conversation && state.conversation.drill)
    ) {
      state.followupLevel = 1;
      setPhase(PHASES.SILENCE_NUDGE);
      $("#live-hint").textContent = "No rush. Take one of these, or leave it here.";
      const topic = (state.conversation && state.conversation.active_topic) || "general";
      showCaseChoices(
        topic,
        FOLLOWUP_TOPIC_QUESTIONS[topic] || FOLLOWUP_TOPIC_QUESTIONS.general
      );
    }
  }, 1000);
}

const SILENCE_CATEGORIES = [
  { label: "Personal life", topic: "marriage" },
  { label: "Work", topic: "work" },
  { label: "Health", topic: "health" },
  { label: "Family", topic: "family" },
  { label: "The future", topic: "future" },
  { label: "Something else", topic: "general" },
];

const FOCUS_CATEGORIES = {
  Career: { label: "Career", topic: "work" },
  Relationships: { label: "Relationships", topic: "marriage" },
  Family: { label: "Family", topic: "family" },
  Money: { label: "Money", topic: "money" },
  "Personal growth": { label: "Personal growth", topic: "selfworth" },
  Health: { label: "Health", topic: "health" },
};

function startCategories() {
  const selected = focusList()
    .map((focus) => FOCUS_CATEGORIES[focus])
    .filter(Boolean)
    .slice(0, 6);
  if (!selected.length) return SILENCE_CATEGORIES;
  if (!selected.some((category) => category.topic === "general")) {
    selected.push({ label: "Something else", topic: "general" });
  }
  return selected;
}

function showStartCategories() {
  const options = startCategories().map((category) => ({
    label: category.label,
    onClick: () => chooseCategory(category),
  }));
  showNudges("What feels closest right now? Pick one, or just speak.", options);
}

async function chooseCategory(category) {
  hideNudges();
  state.hasSpoken = true;
  state.lastSentText = "";
  state.silenceStage = 0;
  await sendToAI("", {
    control: { type: "starter", topic: category.topic },
    silentUser: true,
  });
}

function openingLine() {
  const name = displayName();
  const who = name ? `, ${name}` : "";
  return `I'm here${who}. Start wherever you want. I'll follow.`;
}

/* ----- starting points ----- */

const STARTERS_BY_FOCUS = {
  Career: [
    "Work has been heavy lately.",
    "I'm stuck on a decision at work.",
    "I don't feel valued at work.",
  ],
  Relationships: [
    "Something shifted with someone close to me.",
    "I've been holding something back.",
    "I feel alone even around people.",
  ],
  Family: [
    "Things at home have been tense.",
    "I'm carrying something for my family.",
    "I feel responsible for everyone.",
  ],
  Money: [
    "Money has been on my mind.",
    "I'm worried about something I can't control.",
    "I feel behind where I should be.",
  ],
  "Personal growth": [
    "I don't feel like myself lately.",
    "I keep starting things and stopping.",
    "I'm not sure what I want.",
  ],
  Health: [
    "My body has been telling me something.",
    "I'm tired more than I admit.",
    "I've been ignoring how I feel.",
  ],
};

const STARTERS_BY_OCCUPATION = {
  "Working professional": ["Work has been taking more than I have."],
  "Business owner": ["The business has been on my mind."],
  Student: ["Studies have been stressful."],
  "Between things": ["I'm in between things right now."],
};

const STARTERS_DEFAULT = [
  "Something at work.",
  "Something at home.",
  "Something I can't stop thinking about.",
  "I don't know where to start.",
];

const LEAD_QUESTIONS = {
  Career: "Would it help if I asked — what has work been taking from you lately?",
  Relationships: "Would it help if I asked — what's been sitting between you and someone close?",
  Family: "Would it help if I asked — what's been happening at home lately?",
  Money: "Would it help if I asked — which money worry keeps coming back?",
  "Personal growth": "Would it help if I asked — when did you stop feeling like yourself?",
  Health: "Would it help if I asked — what has your body been telling you?",
};

const OCCUPATION_LEADS = {
  "Working professional": "Would it help if I asked — what work has been taking from you lately?",
  "Business owner": "Would it help if I asked — what's been weighing on the business?",
  Student: "Would it help if I asked — what's been hardest about studying right now?",
  "Between things": "Would it help if I asked — what this in-between time feels like?",
};

function focusList() {
  const value = state.profile.focus;
  if (Array.isArray(value)) return value;
  return value ? [value] : [];
}

function startStarters() {
  const out = [];
  const push = (text) => {
    if (text && !out.includes(text)) out.push(text);
  };

  focusList().forEach((focus) => {
    (STARTERS_BY_FOCUS[focus] || []).forEach(push);
  });

  const occupation = state.profile.occupation;
  if (occupation && STARTERS_BY_OCCUPATION[occupation]) {
    STARTERS_BY_OCCUPATION[occupation].forEach(push);
  }

  STARTERS_DEFAULT.forEach(push);
  return out.slice(0, 4);
}

function leadQuestion() {
  const first = focusList()[0];
  if (first && LEAD_QUESTIONS[first]) return LEAD_QUESTIONS[first];
  const occupation = state.profile.occupation;
  if (occupation && OCCUPATION_LEADS[occupation]) return OCCUPATION_LEADS[occupation];
  return "Would it help if I asked — what's been sitting with you today?";
}

/* ----- contextual follow-ups (rules only, no AI call) ----- */

const LISTEN_ONLY_PATTERN =
  /\b(just listen|no advice|don'?t (?:give me )?advice|let me vent|listen to me|don'?t tell me what to do|bas sun)\b/i;

const FOLLOWUP_TOPIC_QUESTIONS = {
  selfworth: "What part of how you see yourself is sitting with you most?",
  marriage: "What part of that relationship is still with you?",
  fatherhood: "What part of being a father is staying with you?",
  work: "What part of work has been staying with you?",
  money: "Which money worry keeps coming back?",
  family: "What part of things at home is sitting with you?",
  friendship: "What part of that friendship is still with you?",
  study: "What part of the pressure is weighing on you most?",
  loneliness: "When has the loneliness been loudest lately?",
  health: "What has your body been telling you?",
  anger: "What was happening just before the anger came up?",
  general: "What's still sitting with you about that?",
};

const FOLLOWUP_DEPTH_QUESTIONS = [
  "What's the part you haven't said yet?",
  "What happened the last time it felt like this?",
  "What was going on inside you when it happened?",
  "What has it been costing you?",
  "What would make it a little lighter this week?",
];

const FOLLOWUP_TOPIC_CHIPS = {
  selfworth: [
    "I want to talk about how I've been seeing myself.",
    "I've been hard on myself for a long time.",
    "There's a part of me I don't talk about.",
    "I don't want to keep dismissing this.",
  ],
  marriage: [
    "I want to talk about what's changed between us.",
    "There's something I haven't said to my partner.",
    "I miss how we used to talk.",
    "I'm tired of the distance.",
  ],
  fatherhood: [
    "I want to talk about what being a father has been like.",
    "There's something I haven't said about my child.",
    "I want to be more present than I am.",
    "I worry about what I'm passing on.",
  ],
  work: [
    "I want to talk about what work has been like.",
    "There's more to it than I've said.",
    "I keep thinking about the last time it got this bad.",
    "I don't feel seen at work.",
  ],
  money: [
    "I want to talk about the money worry.",
    "There's a part of this I haven't said out loud.",
    "I keep doing the maths in my head.",
    "I'm afraid of what happens if it doesn't improve.",
  ],
  family: [
    "I want to talk about what's happening at home.",
    "There's something I haven't said to my family.",
    "I'm tired of keeping the peace.",
    "I feel responsible for everyone at home.",
  ],
  friendship: [
    "I want to talk about what happened with my friend.",
    "There's more to that friendship than I've said.",
    "I keep thinking about the last time we spoke.",
    "I miss how close we used to be.",
  ],
  study: [
    "I want to talk about the pressure I'm under.",
    "There's more to this than marks.",
    "I keep thinking about what happens if I fail.",
    "I'm scared of letting people down.",
  ],
  loneliness: [
    "I want to talk about how alone this feels.",
    "There's a part of this I haven't said.",
    "I wish someone would check in on me.",
    "I don't know how to ask for company.",
  ],
  health: [
    "I want to talk about how tired I've been.",
    "There's more to this than just sleep.",
    "I've been ignoring what my body is telling me.",
    "I want to talk about what rest would look like.",
  ],
  anger: [
    "I want to talk about what set me off.",
    "There's something underneath the anger.",
    "I keep replaying the moment it happened.",
    "I don't like who I become when I'm angry.",
  ],
  general: [
    "There's more to it than I've said.",
    "I want to talk about what's been on my mind.",
    "I've been holding this for a while.",
    "I'm not sure where to start, but I want to try.",
  ],
};

const FOLLOWUP_DEPTH_CHIPS = [
  [
    "I want to talk about what happened.",
    "There's more to it than I've said.",
    "I've been carrying this for a while.",
  ],
  [
    "I remember one moment clearly.",
    "It happened again recently.",
    "I keep coming back to the last time.",
  ],
  [
    "I'm not sure what I feel about it.",
    "It's been sitting with me.",
    "I keep coming back to one moment.",
  ],
  [
    "It's been taking a lot out of me.",
    "I think I need something I haven't asked for.",
    "I want to change something, even a little.",
  ],
  [
    "I want to talk about what could make this lighter.",
    "I'm starting to see what I want to change.",
    "I want to ask for help with one part of it.",
  ],
];

function followupSeed(value) {
  let hash = 0;
  for (let index = 0; index < value.length; index += 1) {
    hash = (hash + value.charCodeAt(index) * (index + 3)) % 100003;
  }
  return hash;
}

/** A contextual question and three optional ways to answer it. */
function followupSet() {
  const userMessages = state.history.filter(
    (message) => message.role === "user" && (message.content || "").trim()
  );
  if (!userMessages.length) return null;

  const last = userMessages[userMessages.length - 1].content.trim();
  const topic = topicOf(last);
  const depth = Math.min(
    FOLLOWUP_DEPTH_QUESTIONS.length - 1,
    Math.floor(userMessages.length / 2)
  );

  const question =
    depth === 0
      ? FOLLOWUP_TOPIC_QUESTIONS[topic] || FOLLOWUP_TOPIC_QUESTIONS.general
      : FOLLOWUP_DEPTH_QUESTIONS[depth];

  const topicChips = FOLLOWUP_TOPIC_CHIPS[topic] || FOLLOWUP_TOPIC_CHIPS.general;
  const depthChips = FOLLOWUP_DEPTH_CHIPS[depth];
  const seed = followupSeed(last + state.turn);
  const alreadySaid = new Set(
    userMessages.map((message) => (message.content || "").trim().toLowerCase())
  );

  const chips = [];
  const alreadyShown = Array.isArray(state.followupShown) ? state.followupShown : [];
  const push = (text, allowShown = false) => {
    if (!text || chips.length >= 3) return;
    if (alreadySaid.has(text.trim().toLowerCase())) return;
    if (!allowShown && alreadyShown.includes(text)) return;
    if (chips.includes(text)) return;
    chips.push(text);
  };

  push(depthChips[seed % depthChips.length]);
  for (let offset = 0; offset < topicChips.length && chips.length < 3; offset += 1) {
    push(topicChips[(seed + offset) % topicChips.length]);
  }
  if (chips.length < 2) {
    for (let offset = 0; offset < topicChips.length && chips.length < 3; offset += 1) {
      push(topicChips[(seed + offset) % topicChips.length], true);
    }
  }
  if (chips.length < 2) {
    FOLLOWUP_TOPIC_CHIPS.general.forEach((text) => push(text, true));
  }

  if (Array.isArray(state.followupShown)) {
    state.followupShown.push(...chips);
  }

  return { question, chips };
}

let nextNudgeAction = null;

function hideNudges() {
  const panel = $("#live-nudges");
  if (!panel) return;
  panel.hidden = true;
  $("#nudge-chips").innerHTML = "";
  const next = $("#btn-next-question");
  if (next) next.hidden = true;
  nextNudgeAction = null;
}

function showNudges(title, chips = null, dismissible = false, nextAction = null) {
  const panel = $("#live-nudges");
  const list = $("#nudge-chips");
  if (!panel || !list) return;

  $("#nudge-title").textContent = title;
  list.innerHTML = "";
  const next = $("#btn-next-question");
  if (next) {
    next.hidden = !nextAction;
    next.textContent = (nextAction && nextAction.label) || "Next question";
    nextNudgeAction = nextAction && typeof nextAction.onClick === "function"
      ? nextAction.onClick
      : null;
  }

  const source = chips && chips.length
    ? chips
    : startStarters().map((text) => ({ label: text }));

  source.forEach((item) => {
    const option = typeof item === "string" ? { label: item } : item;
    if (!option || !option.label) return;

    const chip = document.createElement("button");
    chip.type = "button";
    chip.className = option.quiet ? "chip chip--quiet" : "chip";
    chip.textContent = option.label;
    chip.addEventListener("click", () => {
      hideNudges();
      if (typeof option.onClick === "function") {
        option.onClick();
        return;
      }
      state.hasSpoken = true;
      sendToAI(option.label);
    });
    list.appendChild(chip);
  });

  if (dismissible) {
    const dismiss = document.createElement("button");
    dismiss.type = "button";
    dismiss.className = "chip chip--quiet";
    dismiss.textContent = "Not now";
    dismiss.addEventListener("click", hideNudges);
    list.appendChild(dismiss);
  }

  panel.hidden = false;
}

/* ----- wave ----- */

const WAVE_PATTERN = [
  0.30, 0.55, 0.80, 1.00, 0.70, 0.42, 0.88, 0.52, 0.28, 0.74, 0.95, 0.58,
  0.38, 0.78, 0.48, 0.92, 0.62, 0.34, 0.68, 0.44, 0.84, 0.54, 0.30, 0.60,
];

function startWave() {
  const bars = $$("#wave i");
  stopWave();

  // On phones the recogniser already owns the microphone; opening a second
  // getUserMedia stream can stop recognition on Android. Use gesture-driven
  // pulses there instead.
  if (isMobile) return;

  state.stopMeter = startMeter((level) => {
    const amp = Math.max(0, Math.min(1, level * 2.4));
    bars.forEach((bar, i) => {
      const height = 4 + Math.round(WAVE_PATTERN[i % WAVE_PATTERN.length] * amp * 56);
      bar.style.height = `${height}px`;
    });
  });
}

let pulseTimer = null;

function pulseWave() {
  if (!isMobile) return;
  const bars = $$("#wave i");
  bars.forEach((bar) => {
    bar.style.height = `${8 + Math.round(Math.random() * 38)}px`;
  });
  clearTimeout(pulseTimer);
  pulseTimer = setTimeout(() => {
    bars.forEach((bar) => {
      bar.style.height = "";
    });
  }, 360);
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

let micPermission = "unknown";

function watchMicPermission() {
  if (!navigator.permissions || !navigator.permissions.query) return;
  navigator.permissions
    .query({ name: "microphone" })
    .then((status) => {
      micPermission = status.state;
      status.onchange = () => {
        micPermission = status.state;
      };
    })
    .catch(() => {
      /* permissions API unavailable */
    });
}

function handleSpeechError(error) {
  if (error === "no-speech" || error === "aborted" || error === "interrupted") return;

  if (error === "not-allowed" || error === "service-not-allowed") {
    voiceUnavailable("Microphone is blocked. Allow it in the address bar, or type instead.");
    return;
  }
  if (error === "audio-capture") {
    voiceUnavailable("No microphone reachable. You can type instead.");
    return;
  }
  if (error === "network") {
    // Recognition needs a connection. Stop the restart loop and offer a retry.
    voiceUnavailable("The voice service lost connection. Tap Try voice again, or type instead.");
    return;
  }
  if (error === "language-not-supported") {
    toast("This device cannot hear that language. Try English or type instead.", 4200);
    return;
  }
  if (error === "start-failed") {
    toast("Couldn't start the microphone. Tap the mic to try again.", 4200);
    return;
  }
  toast("Voice hiccup. Tap the mic to try again.");
}

function handleSpeechEnd() {
  $("#orb").classList.remove("is-live");
  if (!state.active || !state.wantListen) return;
  // Mobile recognisers end the session at every pause. Restart quickly so the
  // next words are not lost while the person keeps talking.
  const restartIn = isMobile ? 100 : 60;
  setTimeout(() => {
    if (!state.active || !state.wantListen || !state.recognizer) return;
    const started = state.recognizer.start();
    if (started) {
      $("#orb").classList.add("is-live");
      $("#btn-live-mic").classList.remove("is-paused");
      return;
    }
    // iOS occasionally refuses a restart without a fresh tap. Ask instead of
    // pretending to listen while nothing is captured.
    state.wantListen = false;
    $("#btn-live-mic").classList.add("is-paused");
    setStatus("Paused");
    $("#live-hint").textContent = "Tap the mic to keep going.";
  }, restartIn);
}

function noteSpeech() {
  state.lastSpeech = Date.now();
  state.hasSpoken = true;
  state.followupLevel = 0;
  $("#btn-end-gentle").hidden = true;
  hideNudges();
  // A long pause may have changed the hint. The moment they speak again,
  // return to the normal listening line.
  if ((state.startNudge > 0 || state.hintLevel > 0) && !state.speaking) {
    state.startNudge = 0;
    state.hintLevel = 0;
    $("#live-hint").textContent = "Speak naturally. English, Hindi or Hinglish.";
  }
}

/**
 * Start listening synchronously inside the tap that called it.
 * iOS only opens the microphone from a real gesture, so there must be no
 * await (and no getUserMedia pre-flight) before recognizer.start(). The
 * recogniser itself asks for permission; its errors are handled below.
 */
function beginListening() {
  // A topic list or a silence nudge is an invitation, not an interruption.
  // Keep its hint and phase while the microphone is reopened underneath it.
  const keepPanel =
    state.phase === PHASES.TOPIC_SELECTION ||
    state.phase === PHASES.SILENCE_NUDGE ||
    Boolean($("#live-nudges") && !$("#live-nudges").hidden);
  setStatus("I'm listening…");
  if (!keepPanel) {
    $("#live-hint").textContent = "Speak naturally. English, Hindi or Hinglish.";
  }
  state.lastSpeech = Date.now();
  state.hintLevel = 0;
  if (state.active && !keepPanel) setPhase(PHASES.LISTENING);

  if (!window.isSecureContext) {
    voiceUnavailable("Voice needs HTTPS. Open the app over https://, or type instead.");
    return;
  }

  if (!speechSupported) {
    $("#text-fallback").hidden = false;
    setStatus("Type instead");
    return;
  }

  if (micPermission === "denied") {
    voiceUnavailable("Microphone is blocked. Allow it in the address bar, or type instead.");
    return;
  }

  state.wantListen = true;

  if (!state.recognizer) {
    state.recognizer = createRecognizer({
      lang: speakLang(),
      onStart: () => {
        $("#orb").classList.add("is-live");
        $("#btn-live-mic").classList.remove("is-paused");
      },
      onUtterance: (text) => {
        noteSpeech();
        sendToAI(text);
      },
      onInterim: (text) => {
        noteSpeech();
        $("#live-interim").textContent = text;
        pulseWave();
      },
      onError: handleSpeechError,
      onEnd: handleSpeechEnd,
    });
  }

  if (!state.recognizer) {
    voiceUnavailable("Voice isn't available in this browser. You can type instead.");
    return;
  }

  state.recognizer.setLang(speakLang());
  const started = state.recognizer.start();
  if (!started) {
    state.wantListen = false;
    voiceUnavailable("Couldn't start the microphone. Tap the mic to try again, or type instead.");
    return;
  }

  $("#orb").classList.add("is-live");
  $("#btn-live-mic").classList.remove("is-paused");
  startWave();
}

async function sendToAI(text, options = {}) {
  const control = options.control || null;
  const clean = (text || "").trim();
  if (!clean && !control) return;
  if (state.responding) return;

  if (!control) {
    const now = Date.now();
    const normalised = clean.toLowerCase();
    if (normalised === state.lastSentText && now - state.lastSentAt < 1800) return;
    state.lastSentText = normalised;
    state.lastSentAt = now;
  }

  const token = (state.replyToken += 1);
  state.responding = true;
  setPhase(PHASES.PROCESSING);
  state.wantListen = false;
  state.followupLevel = 0;
  state.silenceStage = 0;
  if (clean) state.listenHold = LISTEN_ONLY_PATTERN.test(clean);
  $("#btn-end-gentle").hidden = true;
  hideNudges();
  hideTopicMap();
  $("#live-interim").textContent = "";
  $("#btn-retry-voice").hidden = true;
  if (state.speaking) {
    stopSpeaking();
    state.speaking = false;
  }
  if (state.recognizer) state.recognizer.abort();

  if (!control) {
    addTurn("user", clean);
    state.history.push({ role: "user", content: clean });
  }

  setStatus("Thinking…");
  $("#orb").classList.remove("is-live");
  stopWave();

  const historyForRequest = control ? state.history : state.history.slice(0, -1);
  const controller = new AbortController();
  state.requestController = controller;

  let data;
  try {
    data = await api.respond({
      text: clean,
      profile: state.profile,
      history: historyForRequest,
      turn: state.turn,
      conversation: state.conversation,
      control,
      signal: controller.signal,
    });
  } catch (error) {
    if (token !== state.replyToken) return;
    // The API may be offline, blocked by preview protection, or slow. Keep the
    // conversation going with the local rules, especially the safety replies.
    console.warn("The Unheard: API unavailable, using the local reply.", error);
    data = localRespond(clean || "quiet", {
      turn: state.turn,
      conversation: state.conversation,
      control,
    });
  } finally {
    if (state.requestController === controller) state.requestController = null;
  }

  // A newer message or a closed session has superseded this reply.
  if (token !== state.replyToken || !state.active) return;

  state.conversation = data.conversation || state.conversation;
  if (data.topic_labels) state.topicLabels = { ...state.topicLabels, ...data.topic_labels };
  state.caseChoices = Array.isArray(data.cases) ? data.cases : [];
  state.turn += 1;

  // Safety replies must not be followed by a cheerful "keep going" nudge.
  state.safetyHold =
    data.mode === "safety" || /14416|1800-599-0019/.test(data.reply || "");
  if (state.safetyHold) state.safetySeen = true;

  addTurn("ai", data.reply);
  state.history.push({ role: "assistant", content: data.reply });

  if (data.action === "inventory") {
    const pending = Array.isArray(data.pending_topics) ? data.pending_topics : [];
    const topics = Array.isArray(data.topics) && data.topics.length
      ? data.topics
      : pending.map((key) => ({ key, label: topicLabelFor(key) }));
    const rows = [];
    const seen = new Set();
    topics.forEach((item) => {
      if (item && item.key && item.key !== "general" && !seen.has(item.key)) {
        seen.add(item.key);
        rows.push({ key: item.key, label: displayLabel(item.label || topicLabelFor(item.key)) });
      }
    });
    pending.forEach((key) => {
      if (key && key !== "general" && !seen.has(key)) {
        seen.add(key);
        rows.push({ key, label: topicLabelFor(key) });
      }
    });
    if (rows.length >= 2) {
      setPhase(PHASES.TOPIC_SELECTION);
      renderTopicMap(rows);
    }
  } else if (data.action === "cases") {
    const topic = (state.conversation && state.conversation.active_topic) || "general";
    showCaseChoices(topic);
  } else if (data.action === "offer_close") {
    const pending = Array.isArray(data.pending_topics) ? data.pending_topics : [];
    if (pending.length) {
      const options = pending.map((key) => ({
        label: topicLabelFor(key),
        onClick: () => chooseTopic(key),
      }));
      options.push({ label: "Stay here", onClick: hideNudges });
      options.push({ label: "Stop here", onClick: leaveConversation, quiet: true });
      showNudges("We can change direction, stay, or stop. All are okay.", options);
    } else {
      $("#btn-end-gentle").hidden = false;
    }
    setPhase(PHASES.EXPLORATION);
  } else if (data.action === "next_question") {
    const topic = (state.conversation && state.conversation.active_topic) || "general";
    setPhase(PHASES.EXPLORATION);
    showCaseChoices(topic, data.reply);
  } else if (data.action !== "close") {
    hideTopicMap();
    setPhase(data.phase || PHASES.EXPLORATION);
  }

  updateParkedButton();

  // The fourth choice stays available for the whole drill: leave at any time.
  const drillExit = $("#btn-end-gentle");
  if (state.conversation && state.conversation.drill) {
    drillExit.textContent = "Leave it here";
    drillExit.hidden = false;
  } else {
    drillExit.textContent = "End here";
    const closeOffered = Boolean(
      state.conversation && state.conversation.close_offered
    ) || data.action === "offer_close";
    drillExit.hidden = !(closeOffered || state.hintLevel >= 3);
  }

  if (data.end) {
    state.responding = false;
    setPhase(PHASES.CLOSING);
    // Let the goodbye appear before the reflection rather than vanishing.
    setTimeout(() => {
      if (state.active) endConversation();
    }, 850);
    return;
  }

  if (state.conversation && state.conversation.drill) {
    const count = Math.max(1, Math.min(7, Number(state.conversation.why_count) || 1));
    $("#live-hint").textContent = `Question ${count} of 7. Take your time.`;
  }

  if (!state.muted) {
    state.speaking = true;
    setPhase(PHASES.RESPONDING);
    setStatus("Speaking…");
    if (!(state.conversation && state.conversation.drill)) {
      $("#live-hint").textContent = "Tap the mic to interrupt.";
    }
    let spoke = false;
    try {
      spoke = await speak(data.reply, { lang: langForText(data.reply), gender: voiceGender() });
    } finally {
      state.speaking = false;
      // The pause that invites a follow-up starts when I stop talking.
      state.lastSpeech = Date.now();
    }
    if (token !== state.replyToken || !state.active) return;
    if (!spoke && state.active) {
      // Mobile browsers sometimes drop speech that follows an async request.
      // The per-message Replay button always runs inside a real gesture.
      setStatus("Here for you");
      $("#live-hint").textContent = "Tap Replay on my reply to hear it, or tap the mic to speak.";
      toast("I couldn't play the voice. Tap Replay, or check your volume and silent mode.", 5200);
    } else if (!(state.conversation && state.conversation.drill)) {
      $("#live-hint").textContent = "Speak naturally. English, Hindi or Hinglish.";
    }
  } else {
    state.lastSpeech = Date.now();
  }

  state.responding = false;
  if (state.active) {
    setPhase(
      state.conversation && state.conversation.phase
        ? state.conversation.phase
        : PHASES.EXPLORATION
    );
    beginListening();
    // Reopening the microphone must not erase the guidance for a drill or an
    // open topic list. The microphone is underneath the invitation, not over it.
    if (state.conversation && state.conversation.drill) {
      const count = Math.max(1, Math.min(7, Number(state.conversation.why_count) || 1));
      $("#live-hint").textContent = `Question ${count} of 7. Take your time.`;
    } else if ($("#topic-map") && !$("#topic-map").hidden) {
      $("#live-hint").textContent = state.mapMode === "parked"
        ? "We can go back to one of these, or stay where we are."
        : "These are yours to order. Or just keep speaking.";
    } else if ($("#live-nudges") && !$("#live-nudges").hidden) {
      $("#live-hint").textContent = "No rush. Take one of these, or leave it here.";
    }
  }
}

function startConversation() {
  primeSpeech();
  state.history = [];
  state.turn = 0;
  state.active = true;
  state.readingSaved = false;
  state.speaking = false;
  state.hasSpoken = false;
  state.startNudge = 0;
  state.followupLevel = 0;
  state.followupShown = [];
  state.safetyHold = false;
  state.safetySeen = false;
  state.listenHold = false;
  state.phase = PHASES.READY;
  state.conversation = null;
  state.resumeSessionId = null;
  state.caseChoices = [];
  state.mapTopics = [];
  state.mapMode = "inventory";
  state.topicLabels = {};
  state.responding = false;
  state.replyToken += 1;
  state.silenceStage = 0;
  state.lastSentText = "";
  state.lastSentAt = 0;
  if (state.requestController) {
    try { state.requestController.abort(); } catch { /* ignore */ }
    state.requestController = null;
  }
  setPhase(PHASES.READY);
  $("#live-thread").innerHTML = "";
  $("#live-interim").textContent = "";
  $("#text-fallback").hidden = speechSupported;
  $("#btn-retry-voice").hidden = true;
  $("#btn-end-gentle").hidden = true;
  $("#btn-end-gentle").textContent = "End here";
  $("#btn-parked").hidden = true;
  hideNudges();

  show("s-live");
  startTimer();
  setStatus("I'm listening…");
  addTurn("ai", openingLine());
  beginListening();
}

async function endConversation() {
  if (!state.active) return;

  const token = (state.replyToken += 1);
  state.active = false;
  state.wantListen = false;
  state.speaking = false;
  state.responding = false;
  if (state.requestController) {
    try { state.requestController.abort(); } catch { /* ignore */ }
    state.requestController = null;
  }
  if (state.recognizer) state.recognizer.abort();
  stopSpeaking();
  stopWave();
  hideNudges();
  hideTopicMap();
  $("#btn-end-gentle").hidden = true;
  $("#btn-parked").hidden = true;
  clearInterval(state.timerId);
  setPhase(PHASES.REFLECTION);
  setStatus("Reflecting…");

  const payload = {
    profile: state.profile,
    history: state.history,
    conversation: state.conversation,
  };

  let data;
  try {
    data = await api.reflect(payload);
  } catch {
    // Offline, a safety note must still carry the helplines. Rules, not a model.
    data = state.safetySeen
      ? {
          title: "You reached out",
          lines: [
            "You said something that matters, and you said it here.",
            "You don't have to sit with this alone.",
            "Tele-MANAS 14416 and KIRAN 1800-599-0019 are open day and night. Call 112 if you are in danger right now.",
          ],
          mode: "safety",
        }
      : localReflect(state.history, state.conversation);
  }

  if (token !== state.replyToken) return;
  if (!data || (!Array.isArray(data.lines) && !data.quiet)) {
    data = localReflect(state.history, state.conversation);
  }

  state.draft = data;
  state.readingSaved = false;
  renderReflection(data, false);
  setPhase(PHASES.COMPLETED);
  show("s-reflection");
}

/* ---------------- reflection ---------------- */

const DOOR_LINE =
  "This is yours. If you save it, it will be here when you want to come back to it.";

function doorLine() {
  return state.safetySeen
    ? "If you save this, it will be here when you need it."
    : DOOR_LINE;
}

/** One honest line to close the session, matched to what they gave. */
function closingLine() {
  const said = state.history
    .filter((message) => message.role === "user" && (message.content || "").trim())
    .map((message) => message.content.trim());

  if (!said.length) return "You opened the space. That's allowed.";
  if (state.safetySeen) {
    return "Before you go — keep 14416 saved. You don't have to hold this alone.";
  }
  const chars = said.reduce((total, text) => total + text.length, 0);
  if (said.length === 1 && chars < 40) {
    return "You came in and said something. That's enough for today.";
  }
  return "Thank you for saying it out loud. We can rest here.";
}

function renderReflection(data, readOnly) {
  const lines = Array.isArray(data.lines) ? data.lines.filter(Boolean) : [];
  const quiet = Boolean(data.quiet) || lines.length === 0;

  $("#reflect-title").textContent = readOnly
    ? data.title || "A conversation"
    : quiet
      ? "Thank you for being here."
      : "Thank you for sharing that with me.";
  $("#reflect-sub").textContent = readOnly
    ? formatDate(data.date || new Date().toISOString())
    : closingLine();

  const list = $("#reflect-lines");
  const quietNote = $("#reflect-quiet");

  list.innerHTML = "";
  lines.forEach((line) => {
    const li = document.createElement("li");
    li.textContent = line;
    list.appendChild(li);
  });

  // A session with nothing said gets no manufactured insight. Just an honest
  // note and the same choice to keep or leave it.
  if (quietNote) quietNote.hidden = !quiet || readOnly;
  if (quiet && !readOnly) {
    $("#reflect-sub").textContent = state.safetySeen
      ? closingLine()
      : "Nothing was expected of you today.";
  }

  // The door belongs to the moment of ending, not to a saved note.
  if (!readOnly && !quiet) {
    const door = document.createElement("li");
    door.className = "reflect-door";
    door.textContent = doorLine();
    list.appendChild(door);
  }

  const save = $("#btn-reflect-save");
  save.textContent = readOnly ? "Close" : "Save this reflection";
  save.hidden = quiet && !readOnly;
  save.classList.toggle("btn--primary", !readOnly);
  save.classList.toggle("btn--ghost", readOnly);
  $("#btn-reflect-continue").hidden = !readOnly;
  $("#btn-reflect-later").hidden = readOnly || quiet;
  $("#btn-reflect-discard").hidden = readOnly;
  $("#btn-reflect-discard").textContent = quiet && !readOnly ? "Leave it here" : "Let it go";
}

function resumeContext() {
  const convo = state.conversation || {};
  const active = convo.active_topic || "";
  return {
    active_topic: active,
    active_label: active ? topicLabelFor(active) : "",
    pending_topics: Array.isArray(convo.pending_topics) ? convo.pending_topics.slice(0, 6) : [],
    explored_topics: Array.isArray(convo.explored_topics) ? convo.explored_topics.slice(0, 8) : [],
    depth: Math.min(Number(convo.depth) || 0, 2),
    emotion: convo.emotion || "",
    topic_labels: { ...state.topicLabels },
  };
}

function persistSession() {
  if (!state.draft) return;
  const now = new Date().toISOString();
  const id = state.resumeSessionId ?? Date.now();
  const entry = {
    id,
    title: state.draft.title,
    lines: state.draft.lines,
    date: now,
    updatedAt: now,
    resume: resumeContext(),
  };

  const existing = state.resumeSessionId != null
    ? state.sessions.findIndex((item) => item.id === state.resumeSessionId)
    : -1;
  if (existing >= 0) state.sessions.splice(existing, 1);
  state.sessions.unshift(entry);
  persistProfile();
  state.draft = null;
  state.resumeSessionId = null;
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
  state.responding = false;
  state.replyToken += 1;
  if (state.requestController) {
    try { state.requestController.abort(); } catch { /* ignore */ }
    state.requestController = null;
  }
  if (state.recognizer) state.recognizer.abort();
  stopSpeaking();
  stopWave();
  hideNudges();
  hideTopicMap();
  clearInterval(state.timerId);
  setPhase(PHASES.IDLE);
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

let deferredInstall = window.__unheardInstallPrompt || null;

function isStandaloneApp() {
  return (
    window.matchMedia?.("(display-mode: standalone)")?.matches ||
    window.navigator.standalone === true
  );
}

function installPlatform() {
  const ua = navigator.userAgent || "";
  if (/Android/i.test(ua)) return "android";
  if (/iPhone|iPad|iPod/i.test(ua)) return "ios";
  return "desktop";
}

function updateInstallUI() {
  const button = $("#btn-install");
  const note = $("#install-note");
  if (!button || !note) return;

  if (isStandaloneApp()) {
    button.hidden = true;
    note.textContent = "The Unheard is installed on this device.";
    return;
  }

  button.hidden = false;
  const platform = installPlatform();

  if (platform === "ios") {
    button.textContent = "How to install";
    note.textContent = "On iPhone: Share → Add to Home Screen.";
    return;
  }

  if (platform === "android") {
    if (deferredInstall) {
      button.textContent = "Install app";
      note.textContent =
        "Install The Unheard for quicker access from your home screen.";
    } else {
      button.textContent = "How to install";
      note.textContent =
        "In Chrome, open the ⋮ menu and choose Add to Home screen.";
    }
    return;
  }

  button.textContent = deferredInstall ? "Install app" : "How to install";
  note.textContent = deferredInstall
    ? "Install The Unheard as an app from your browser."
    : "Use your browser's Install app option to add The Unheard.";
}

window.addEventListener("beforeinstallprompt", (event) => {
  event.preventDefault();
  window.__unheardInstallPrompt = event;
  deferredInstall = event;
  updateInstallUI();
});

window.addEventListener("unheard:install-ready", () => {
  deferredInstall = window.__unheardInstallPrompt || deferredInstall;
  updateInstallUI();
});

window.addEventListener("appinstalled", () => {
  deferredInstall = null;
  window.__unheardInstallPrompt = null;
  updateInstallUI();
  toast("The Unheard is installed. It is on your home screen.");
});

async function installApp() {
  const prompt = deferredInstall || window.__unheardInstallPrompt;
  if (prompt) {
    deferredInstall = null;
    window.__unheardInstallPrompt = null;
    try {
      prompt.prompt();
      const choice = await prompt.userChoice;
      if (choice && choice.outcome === "accepted") {
        toast("Installing The Unheard…");
      } else {
        toast("No problem. You can install it later from the browser menu.");
      }
    } catch {
      toast("Open your browser menu and choose 'Add to Home screen' or 'Install app'.", 5200);
    }
    updateInstallUI();
    return;
  }

  const platform = installPlatform();
  if (platform === "android") {
    toast("In Chrome, tap the ⋮ menu and choose 'Add to Home screen'.", 5200);
  } else if (platform === "ios") {
    toast("In Safari, tap Share, then 'Add to Home Screen'.", 5200);
  } else {
    toast("Open your browser menu and choose 'Install app' or 'Add to Home screen'.", 5200);
  }
}

/* ---------------- delete ---------------- */

function deleteEverything() {
  const ok = window.confirm(
    "Delete every conversation, thought and preference stored in this browser? This cannot be undone."
  );
  if (!ok) return;
  clearState();
  clearLock();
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
    primeSpeech();
    setStep(1);
    show("s-onboard");
  });

  $("#btn-onboard-next").addEventListener("click", () => {
    if (state.step === 1) {
      const name = $("#in-name").value.trim();
      if (!name) {
        $("#in-name").focus();
        toast("A name helps me know what to call you.");
        return;
      }
      state.profile.name = name;
    }

    if (state.step === 4) {
      finishOnboarding();
      return;
    }
    collectProfile();
    setStep(state.step + 1);
  });

  $("#btn-onboard-back").addEventListener("click", () => setStep(Math.max(1, state.step - 1)));
  $("#btn-profile-voice-preview").addEventListener("click", previewVoice);

  $("#lock-form").addEventListener("submit", unlockApp);
  $("#btn-lock-toggle").addEventListener("click", () => {
    openLockSheet(state.lock.enabled ? "off" : "set");
  });
  $("#btn-lock-change").addEventListener("click", () => openLockSheet("change"));
  $("#btn-lock-now").addEventListener("click", () => {
    stopLiveWork();
    showLock();
  });
  $("#btn-lock-cancel").addEventListener("click", closeLockSheet);
  $("#lock-sheet-backdrop").addEventListener("click", closeLockSheet);
  $("#lock-setup-form").addEventListener("submit", (event) => event.preventDefault());
  $("#btn-lock-save").addEventListener("click", saveLockPin);
  $("#lock-pin").addEventListener("keydown", (event) => {
    if (event.key === "Enter") {
      event.preventDefault();
      $("#lock-pin-confirm").hidden ? saveLockPin() : $("#lock-pin-confirm").focus();
    }
  });
  $("#lock-pin-confirm").addEventListener("keydown", (event) => {
    if (event.key === "Enter") {
      event.preventDefault();
      saveLockPin();
    }
  });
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

      // Let them hear the companion they just picked.
      if (key === "voice" && chip.classList.contains("is-on")) previewVoice();
      if (key === "language") updateVoiceNotes();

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
      hideNudges();
      $("#btn-live-mic").classList.add("is-paused");
      setStatus("Paused");
      setPhase(PHASES.READY);
      $("#live-hint").textContent = "Paused. Tap the mic when you are ready.";
    } else {
      state.startNudge = 0;
      beginListening();
    }
  });

  $("#btn-mute").addEventListener("click", toggleMute);
  $("#btn-end").addEventListener("click", endConversation);
  $("#btn-end-gentle").addEventListener("click", endConversation);
  $("#btn-next-question").addEventListener("click", () => {
    const action = nextNudgeAction;
    hideNudges();
    if (typeof action === "function") action();
  });
  $("#btn-parked").addEventListener("click", openParkedTopics);
  $("#btn-topic-free").addEventListener("click", () => {
    if (state.mapMode === "parked") {
      hideTopicMap();
      setPhase(PHASES.LISTENING);
      $("#live-hint").textContent = "Speak naturally. English, Hindi or Hinglish.";
      updateParkedButton();
      return;
    }
    keepTalkingFreely();
  });
  $("#btn-retry-voice").addEventListener("click", () => {
    $("#btn-retry-voice").hidden = true;
    beginListening();
  });

  // Typing is a form of speaking: the follow-up should wait for a real pause.
  $("#in-text").addEventListener("input", noteSpeech);

  $("#text-form").addEventListener("submit", (event) => {
    event.preventDefault();
    const input = $("#in-text");
    const value = input.value.trim();
    if (!value) return;
    // Keep the typed words if a reply or topic choice is still settling. The
    // person should never lose a sentence because they were quick.
    if (state.responding) {
      setStatus("One moment…");
      return;
    }
    input.value = "";
    sendToAI(value);
  });

  $("#btn-reflect-continue").addEventListener("click", continueSavedConversation);
  $("#btn-reflect-save").addEventListener("click", onReflectSave);
  $("#btn-reflect-later").addEventListener("click", onReflectLater);
  $("#btn-reflect-discard").addEventListener("click", onReflectDiscard);
  $("#btn-reflect-close").addEventListener("click", goHome);

  $("#sheet-backdrop").addEventListener("click", closeThoughtSheet);
  $("#btn-thought-cancel").addEventListener("click", closeThoughtSheet);
  $("#btn-thought-save").addEventListener("click", saveThought);

  $("#btn-install").addEventListener("click", installApp);
  $("#btn-delete-data").addEventListener("click", deleteEverything);
  updateInstallUI();
}

/* ---------------- boot ---------------- */

function init() {
  wire();
  restoreChips();
  setMutedUI();
  updateVoiceNotes();
  syncLockUI();
  watchMicPermission();
  setTimeout(updateVoiceNotes, 1400);
  // The neural voice list arrives from the server slightly later.
  window.addEventListener("unheard:voice-meta", updateVoiceNotes);

  // iOS unlocks speech only from a real gesture. Prime on the first tap or key.
  document.addEventListener("pointerdown", primeSpeech, { once: true, capture: true });
  document.addEventListener("keydown", primeSpeech, { once: true, capture: true });

  if ("serviceWorker" in navigator && window.isSecureContext) {
    navigator.serviceWorker.register("/sw.js?v=40").catch(() => {});
  }

  if (state.lock.enabled) {
    showLock();
  } else if (state.profile.onboarded) {
    setTab("home");
  } else {
    show("s-welcome");
  }

  if (!speechSupported) {
    $("#live-hint").textContent = "This browser cannot listen. Type instead.";
  }
}

init();
