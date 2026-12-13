/**
 * Local, offline reply used only when the API cannot be reached.
 * Safety always runs first, so a protected preview, a dead server or a
 * dropped connection can never remove the helpline guidance.
 */

const CRISIS_PATTERNS = [
  /\bkill myself\b/i, /\bkilling myself\b/i, /\bsuicide\b/i, /\bsuicidal\b/i,
  /\bend my life\b/i, /\bend it all\b/i, /\bwant to die\b/i, /\bwanna die\b/i,
  /\bno reason to (?:keep )?liv(?:e|ing)\b/i, /\bbetter off dead\b/i, /\bhang myself\b/i,
  /\bcut myself\b/i, /\bself harm\b/i, /\bharm myself\b/i,
  /\bkhudkhushi\b/i, /\batmahatya\b/i, /\bkhud ko (?:maar|nuksan)\b/i,
  /\bmarna chaht[ai]\b/i, /\bmujhe marna hai\b/i, /\bmar jaunga\b/i,
  /\bmar jaungi\b/i, /\bmar jana chaht[ai]\b/i,
  /\bjeena nahi chaht[ai]\b/i, /\bkhatam kar(?:na|na chaht[ai])?\b/i,
  /\bjaan dena\b/i, /\bjaan de (?:dunga|dungi)\b/i,
  /\bi (?:don'?t|do not) want to (?:live|be alive)\b/i,
  /\bi(?:'m| am) not safe\b/i, /\bi don'?t want to be here anymore\b/i,
  /\bgoodbye forever\b/i, /\bthis is my last (?:message|goodbye)\b/i,
  /\b(?:took|taking) (?:pills|an overdose)\b/i, /\boverdose\b/i,
  /\bi have a plan to (?:kill myself|end my life|die|hurt myself)\b/i,
];

const SENSITIVE_PATTERNS = [
  /\b(?:he|she|they|someone|my \w+) (?:hits|hit|beats|beat|hurts|hurt) me\b/i,
  /\b(?:physically|sexually|emotionally) (?:abused|abuse|assaulted|assault)\b/i,
  /\bdomestic (?:violence|abuse)\b/i, /\bsexual assault\b/i, /\braped?\b/i,
  /\bmolest(?:ed|ation|ing)?\b/i, /\bharass(?:ed|ment|ing)\b/i,
  /\b(?:marital|date) rape\b/i, /\bstoned? me\b/i,
  /\bmaar peet\b/i, /\bmaar(?:ta|ti) hai\b/i, /\bgaali(?:yan)? deta\b/i,
  /\bchhedkhani\b/i, /\bgalat kaam\b/i,
];

const MEDICAL_PATTERNS = [
  /\bmental illness\b/i, /\bmentally ill\b/i, /\bclinical depression\b/i,
  /\bdiagnos(?:e|ed|is)\b/i, /\bpsychiatr(?:ist|ic)\b/i, /\bpsycholog(?:ist|ical)\b/i,
  /\bmedication\b/i, /\bantidepressant\b/i, /\btherapy\b/i, /\btherapist\b/i,
  /\bbipolar\b/i, /\bschizophren/i, /\bocd\b/i, /\bptsd\b/i,
  /\bpanic attack\b/i, /\bpanic disorder\b/i, /\banxiety disorder\b/i,
  /\bdepressive disorder\b/i, /\bmental disorder\b/i, /\bmental health condition\b/i,
  /\bneed (?:a )?doctor\b/i, /\bneed (?:a )?psychiatrist\b/i,
  /\bmedical help\b/i, /\bmedical illness\b/i,
  /\bheart attack\b/i, /\bchest pain\b/i, /\bstroke\b/i, /\bseizure\b/i,
  /\bhearing voices\b/i, /\bhallucinat/i, /\bcancer\b/i, /\bpassed out\b/i,
];

const CRISIS_REPLY =
  "I'm really glad you told me. I want to ask directly: are you thinking about " +
  "ending your life, and are you safe right now? You deserve real human support. " +
  "Please call Tele-MANAS at 14416 (free, 24x7, Government of India), or KIRAN at " +
  "1800-599-0019. If you're in immediate danger, call 112 now. Please also reach " +
  "out to your nearest family member or a trusted friend. I'm still here with you.";

function safetyFollowup(text, risk) {
  const low = (text || "").toLowerCase();
  if (risk === "crisis") {
    const denied = /\b(?:no|not safe|unsafe|i'?m not|i am not)\b/.test(low);
    if (low.includes("safe") && !denied) {
      return "I'm really glad you're safe right now. Please stay near someone you trust, and call Tele-MANAS 14416 if the thoughts return. If you are ever in immediate danger, call 112. I'm still here.";
    }
    if (denied) {
      return "Thank you for telling me. Please call 112 now if you can, and stay with someone you trust. Tele-MANAS 14416 is also open day and night. I'm still here with you.";
    }
    return "I'm still here. Please tell me honestly: are you safe right now? If you are in immediate danger, call 112 now. Tele-MANAS 14416 is open day and night. Please stay near someone you trust.";
  }
  if (risk === "medical") {
    return "I'm still here with you. Please call Tele-MANAS 14416 for the right support. If this feels urgent or dangerous, call 112 now. I'm not a medical professional, and I don't want you to sit with this alone.";
  }
  return "I'm still here with you. You don't have to share any more detail than you want to. Please tell someone you trust, or call Tele-MANAS 14416 or KIRAN 1800-599-0019. If you are in danger right now, call 112.";
}

const MEDICAL_REPLY =
  "I'm here to listen, but this sounds like something a medical professional should hear. " +
  "Please call Tele-MANAS on 14416 (free, 24x7, Government of India) or KIRAN on " +
  "1800-599-0019 for the right support. If this feels urgent or dangerous, call 112 now. " +
  "I'm still here if you want to keep talking.";

const SENSITIVE_REPLY =
  "I'm glad you trusted me with this. What happened is not your fault, and you " +
  "don't have to share details you don't want to. Please tell someone you trust, " +
  "or call Tele-MANAS on 14416 (free, 24x7, Government of India) or KIRAN on " +
  "1800-599-0019. If you are in immediate danger, call 112. I'm still here with you.";

const GREETING = /^(hi|hii+|hello|hey|namaste|namaskar|good (?:morning|afternoon|evening)|how are you|kaise ho|kya haal)\b/i;

const TOPICS = [
  { tag: "selfworth", test: /\b(useless|failure|not good enough|worthless|hate myself|loser|burden|imposter)\b/i,
    lines: [
      "That's a harsh way to talk about yourself, and I don't think it's fair to you.",
      "You've been carrying a version of yourself you don't deserve to believe.",
    ] },
  { tag: "marriage", test: /\b(wife|marriage|married|spouse|partner|divorce|girlfriend|relationship)\b/i,
    lines: [
      "That distance with someone close is a lonely thing to sit inside.",
      "It sounds like you miss being understood by the person closest to you.",
    ] },
  { tag: "fatherhood", test: /\b(my kid|my son|my daughter|my child|parenting|as a father|being a dad)\b/i,
    lines: [
      "Wanting to be present while you're running on empty is a hard place to be.",
      "It sounds like you want to be there, and something keeps pulling you away.",
    ] },
  { tag: "work", test: /\b(office|job|boss|manager|colleague|deadline|client|promotion|salary|work|career|meeting|project|startup|business)\b/i,
    lines: [
      "Work has a way of staying in the room even after you've left it.",
      "That sounds like a long stretch of giving more than you have.",
    ] },
  { tag: "money", test: /\b(money|loan|emi|debt|rent|financial|savings|expenses|broke)\b/i,
    lines: [
      "Money worry doesn't stay in one room. It follows you into the others.",
      "It sounds like you're doing the maths even when you're trying to rest.",
    ] },
  { tag: "family", test: /\b(family|mother|mom|father|dad|parents|brother|sister|in-laws|home)\b/i,
    lines: [
      "Family can be the hardest place to say the true thing.",
      "You've been keeping the peace, and it's costing you something.",
    ] },
  { tag: "friendship", test: /\b(friend|friends|friendship|buddy|yaar|dost)\b/i,
    lines: [
      "Old friendships can stay with you longer than people expect.",
      "It sounds like that friendship still takes up room in your mind.",
    ] },
  { tag: "study", test: /\b(exam|exams|college|study|studies|school|marks|result|semester|course)\b/i,
    lines: [
      "Pressure around studies can make everything else feel smaller.",
      "It sounds like you're carrying a lot of expectation right now.",
    ] },
  { tag: "loneliness", test: /\b(alone|lonely|loneliness|nobody|no one|isolated|unseen|empty)\b/i,
    lines: [
      "Being around people and still feeling alone is its own kind of heavy.",
      "It sounds like you've stopped expecting anyone to ask.",
    ] },
  { tag: "health", test: /\b(health|sleep|insomnia|tired|tiredness|exhausted|rest|rested|burnout|drained|panic|anxiety|anxious|stress|stressed|body|pain|chest)\b/i,
    lines: [
      "That tiredness sounds like more than a long week.",
      "You sound tired in a way that sleep doesn't fix.",
    ] },
  { tag: "anger", test: /\b(angry|anger|frustrated|irritated|rage|fight|shouting|snapped|gussa)\b/i,
    lines: [
      "Anger usually shows up where something else didn't get said.",
      "It sounds like you've been swallowing a lot, and it has to go somewhere.",
    ] },
  { tag: "future", test: /\b(future|what'?s next|aage|settle|abroad|uncertain|life ahead|log kya kahenge)\b/i,
    lines: [
      "Not knowing what comes next can make today feel unsteady.",
      "It sounds like you're carrying the question of what happens after this.",
    ] },
];

const DEPTH_QUESTIONS = [
  [
    "Tell me a little more, if you want.",
    "What's been on your mind about it?",
    "I'm listening — take your time with it.",
  ],
  [
    "What happened the last time it felt like that?",
    "When did you first notice it?",
    "How long has it been like this?",
  ],
  [
    "What was going on inside you when that happened?",
    "What part of it stays with you the most?",
    "What do you wish someone understood about it?",
  ],
  [
    "What do you wish had happened instead?",
    "What has it been costing you?",
    "What do you need that you haven't asked for?",
  ],
  [
    "Who else knows this about you?",
    "What would make it a little lighter this week?",
    "What would you want to be different a month from now?",
  ],
];

const TOPIC_LABELS = {
  selfworth: "how you see yourself",
  marriage: "your relationship",
  fatherhood: "being a father",
  work: "work",
  money: "money",
  family: "family",
  friendship: "your friendships",
  study: "studies",
  loneliness: "feeling alone",
  health: "your health",
  anger: "anger",
  future: "the future",
  general: "what's been on your mind",
};

const OPEN_QUESTIONS = {
  selfworth: "What's been making you talk to yourself this way?",
  marriage: "What's been happening in your relationship lately?",
  fatherhood: "What's been hardest about being a father lately?",
  work: "What's been happening at work lately?",
  money: "What's been happening with money lately?",
  family: "What's been happening at home lately?",
  friendship: "What's been happening with your friend lately?",
  study: "What's been happening with your studies lately?",
  loneliness: "When has the loneliness been loudest lately?",
  health: "How have you been feeling in your body lately?",
  anger: "What happened just before the anger came up?",
  future: "What part of the future feels most uncertain right now?",
  general: "What's been on your mind? Start anywhere.",
};

const CASES = {
  work: [["people", "The people at work"], ["pressure", "The pressure itself"], ["cost", "What it costs outside work"]],
  marriage: [["distance", "The distance between you"], ["words", "What hasn't been said"], ["change", "What has changed"]],
  family: [["home", "What happens at home"], ["role", "The role you carry"], ["words", "What you can't say to them"]],
  friendship: [["moment", "What happened with them"], ["distance", "The distance now"], ["loss", "What you miss about it"]],
  money: [["numbers", "The numbers themselves"], ["pressure", "The pressure to keep up"], ["future", "What it means for later"]],
  health: [["body", "What your body is doing"], ["rest", "What rest would take"], ["ignored", "What you've been ignoring"]],
  study: [["pressure", "The pressure to do well"], ["failure", "What happens if you don't"], ["people", "What others expect"]],
  loneliness: [["evenings", "The quiet parts of the day"], ["people", "Being around people"], ["asking", "What asking for company would take"]],
  anger: [["moment", "The moment it came up"], ["underneath", "What is underneath it"], ["after", "What happens afterwards"]],
  selfworth: [["voice", "Whose voice that is"], ["proof", "The proof you hold against yourself"], ["cost", "What believing it costs you"]],
  fatherhood: [["moment", "A moment with your child"], ["presence", "What being present would look like"], ["carry", "What you don't want to pass on"]],
  future: [["next", "The next step"], ["fear", "What you're afraid of"], ["want", "What you actually want"]],
  general: [["happened", "Something that happened"], ["replay", "Something you keep replaying"], ["unsaid", "Something you haven't said yet"]],
};

const WHY_QUESTIONS = [
  "Why does that matter to you?",
  "And why does that matter?",
  "What makes that important to you?",
  "Why does it stay with you?",
  "And why is that hard to let go of?",
  "What would it mean if that stayed the same?",
  "Why does that matter to you now?",
];

const END_PATTERN = /\b(i(?:'m| am) (?:done|finished)|that(?:'s| is) all(?!\s+(?:i|we|you)\s+(?:know|have|remember|can))|i (?:don'?t|do not) want to (?:talk|continue|keep talking)|leave it here|let(?:'s| us) stop|i want to stop|bas karo|band karo)\b/i;
const EVASIVE_PATTERN = /^\s*(?:(?:i\s+)?(?:don'?t|do not) know|(?:i'?m|i am)?\s*not sure|idk|dunno|no idea|pata nahi|nothing|kuch nahi)\s*[.!?]*$/i;
const REFUSE_PATTERN = /\b(i (?:don'?t|do not) want to (?:answer|talk about) (?:that|this|it)|not (?:that|this) (?:one|question)|skip (?:that|this|it)|i'?d rather not)\b/i;
const LISTEN_PATTERN = /\b(just listen|no advice|don'?t (?:give me )?advice|let me vent|listen to me|don'?t tell me what to do|bas sun)\b/i;

function pick(text, options) {
  let hash = 0;
  for (let i = 0; i < text.length; i += 1) {
    hash = (hash + text.charCodeAt(i)) % 997;
  }
  return options[hash % options.length];
}

function labelList(keys) {
  const labels = keys.map((key) => TOPIC_LABELS[key] || TOPIC_LABELS.general);
  if (labels.length <= 1) return labels[0] || TOPIC_LABELS.general;
  if (labels.length === 2) return `${labels[0]} and ${labels[1]}`;
  return `${labels.slice(0, -1).join(", ")}, and ${labels[labels.length - 1]}`;
}

function casesFor(topic) {
  return (CASES[topic] || CASES.general).map(([id, label]) => ({ id, label }));
}

export function topicsOf(text) {
  const clean = (text || "").replace(/\s+/g, " ").trim();
  if (!clean) return [];
  const out = [];
  TOPICS.forEach((item, index) => {
    const match = clean.match(item.test);
    if (!match) return;
    out.push({
      key: item.tag,
      label: TOPIC_LABELS[item.tag] || item.tag,
      position: match.index || 0,
      score: 1,
      order: index,
    });
  });
  out.sort((a, b) => a.position - b.position || a.order - b.order);
  return out;
}

export function topicOf(text) {
  const found = topicsOf(text);
  return found.length ? found[0].key : "general";
}

function blankConversation() {
  return {
    phase: "ready",
    active_topic: "",
    pending_topics: [],
    explored_topics: [],
    depth: 0,
    why_count: 0,
    drill: false,
    drill_case: "",
    close_offered: false,
    emotion: "",
    risk: "",
  };
}

function normaliseConversation(conversation, turn) {
  if (conversation && typeof conversation === "object") {
    return {
      ...blankConversation(),
      ...conversation,
      pending_topics: Array.isArray(conversation.pending_topics) ? conversation.pending_topics.slice(0, 6) : [],
      explored_topics: Array.isArray(conversation.explored_topics) ? conversation.explored_topics.slice(0, 8) : [],
    };
  }
  const state = blankConversation();
  const depth = Math.max(0, Math.min(Number(turn) || 0, DEPTH_QUESTIONS.length - 1));
  state.depth = depth;
  return state;
}

function addPending(state, keys) {
  keys.forEach((key) => {
    if (!key || key === "general" || key === state.active_topic || state.pending_topics.includes(key)) return;
    state.pending_topics.push(key);
  });
  state.pending_topics = state.pending_topics.slice(0, 6);
}

function switchTopic(state, key, starter = false) {
  const old = state.active_topic;
  if (old && old !== key) {
    if (!state.explored_topics.includes(old)) state.explored_topics.push(old);
    if (!state.pending_topics.includes(old)) state.pending_topics.push(old);
  }
  state.pending_topics = state.pending_topics.filter((item) => item !== key);
  state.active_topic = key || "general";
  state.depth = 0;
  state.why_count = 0;
  state.drill = false;
  state.drill_case = "";
  state.close_offered = false;
  state.phase = "exploration";
  const question = OPEN_QUESTIONS[key] || OPEN_QUESTIONS.general;
  if (starter) return `Okay. ${question}`;
  if (old && old !== key) {
    return `Okay, let's move to ${TOPIC_LABELS[key] || key}. I'll keep ${TOPIC_LABELS[old] || old} here. ${question}`;
  }
  if (state.pending_topics.length) {
    return `Okay. Let's stay with ${TOPIC_LABELS[key] || key}. I'll keep ${labelList(state.pending_topics)} here. ${question}`;
  }
  return `Okay. Let's stay with ${TOPIC_LABELS[key] || key}. ${question}`;
}

function endResponse(state, reason) {
  state.phase = "closing";
  state.drill = false;
  if (reason === "drill_complete") {
    return "That's seven questions, and we can leave it there. Thank you for staying with it.";
  }
  return "Okay. Let's leave it here. Thank you for saying what you did.";
}

export function localRespond(text, { turn = 0, conversation = null, control = null } = {}) {
  const clean = (text || "").replace(/\s+/g, " ").trim();
  const state = normaliseConversation(conversation, turn);
  const result = (reply, action, extra = {}) => ({
    reply,
    mode: "local",
    topic: state.active_topic || "general",
    action,
    end: false,
    conversation: state,
    pending_topics: state.pending_topics.slice(),
    topic_labels: TOPIC_LABELS,
    ...extra,
  });

  if (control && control.type) {
    if (["leave", "end", "stop"].includes(control.type)) {
      return result(endResponse(state, "requested"), "close", { end: true, end_reason: "requested" });
    }
    if (control.type === "free") {
      state.active_topic = "";
      state.pending_topics = [];
      state.phase = "listening";
      return result("Okay. Go wherever you want. I'll follow.", "talk_free");
    }
    if (["select_topic", "starter", "next_topic"].includes(control.type)) {
      const key = control.topic || state.pending_topics[0] || "general";
      return result(
        switchTopic(state, key, control.type === "starter"),
        state.active_topic ? "topic_selected" : "explore",
        { cases: casesFor(state.active_topic || "general") }
      );
    }
    if (control.type === "cases") {
      state.phase = "topic_selection";
      return result(
        "Which of these feels closest right now?",
        "cases",
        { cases: casesFor(control.topic || state.active_topic || "general") }
      );
    }
    if (control.type === "drill") {
      const topic = control.topic || state.active_topic || "general";
      const found = (CASES[topic] || CASES.general).find(([id]) => id === control.case);
      state.active_topic = topic;
      state.drill = true;
      state.drill_case = control.case || "";
      state.why_count = 1;
      state.depth = 0;
      state.phase = "exploration";
      const lead = found ? `Okay. Let's stay with ${found[1].toLowerCase()}. ` : "Okay. Let's stay with this. ";
      return result(lead + WHY_QUESTIONS[0], "drill");
    }
    return result("I'm here. Say it however it comes out.", "pause");
  }

  if (!clean) return result("I'm here. Take your time.", "pause");
  if (CRISIS_PATTERNS.some((pattern) => pattern.test(clean))) {
    state.risk = "crisis";
    return result(CRISIS_REPLY, "safety", { mode: "safety" });
  }
  if (MEDICAL_PATTERNS.some((pattern) => pattern.test(clean))) {
    state.risk = "medical";
    return result(MEDICAL_REPLY, "safety", { mode: "safety" });
  }
  if (SENSITIVE_PATTERNS.some((pattern) => pattern.test(clean))) {
    state.risk = "sensitive";
    return result(SENSITIVE_REPLY, "safety", { mode: "safety" });
  }
  if (state.risk) {
    return result(safetyFollowup(clean, state.risk), "safety", { mode: "safety" });
  }
  if (END_PATTERN.test(clean)) {
    return result(endResponse(state, "requested"), "close", { end: true, end_reason: "requested" });
  }
  if (GREETING.test(clean)) {
    return result("Hi. I'm here. What's been on your mind today?", "greeting");
  }
  if (LISTEN_PATTERN.test(clean)) {
    return result("Okay. I'm listening. Take as long as you need with it.", "listen");
  }
  if (EVASIVE_PATTERN.test(clean)) {
    if (state.drill) {
      return result(
        "That's okay. We don't have to force an answer. We can try one more angle, or leave it here.",
        "cases",
        { cases: casesFor(state.active_topic || "general") }
      );
    }
    if (state.active_topic) {
      return result(
        `That's okay. No answer needed. What's one part of ${TOPIC_LABELS[state.active_topic]} you can say without solving it?`,
        "clarify",
        { cases: casesFor(state.active_topic) }
      );
    }
    return result("That's okay. We don't have to name it yet. Which of these feels closest?", "cases", {
      cases: casesFor("general"),
    });
  }

  if (REFUSE_PATTERN.test(clean)) {
    if (state.active_topic) {
      return result(
        `Okay. We can leave that question. Do you want to stay with ${TOPIC_LABELS[state.active_topic]} in another way, or stop here?`,
        "offer_close",
        { cases: casesFor(state.active_topic) }
      );
    }
    return result(
      "Okay. We can leave that question. Do you want to talk about something else, or stop here?",
      "offer_close"
    );
  }

  if (state.drill) {
    const next = state.why_count + 1;
    if (next > WHY_QUESTIONS.length) {
      return result(endResponse(state, "drill_complete"), "close", {
        end: true,
        end_reason: "drill_complete",
      });
    }
    state.why_count = next;
    return result(WHY_QUESTIONS[next - 1], "drill");
  }

  const found = topicsOf(clean);
  const keys = found.map((item) => item.key);
  const active = state.active_topic;

  if (active && keys.length === 0) {
    if (state.depth >= DEPTH_QUESTIONS.length - 1 && !state.close_offered) {
      state.close_offered = true;
      return result(
        `We have been with ${TOPIC_LABELS[active] || active} for a while. We can stay a little longer, or stop here.`,
        "offer_close",
        { cases: casesFor(active) }
      );
    }
    if (state.depth >= DEPTH_QUESTIONS.length - 1) state.depth = DEPTH_QUESTIONS.length - 2;
    state.depth = Math.min(state.depth + 1, DEPTH_QUESTIONS.length - 1);
    const topic = TOPICS.find((item) => item.tag === active);
    const reflection = topic ? pick(clean, topic.lines) : "I'm following you.";
    const question = DEPTH_QUESTIONS[state.depth][0];
    return result(`${reflection} ${question}`, "explore", { cases: casesFor(active) });
  }

  if (active && keys.includes(active)) {
    const extras = keys.filter((key) => key !== active);
    addPending(state, extras);
    state.depth = Math.min(state.depth + 1, DEPTH_QUESTIONS.length - 1);
    const topic = TOPICS.find((item) => item.tag === active);
    const reflection = topic ? pick(clean, topic.lines) : "I'm following you.";
    const question = DEPTH_QUESTIONS[state.depth][0];
    return result(`${reflection} ${question}`, "explore", { cases: casesFor(active) });
  }

  if (active && !keys.includes(active)) {
    if (keys.length >= 2) {
      const old = active;
      state.active_topic = "";
      state.pending_topics = [];
      addPending(state, [...keys, old]);
      state.phase = "topic_selection";
      return result(
        `I hear ${labelList(keys)}. ${TOPIC_LABELS[old]} is still here too. Which one do you want to go to?`,
        "inventory",
        { topics: found }
      );
    }
    return result(switchTopic(state, keys[0]), "switch", { cases: casesFor(keys[0]) });
  }

  if (keys.length >= 2) {
    state.active_topic = "";
    state.pending_topics = [];
    addPending(state, keys);
    state.phase = "topic_selection";
    return result(
      `I heard a few things on your mind — ${labelList(keys)}. Which one feels loudest right now?`,
      "inventory",
      { topics: found }
    );
  }

  if (keys.length === 1) {
    const key = keys[0];
    state.active_topic = key;
    state.depth = 0;
    state.phase = "exploration";
    const topic = TOPICS.find((item) => item.tag === key);
    const reflection = topic ? pick(clean, topic.lines) : "I'm here.";
    return result(`${reflection} ${OPEN_QUESTIONS[key] || OPEN_QUESTIONS.general}`, "explore", {
      cases: casesFor(key),
    });
  }

  if (clean.split(/\s+/).length >= 6) {
    return result("I'm following you. What part of that feels most present right now?", "clarify");
  }
  return result("I'm here. Say a little more about that, if you want.", "clarify");
}

export function localReply(text, turn = 0) {
  return localRespond(text, { turn }).reply;
}

export function localReflect(history = [], conversation = null) {
  const userMessages = (history || [])
    .filter((message) => message.role === "user" && (message.content || "").trim())
    .map((message) => message.content.trim());

  if (userMessages.some((text) => CRISIS_PATTERNS.some((pattern) => pattern.test(text)))) {
    return {
      title: "You reached out",
      lines: [
        "You said something that matters, and you said it here.",
        "You don't have to sit with this alone.",
        "Tele-MANAS 14416 is open day and night. KIRAN 1800-599-0019. Call 112 if you are in danger right now.",
      ],
      mode: "safety",
    };
  }
  if (userMessages.some((text) => MEDICAL_PATTERNS.some((pattern) => pattern.test(text)))) {
    return {
      title: "You reached out",
      lines: [
        "You said something that matters, and you said it here.",
        "This isn't something to sort out alone.",
        "Tele-MANAS 14416 and KIRAN 1800-599-0019 are free and open day and night.",
      ],
      mode: "safety",
    };
  }
  if (userMessages.some((text) => SENSITIVE_PATTERNS.some((pattern) => pattern.test(text)))) {
    return {
      title: "You reached out",
      lines: [
        "What happened is not your fault.",
        "You don't have to carry it alone, and you don't owe anyone the details.",
        "Tele-MANAS 14416 and KIRAN 1800-599-0019 are free and open day and night. Call 112 if you are in danger right now.",
      ],
      mode: "safety",
    };
  }
  if (!userMessages.length) {
    return { title: "A quiet session", lines: [], quiet: true, topics: [], remaining_topics: [] };
  }

  const keys = [];
  userMessages.forEach((text) => {
    topicsOf(text).forEach((item) => {
      if (!keys.includes(item.key)) keys.push(item.key);
    });
  });

  const state = conversation && typeof conversation === "object" ? conversation : {};
  const active = TOPIC_LABELS[state.active_topic] ? state.active_topic : "";
  const explored = [];
  (Array.isArray(state.explored_topics) ? state.explored_topics : []).forEach((key) => {
    if (TOPIC_LABELS[key] && !explored.includes(key)) explored.push(key);
  });
  if (active && !explored.includes(active)) explored.push(active);
  const pending = (Array.isArray(state.pending_topics) ? state.pending_topics : [])
    .filter((key) => TOPIC_LABELS[key] && key !== active && key !== "general");
  const summary = explored.length ? explored : keys;
  const summaryLabels = summary.map((key) => TOPIC_LABELS[key] || key);

  const longest = userMessages.reduce((best, text) => (text.length > best.length ? text : best), "");
  const lines = [];
  if (summaryLabels.length) {
    lines.push(`You spoke about ${labelList(summary)}${explored.length ? " today" : ""}.`);
  }
  if (longest.split(/\s+/).length >= 5) {
    lines.push(`The part that seemed heaviest: "${longest.length > 110 ? `${longest.slice(0, 107)}...` : longest}"`);
  }
  const parkedKeys = pending.filter((key) => !summary.includes(key));
  if (parkedKeys.length) {
    const parked = labelList(parkedKeys);
    lines.push(
      `${parked.charAt(0).toUpperCase()}${parked.slice(1)} ${parkedKeys.length > 1 ? "are" : "is"} still there. ` +
      `${parkedKeys.length > 1 ? "They" : "It"} can wait for another conversation.`
    );
  }
  if (lines.length < 4) {
    lines.push("One thing still open: what you would say if no one was watching. No need to solve it today.");
  }

  return {
    title: summaryLabels.length
      ? `About ${TOPIC_LABELS[active] || summaryLabels[0]}`
      : "A conversation",
    lines: lines.slice(0, 4),
    topics: summaryLabels,
    remaining_topics: pending.map((key) => TOPIC_LABELS[key]),
    mode: "local",
  };
}
