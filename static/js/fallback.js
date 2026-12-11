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

function snippet(text, max = 80) {
  const clean = text.replace(/\s+/g, " ").trim();
  if (clean.length <= max) return clean;
  return `${clean.slice(0, max - 1).trim()}…`;
}

function pick(text, options) {
  let hash = 0;
  for (let i = 0; i < text.length; i += 1) {
    hash = (hash + text.charCodeAt(i)) % 997;
  }
  return options[hash % options.length];
}

export function localReply(text) {
  const clean = (text || "").replace(/\s+/g, " ").trim();
  if (!clean) return "I'm here. Take your time.";

  if (CRISIS_PATTERNS.some((pattern) => pattern.test(clean))) return CRISIS_REPLY;
  if (MEDICAL_PATTERNS.some((pattern) => pattern.test(clean))) return MEDICAL_REPLY;

  if (GREETING.test(clean)) {
    return "Hi. I'm here. What's been on your mind today?";
  }

  const words = clean.split(" ").filter(Boolean);
  if (words.length < 4) {
    return "I'm here. Say a little more about that, if you want.";
  }

  const quoted = snippet(clean);
  return pick(clean, [
    `"${quoted}" — I'm still with that. What part of it feels heaviest right now?`,
    `You said "${quoted}". What has that been like for you?`,
    `"${quoted}" — that sounds like it has been sitting with you. When did it start?`,
  ]);
}
