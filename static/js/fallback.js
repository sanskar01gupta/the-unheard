/**
 * Local, offline reply used only when the API cannot be reached.
 * Safety always runs first, so a protected preview, a dead server or a
 * dropped connection can never remove the helpline guidance.
 */

const CRISIS_PATTERNS = [
  /\bkill myself\b/i, /\bkilling myself\b/i, /\bsuicide\b/i, /\bsuicidal\b/i,
  /\bend my life\b/i, /\bend it all\b/i, /\bwant to die\b/i, /\bwanna die\b/i,
  /\bno reason to live\b/i, /\bbetter off dead\b/i, /\bhang myself\b/i,
  /\bcut myself\b/i, /\bself harm\b/i, /\bharm myself\b/i,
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
];

const CRISIS_REPLY =
  "I'm really glad you told me this. You deserve real human support right now. " +
  "Please reach out to Tele-MANAS at 14416 (free, 24x7, Government of India), " +
  "or call KIRAN at 1800-599-0019. If you're in immediate danger, call 112. " +
  "Please also reach out to your nearest family member or a trusted friend right now. " +
  "I'm still here with you.";

const MEDICAL_REPLY =
  "I'm here to listen, but this sounds like something a medical professional should hear. " +
  "Please call Tele-MANAS on 14416 (free, 24x7, Government of India) for the right support. " +
  "I'm still here if you want to keep talking.";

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
  { tag: "anger", test: /\b(angry|anger|frustrated|irritated|rage|fight|shouting|snapped)\b/i,
    lines: [
      "Anger usually shows up where something else didn't get said.",
      "It sounds like you've been swallowing a lot, and it has to go somewhere.",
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

function pick(text, options) {
  let hash = 0;
  for (let i = 0; i < text.length; i += 1) {
    hash = (hash + text.charCodeAt(i)) % 997;
  }
  return options[hash % options.length];
}

export function topicOf(text) {
  const clean = (text || "").replace(/\s+/g, " ").trim();
  const topic = TOPICS.find((item) => item.test.test(clean));
  return topic ? topic.tag : "general";
}

export function localReply(text, turn = 0) {
  const clean = (text || "").replace(/\s+/g, " ").trim();
  if (!clean) return "I'm here. Take your time.";

  if (CRISIS_PATTERNS.some((pattern) => pattern.test(clean))) return CRISIS_REPLY;
  if (MEDICAL_PATTERNS.some((pattern) => pattern.test(clean))) return MEDICAL_REPLY;

  if (GREETING.test(clean)) {
    return "Hi. I'm here. What's been on your mind today?";
  }

  const topic = TOPICS.find((item) => item.test.test(clean));
  const words = clean.split(" ").filter(Boolean);
  if (words.length < 4 && !topic) {
    return "I'm here. Say a little more about that, if you want.";
  }

  const depth = Math.max(0, Math.min(Number(turn) || 0, DEPTH_QUESTIONS.length - 1));
  const reflection = topic
    ? pick(clean, topic.lines)
    : pick(clean, [
        "That sounds like a lot to carry quietly.",
        "I'm glad you said it out loud.",
        "I hear you.",
      ]);
  const question = pick(clean + depth, DEPTH_QUESTIONS[depth]);
  return `${reflection} ${question}`;
}
