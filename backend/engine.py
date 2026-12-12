"""Deterministic, keyless conversation engine for The Unheard.

The product must boot with zero API keys, so this module is the default
brain. When a DeepSeek key is configured, ``backend.llm`` can upgrade the
reply, but every path here works offline and returns the same shape:

    {"reply": str, "mode": "rules" | "safety", "topic": str, "end": bool}
"""

from __future__ import annotations

import re
import zlib
from typing import Dict, List, Optional, Tuple

CRISIS_PATTERNS = [
    r"\bkill myself\b", r"\bkilling myself\b", r"\bsuicide\b", r"\bsuicidal\b",
    r"\bend my life\b", r"\bend it all\b", r"\bwant to die\b", r"\bwanna die\b",
    r"\bno reason to live\b", r"\bbetter off dead\b", r"\bhang myself\b",
    r"\bcut myself\b", r"\bself harm\b", r"\bharm myself\b",
]

# Medical/clinical-illness signals: the app is not a medical space.
# Direct the person to the registered government helpline and stop there.
MEDICAL_PATTERNS = [
    r"\bmental illness\b", r"\bmentally ill\b", r"\bclinical depression\b",
    r"\bdiagnos(?:e|ed|is)\b", r"\bpsychiatr(?:ist|ic)\b", r"\bpsycholog(?:ist|ical)\b",
    r"\bmedication\b", r"\bantidepressant\b", r"\btherapy\b", r"\btherapist\b",
    r"\bbipolar\b", r"\bschizophren", r"\bocd\b", r"\bptsd\b",
    r"\bpanic attack\b", r"\bpanic disorder\b", r"\banxiety disorder\b",
    r"\bdepressive disorder\b", r"\bmental disorder\b", r"\bmental health condition\b",
    r"\bneed (?:a )?doctor\b", r"\bneed (?:a )?psychiatrist\b",
    r"\bmedical help\b", r"\bmedical illness\b",
]

CRISIS_REPLY = (
    "I'm really glad you told me this. You deserve real human support right now. "
    "Please reach out to Tele-MANAS at 14416 (free, 24x7, Government of India), "
    "or call KIRAN at 1800-599-0019. If you're in immediate danger, call 112. "
    "Please also reach out to your nearest family member or a trusted friend right now. "
    "I'm still here with you."
)

MEDICAL_REPLY = (
    "I'm here to listen, but this sounds like something a medical professional should hear. "
    "Please call Tele-MANAS on 14416 (free, 24x7, Government of India) for the right support. "
    "I'm still here if you want to keep talking."
)

# Ordered: the first match wins, so specific topics come before general ones.
TOPICS: List[Tuple[str, str, List[str]]] = [
    ("selfworth", "how you see yourself", [
        "useless", "failure", "not good enough", "worthless", "hate myself",
        "loser", "burden", "disappointment", "fraud", "imposter",
    ]),
    ("marriage", "your relationship", [
        "wife", "marriage", "married", "spouse", "partner", "divorce",
        "girlfriend", "relationship", "she doesn't", "she does not",
    ]),
    ("fatherhood", "being a father", [
        "my kid", "my son", "my daughter", "my child", "my children",
        "parenting", "as a father", "being a dad",
    ]),
    ("work", "work", [
        "office", "job", "boss", "manager", "colleague", "deadline", "client", "promotion", "salary",
        "work", "career", "meeting", "layoff", "startup", "business", "team", "workplace",
        "company", "project", "target", "appraisal",
    ]),
    ("money", "money", [
        "money", "loan", "emi", "debt", "rent", "financial", "savings",
        "expenses", "broke",
    ]),
    ("family", "family", [
        "family", "mother", "mom", "father", "dad", "parents", "brother",
        "sister", "in-laws", "home",
    ]),
    ("friendship", "your friendships", [
        "friend", "friends", "friendship", "buddy", "yaar", "dost",
    ]),
    ("study", "studies", [
        "exam", "exams", "college", "study", "studies", "school", "marks",
        "result", "semester", "course",
    ]),
    ("loneliness", "feeling alone", [
        "alone", "lonely", "loneliness", "nobody", "no one", "isolated",
        "empty", "no friends", "unseen",
    ]),
    ("health", "your health", [
        "health", "sleep", "insomnia", "tired", "tiredness", "exhausted",
        "exhaustion", "rest", "rested", "burnout", "burnt out", "drained",
        "panic", "anxiety", "anxious", "stress", "stressed", "body", "pain",
        "bp", "blood pressure", "chest",
    ]),
    ("anger", "anger", [
        "angry", "anger", "frustrated", "irritated", "rage", "fight",
        "shouting", "snapped",
    ]),
]

# Warm, spoken acknowledgements. No quoted echoes, no clinical phrasing: a
# friend would say these, not a form. A gentle invitation is added separately
# so the person always has room to keep going.
REFLECTIONS: Dict[str, List[str]] = {
    "selfworth": [
        "That's a harsh way to talk about yourself, and I don't think it's fair to you.",
        "You've been carrying a version of yourself you don't deserve to believe.",
        "I hear how convinced you sound, and I'm not sure you should be.",
    ],
    "marriage": [
        "That distance with someone close is a lonely thing to sit inside.",
        "It sounds like you miss being understood by the person closest to you.",
        "You still care. That's usually why it stings this much.",
    ],
    "fatherhood": [
        "Wanting to be present while you're running on empty is a hard place to be.",
        "You're trying to protect them from something you're still carrying.",
        "It sounds like you want to be there, and something keeps pulling you away.",
    ],
    "work": [
        "Work has a way of staying in the room even after you've left it.",
        "That sounds like a long stretch of giving more than you have.",
        "It feels less about the work and more about what it's costing you.",
    ],
    "money": [
        "Money worry doesn't stay in one room. It follows you into the others.",
        "That kind of pressure makes everything else louder.",
        "It sounds like you're doing the maths even when you're trying to rest.",
    ],
    "family": [
        "Family can be the hardest place to say the true thing.",
        "You've been keeping the peace, and it's costing you something.",
        "It sounds like you're the one expected to hold it together.",
    ],
    "friendship": [
        "Old friendships can stay with you longer than people expect.",
        "It sounds like that friendship still takes up room in your mind.",
        "That kind of distance from a friend can sit with you.",
    ],
    "study": [
        "Pressure around studies can make everything else feel smaller.",
        "It sounds like you're carrying a lot of expectation right now.",
        "That kind of worry follows you out of the classroom.",
    ],
    "loneliness": [
        "Being around people and still feeling alone is its own kind of heavy.",
        "It sounds like you've stopped expecting anyone to ask.",
        "That kind of quiet can get loud after a while.",
    ],
    "health": [
        "That tiredness sounds like more than a long week.",
        "You sound tired in a way that sleep doesn't fix.",
        "That's not laziness. Something in you is running low.",
    ],
    "anger": [
        "Anger usually shows up where something else didn't get said.",
        "It sounds like you've been swallowing a lot, and it has to go somewhere.",
        "You're not a bad person for feeling that.",
    ],
    "general": [
        "That sounds like a lot to carry quietly.",
        "I'm glad you said it out loud.",
        "I hear you.",
        "It sounds like this has been sitting with you for a while.",
        "There's more underneath that, I think.",
    ],
}

QUESTIONS: List[str] = [
    "What would you say if you knew no one would judge it?",
    "When did you last say this out loud to someone?",
    "What part of this feels oldest?",
    "What would change if you didn't have to hold it together?",
    "Who is the version of you that gets to be tired?",
    "Is it the situation, or what you tell yourself about it?",
    "What do you wish someone would ask you?",
    "Which part of this would you want to keep, if you could choose?",
]

REFLECT_QUESTIONS: List[str] = [
    "what you would say if no one was watching",
    "who you would tell first, if you could",
    "whether it's the situation or the silence around it",
    "what you want to say next time",
    "what you'd want to be different a month from now",
    "which part you're ready to put down",
]

LISTEN_ACK: List[str] = [
    "Okay. I'm just listening then.",
    "Understood. No advice. I'm here.",
    "Alright. Say it however it comes out.",
    "Then I'll stay quiet and let you talk.",
]

GUIDE_OPENERS: List[str] = [
    "I won't hand you a checklist. Let's look at one piece at a time.",
    "I can help you think, not tell you what to do. Where does it feel stuck?",
    "Let's start with the part that keeps coming back.",
]

LISTEN_ONLY_PATTERNS = [
    r"just listen", r"don'?t (give|need) (me )?advice", r"no advice",
    # "I want to talk about my friend" is a subject, not a request for silence.
    r"^i (just )?(want|need|wanna) to (talk|vent)\b(?!\s+about)",
    r"let me vent", r"listen to me",
    r"don'?t tell me what to do", r"bas sun",
]

HELP_PATTERNS = [
    r"what should i do", r"what do i do", r"help me", r"any advice",
    r"how do i (fix|handle|deal)", r"tell me what", r"guide me",
]

GREETING_PATTERNS = [
    r"^(hi|hello|hey|hii+|heyy+|yo|namaste|namaskar)[!. ]*$",
    r"^(hi|hello|hey|namaste|namaskar)[, ]+(there|yaar|bhai|bro|dost)?[!. ]*$",
    r"^(good\s+(morning|afternoon|evening|night))[!. ]*$",
]

SMALL_TALK_PATTERNS = [
    r"^(how are you|how r u|how are u|how's it going|how is it going|what's up|whats up|sup|kaise ho|kya haal hai|sab theek)[\?!. ]*$",
    r"^(hi|hello|hey|namaste)[, ]+(how are you|how r u|how are u|how's it going|kaise ho|kya haal hai)[\?!. ]*$",
]

GREETING_REPLIES = [
    "Hello. I'm here with you. What's on your mind?",
    "Hi. I'm here. What would you like to talk about?",
    "Hey. I'm listening. What's been on your mind?",
]

SMALL_TALK_REPLIES = [
    "I'm here, and I'm listening. How are you doing today?",
    "I'm here with you. What's been on your mind today?",
    "I'm doing okay. More importantly, how are you feeling right now?",
]

FILLER_WORDS = {
    "hmm", "hm", "mmm", "mm", "uh", "um", "uhh", "umm", "ok", "okay", "haan",
    "ha", "huh", "ah", "oh", "acha", "accha", "theek", "thik", "fine",
}

PROFILE_CONTEXT_QUESTIONS = {
    "Working professional": [
        "How has work been feeling lately?",
        "What's been happening at work these days?",
        "Anything from work been sitting with you?",
    ],
    "Business owner": [
        "How have things been with the business lately?",
        "What's been weighing on you with work these days?",
        "Anything in the business been on your mind?",
    ],
    "Student": [
        "How have studies been feeling lately?",
        "What's been on your mind with college or studies?",
        "Anything about studies been weighing on you?",
    ],
    "Between things": [
        "How has this in-between phase been feeling?",
        "What's been hardest about this time right now?",
        "What's been on your mind during this phase?",
    ],
}

FOCUS_CONTEXT_QUESTIONS = {
    "Career": [
        "What's been happening at work lately?",
        "What part of work has been on your mind?",
    ],
    "Relationships": [
        "What's been happening in your relationships lately?",
        "Who has been on your mind lately?",
    ],
    "Family": [
        "What's been happening at home lately?",
        "What's been on your mind about family?",
    ],
    "Money": [
        "What's been going on with money lately?",
        "What's been weighing on you about money?",
    ],
    "Personal growth": [
        "What's been feeling off for you lately?",
        "What have you been thinking about lately?",
    ],
    "Health": [
        "How have you been feeling lately?",
        "What's been going on with your health?",
    ],
}

# Words that carry no topic on their own. Used only to pull the person's own
# phrase out of a sentence, so replies can stay on their subject instead of a
# generic category.
STOPWORDS = {
    "a", "an", "the", "and", "or", "but", "if", "then", "so", "because", "as",
    "of", "to", "in", "on", "at", "for", "with", "about", "from", "into",
    "over", "under", "again", "still", "just", "really", "very", "too",
    "also", "only", "even", "ever", "never", "always", "sometimes", "maybe",
    "perhaps", "i", "me", "my", "mine", "myself", "we", "us", "our", "ours",
    "you", "your", "yours", "he", "him", "his", "she", "her", "hers", "it",
    "its", "they", "them", "their", "theirs", "this", "that", "these",
    "those", "there", "here", "what", "when", "where", "who", "whom", "why",
    "how", "is", "am", "are", "was", "were", "be", "been", "being", "do",
    "does", "did", "doing", "have", "has", "had", "having", "can", "could",
    "will", "would", "shall", "should", "may", "might", "must", "not", "no",
    "yes", "okay", "ok", "like", "feel", "feels", "feeling", "felt", "think",
    "thinking", "thought", "know", "knowing", "want", "wanted", "need",
    "needed", "keep", "keeps", "keeping", "get", "gets", "getting", "got",
    "go", "goes", "going", "went", "come", "comes", "coming", "came", "say",
    "says", "saying", "said", "tell", "tells", "telling", "told", "make",
    "makes", "making", "made", "take", "takes", "taking", "took", "see",
    "sees", "seeing", "saw", "look", "looks", "looking", "thing", "things",
    "stuff", "something", "anything", "nothing", "everything", "lot", "lots",
    "bit", "kind", "sort", "way", "ways", "time", "times", "day", "days",
    "today", "tomorrow", "yesterday", "now", "life", "people", "person",
    "someone", "anyone", "everyone", "nobody", "able", "around", "through",
    "up", "down", "out", "off", "back", "more", "most", "less", "least",
    "own", "same", "other", "another", "such", "than", "doesn't", "don't",
    "didn't", "isn't", "wasn't", "can't", "won't", "i'm", "i've", "it's",
    # Hinglish / Hindi function words
    "nahi", "nahin", "hai", "hain", "tha", "thi", "raha", "rahi", "rahe",
    "kar", "karta", "karti", "karke", "kiya", "mera", "meri", "mere",
    "mujhe", "main", "mein", "ko", "se", "par", "aur", "bhi", "toh", "kya",
    "kyun", "ka", "ki", "ke", "ek", "ho", "hota", "hoti", "wala", "wali",
    "bahut", "thoda", "abhi", "phir", "bas",
    # verbs that rarely name the thing itself
    "start", "started", "starting", "stop", "stopped", "stopping",
    "happen", "happened", "happening", "mean", "means", "meant",
    "try", "trying", "tried", "put", "puts", "putting", "give", "gave",
    "given", "find", "found", "use", "used", "using", "carry", "carrying",
}

WORD_RE = re.compile(r"[A-Za-z\u0900-\u097F]+(?:['’][A-Za-z]+)?")

# The conversation deepens one step at a time. A good listener does not jump to
# "why do you feel that way"; they stay with the situation first, then the
# moment, then what it means, and only much later what might help.
DEPTH_LADDER: List[List[str]] = [
    [
        "Tell me a little more, if you want.",
        "What's been on your mind about it?",
        "I'm listening — take your time with it.",
        "How has it been sitting with you?",
    ],
    [
        "What happened the last time it felt like that?",
        "When did you first notice it?",
        "How long has it been like this?",
        "What does a day like that look like for you?",
    ],
    [
        "What was going on inside you when that happened?",
        "What part of it stays with you the most?",
        "What do you wish someone understood about it?",
        "Which moment keeps coming back to you?",
    ],
    [
        "What do you wish had happened instead?",
        "What has it been costing you?",
        "What would you want to say if no one would judge it?",
        "What do you need that you haven't asked for?",
    ],
    [
        "Who else knows this about you?",
        "What would make it a little lighter this week?",
        "Is there one small thing you'd want to change?",
        "What would you want to be different a month from now?",
    ],
]

# A question about the same subject, in their own context, for the second turn.
TOPIC_MOMENT_QUESTIONS: Dict[str, List[str]] = {
    "work": [
        "What happened at work the last time it felt like this?",
        "Which part of work is weighing on you most right now?",
        "What does a workday look like when it gets like this?",
    ],
    "marriage": [
        "What happened between you two the last time it felt like this?",
        "What part of the relationship is heaviest right now?",
        "When did you last feel understood by her?",
    ],
    "family": [
        "What happened at home the last time it felt like this?",
        "Which part of family is weighing on you most?",
        "What does it feel like when you're all together?",
    ],
    "friendship": [
        "What happened with your friend the last time it felt like this?",
        "What part of that friendship is on your mind most?",
        "When did you last feel close to them?",
    ],
    "study": [
        "What happened with your studies the last time it felt like this?",
        "Which part of it is weighing on you most right now?",
        "What does a study day feel like when it gets like this?",
    ],
    "money": [
        "What's been happening with money lately?",
        "Which part of the money worry is heaviest?",
        "What does the pressure look like day to day?",
    ],
    "health": [
        "How long has your body been feeling this way?",
        "What does the tiredness feel like on a normal day?",
        "When did you last feel rested?",
    ],
    "loneliness": [
        "When did the loneliness hit you most?",
        "What does an ordinary evening look like for you?",
        "Who do you wish would check in on you?",
    ],
    "anger": [
        "What happened just before it came up?",
        "What was the moment that set it off?",
        "Where does the anger usually land?",
    ],
    "selfworth": [
        "What made you start feeling this way about yourself?",
        "When did you begin believing that about yourself?",
        "Whose voice does that sound like?",
    ],
    "fatherhood": [
        "What moment with your child is staying with you?",
        "What's been hardest about being a father lately?",
        "What do you wish you had more room for?",
    ],
}


def _pick(items: List[str], seed: int) -> str:
    return items[seed % len(items)]


def _seed(text: str, turn: int) -> int:
    return zlib.crc32(text.encode("utf-8")) + (turn * 7)


def is_crisis(text: str) -> bool:
    low = text.lower()
    return any(re.search(p, low) for p in CRISIS_PATTERNS)


def is_medical(text: str) -> bool:
    low = text.lower()
    return any(re.search(p, low) for p in MEDICAL_PATTERNS)


def wants_listen_only(text: str) -> bool:
    low = text.lower()
    return any(re.search(p, low) for p in LISTEN_ONLY_PATTERNS)


def asks_for_help(text: str) -> bool:
    low = text.lower()
    return any(re.search(p, low) for p in HELP_PATTERNS)


def is_greeting(text: str) -> bool:
    low = (text or "").strip().lower()
    return any(re.search(p, low) for p in GREETING_PATTERNS)


def is_small_talk(text: str) -> bool:
    low = (text or "").strip().lower()
    return any(re.search(p, low) for p in SMALL_TALK_PATTERNS)


def is_filler(text: str) -> bool:
    tokens = [t.lower() for t in WORD_RE.findall(text or "")]
    if not tokens:
        clean = (text or "").strip().lower()
        return clean in FILLER_WORDS
    return all(t in FILLER_WORDS for t in tokens)


def detect_topic(text: str) -> str:
    low = " " + text.lower() + " "
    for key, _label, words in TOPICS:
        for word in words:
            if " " + word + " " in low or word in low:
                return key
    return "general"


def topic_label(key: str) -> str:
    for k, label, _ in TOPICS:
        if k == key:
            return label
    return "what's been on your mind"


def topic_with_context(text: str, history: Optional[List[Dict]] = None) -> str:
    """Keep the thread they are already on when the new sentence is general."""
    key = detect_topic(text)
    if key != "general":
        return key
    for msg in reversed(history or []):
        if msg.get("role") == "user":
            previous = detect_topic(msg.get("content") or "")
            if previous != "general":
                return previous
    return "general"


def _focus_from(text: str) -> str:
    """Pull the person's own subject out of a sentence.

    Prefers quoted words, then a short window around a known topic word, then
    the longest run of content words. It is deliberately literal: the point is
    to stay on *their* object, not to classify them.
    """
    clean = re.sub(r"\s+", " ", text or "").strip()
    if not clean:
        return ""
    if is_greeting(clean) or is_small_talk(clean) or is_filler(clean):
        return ""

    quoted = re.search(r'["“]([^"”]{3,60})["”]', clean) or re.search(
        r"'([^']{3,60})'", clean
    )
    if quoted:
        return _clean_focus(quoted.group(1))

    tokens = WORD_RE.findall(clean)
    if not tokens:
        return ""

    low = " " + clean.lower() + " "
    topic_word = ""
    for _key, _label, words in TOPICS:
        for word in words:
            if word in low:
                topic_word = word
                break
        if topic_word:
            break

    if topic_word:
        for index, token in enumerate(tokens):
            if topic_word in token.lower():
                window = tokens[max(0, index - 4):min(len(tokens), index + 5)]
                while window and window[0].lower() in STOPWORDS:
                    window.pop(0)
                while window and window[-1].lower() in STOPWORDS:
                    window.pop()
                if window:
                    return _clean_focus(" ".join(window[:9]))

    best: List[str] = []
    run: List[str] = []
    for token in tokens:
        if token.lower() in STOPWORDS or len(token) < 3:
            if len(run) > len(best):
                best = run
            run = []
        else:
            run.append(token)
    if len(run) > len(best):
        best = run
    if not best:
        return ""
    return _clean_focus(" ".join(best[:3]))


def _clean_focus(value: str) -> str:
    clean = re.sub(r"\s+", " ", value or "").strip().strip('"“”')
    return clean.replace('"', "'")[:60]


def focus_phrase(text: str, history: Optional[List[Dict]] = None) -> str:
    """The current subject, or the last subject they were on."""
    current = _focus_from(text)
    if current:
        return current
    for msg in reversed(history or []):
        if msg.get("role") == "user":
            previous = _focus_from(msg.get("content") or "")
            if previous:
                return previous
    return ""


def _last_assistant(history: Optional[List[Dict]]) -> str:
    for msg in reversed(history or []):
        if msg.get("role") == "assistant":
            return (msg.get("content") or "").strip()
    return ""


def _profile_context_question(profile: Dict, seed: int) -> str:
    focus = profile.get("focus")
    if isinstance(focus, str):
        focus = [focus]
    focus = [f for f in (focus or []) if isinstance(f, str)]
    for item in focus:
        options = FOCUS_CONTEXT_QUESTIONS.get(item)
        if options:
            return _pick(options, seed)
    occupation = (profile.get("occupation") or "").strip()
    options = PROFILE_CONTEXT_QUESTIONS.get(occupation)
    if options:
        return _pick(options, seed)
    return "What's been on your mind lately?"


def _depth_question(topic: str, depth: int, seed: int, previous: str) -> str:
    """One open question, at the pace the conversation has earned.

    Depth 0 leaves room to say more, depth 1 asks for a real moment, depth 2
    asks what it was like inside, depth 3 what it means or costs, depth 4 what
    might help. Nothing here suggests a feeling or a diagnosis.
    """
    level = max(0, min(depth, len(DEPTH_LADDER) - 1))
    if level == 1:
        pool = TOPIC_MOMENT_QUESTIONS.get(topic) or DEPTH_LADDER[1]
    else:
        pool = DEPTH_LADDER[level]

    for offset in range(len(pool)):
        question = pool[(seed + offset) % len(pool)]
        if previous and question in previous:
            continue
        return question
    return pool[seed % len(pool)]


def respond(
    text: str,
    profile: Optional[Dict] = None,
    history: Optional[List[Dict]] = None,
    turn: int = 0,
) -> Dict:
    """Return the next thing The Unheard says."""
    profile = profile or {}
    history = history or []
    text = (text or "").strip()

    if not text:
        return {"reply": "I'm here. Take your time.", "mode": "rules", "topic": "general", "end": False}

    if is_crisis(text):
        return {"reply": CRISIS_REPLY, "mode": "safety", "topic": "crisis", "end": False}

    if is_medical(text):
        return {"reply": MEDICAL_REPLY, "mode": "safety", "topic": "medical", "end": False}

    seed = _seed(text, turn)
    topic = topic_with_context(text, history)
    previous = _last_assistant(history)

    # Normal greetings/small talk: respond like a human, then invite context.
    if is_greeting(text):
        reply = _pick(GREETING_REPLIES, seed)
        return {"reply": reply, "mode": "rules", "topic": "greeting", "end": False}

    if is_small_talk(text):
        reply = _pick(SMALL_TALK_REPLIES, seed)
        return {"reply": reply, "mode": "rules", "topic": "greeting", "end": False}

    if is_filler(text):
        # No real content yet: gently find context from what they already shared.
        has_context = any(m.get("role") == "user" and not is_filler((m.get("content") or "")) for m in history)
        if has_context:
            reply = "I'm listening. Say a little more, in your own words."
        else:
            reply = _profile_context_question(profile, seed)
        return {"reply": reply, "mode": "rules", "topic": topic, "end": False}

    focus = focus_phrase(text, history)

    if wants_listen_only(text):
        reply = (
            "Okay. I'm listening. Take as long as you need with it."
            if focus
            else _pick(LISTEN_ACK, seed)
        )
        return {"reply": reply, "mode": "rules", "topic": topic, "end": False}

    if asks_for_help(text):
        reply = (
            "I won't hand you a checklist. Let's stay with this together — what part feels stuck?"
            if focus
            else "I can stay with this with you. What part feels hardest right now?"
        )
        return {"reply": reply, "mode": "rules", "topic": topic, "end": False}

    depth = max(0, min(turn, len(DEPTH_LADDER) - 1))

    # Stay on their subject and deepen one step at a time. No quoted echoes and
    # no clinical questioning: just a warm acknowledgement and an invitation.
    if focus or topic != "general":
        reflection = _pick(REFLECTIONS.get(topic, REFLECTIONS["general"]), seed)
        follow = _depth_question(topic, depth, seed + 3, previous)
        reply = f"{reflection} {follow}" if follow and follow not in reflection else reflection
    else:
        # No clear context yet. Don't guess. Use their profile to find context.
        reply = _profile_context_question(profile, seed)

    # Never repeat the exact previous line.
    if previous and reply[:45] == previous[:45]:
        reflection = _pick(REFLECTIONS.get(topic, REFLECTIONS["general"]), seed + 1)
        follow = _depth_question(topic, depth, seed + 5, previous)
        reply = f"{reflection} {follow}" if follow and follow not in reflection else reflection

    return {"reply": reply, "mode": "rules", "topic": topic, "end": False}


def _snippet(text: str, limit: int = 110) -> str:
    clean = re.sub(r"\s+", " ", text).strip()
    if len(clean) <= limit:
        return clean
    cut = clean[:limit].rsplit(" ", 1)[0]
    return cut + "..."


def safety_reflection(history: Optional[List[Dict]] = None) -> Optional[Dict]:
    """A closing note that keeps the helplines when safety came up.

    Rules decide this, not a model, so the guidance can never be softened
    or dropped from the end of a session.
    """
    messages = [
        (m.get("content") or "").strip()
        for m in (history or [])
        if m.get("role") == "user" and (m.get("content") or "").strip()
    ]
    if not messages:
        return None

    low = " ".join(messages).lower()
    crisis = any(re.search(p, low) for p in CRISIS_PATTERNS)
    medical = any(re.search(p, low) for p in MEDICAL_PATTERNS)
    if not crisis and not medical:
        return None

    if medical and not crisis:
        return {
            "title": "You reached out",
            "lines": [
                "You said something that matters, and you said it here.",
                "This isn't something to sort out alone.",
                "Tele-MANAS 14416 is free and open day and night. They can tell you what support is available.",
            ],
            "mode": "safety",
        }

    return {
        "title": "You reached out",
        "lines": [
            "You said something that matters, and you said it here.",
            "You don't have to sit with this alone. Someone you trust can hold part of it with you.",
            "Tele-MANAS 14416 is open day and night. KIRAN 1800-599-0019. Call 112 if you are in danger right now.",
        ],
        "mode": "safety",
    }


def reflect(profile: Optional[Dict] = None, history: Optional[List[Dict]] = None) -> Dict:
    """Three honest lines. No fake insight, no diagnosis."""
    profile = profile or {}
    history = history or []
    user_msgs = [(m.get("content") or "").strip() for m in history if m.get("role") == "user"]
    user_msgs = [m for m in user_msgs if m]

    safety = safety_reflection(history)
    if safety:
        return safety

    if not user_msgs:
        return {
            "title": "A quiet session",
            "lines": [
                "You opened the space but didn't speak yet.",
                "That's allowed. Nothing was expected of you.",
                "Coming back when you're ready is enough.",
            ],
        }

    found: List[str] = []
    for msg in user_msgs:
        key = detect_topic(msg)
        if key != "general" and key not in found:
            found.append(key)
    found = found[:2]

    if found:
        labels = [topic_label(k) for k in found]
        phrase = " and ".join(labels)
        title = "About " + labels[0]
    else:
        phrase = "what's been on your mind"
        title = "A conversation"

    longest = max(user_msgs, key=len)
    seed = _seed(longest, len(user_msgs))

    lines = [
        f"You spoke about {phrase}.",
        f'The part that seemed heaviest: "{_snippet(longest)}"',
        f"One thing still open: {_pick(REFLECT_QUESTIONS, seed)}. No need to solve it today.",
    ]

    return {"title": title, "lines": lines}
