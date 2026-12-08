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
    ("loneliness", "feeling alone", [
        "alone", "lonely", "loneliness", "nobody", "no one", "isolated",
        "empty", "no friends", "unseen",
    ]),
    ("health", "your health", [
        "health", "sleep", "insomnia", "tired", "exhausted", "panic",
        "anxiety", "anxious", "stress", "stressed", "body", "pain", "bp",
        "blood pressure", "chest",
    ]),
    ("anger", "anger", [
        "angry", "anger", "frustrated", "irritated", "rage", "fight",
        "shouting", "snapped",
    ]),
]

REFLECTIONS: Dict[str, List[str]] = {
    "selfworth": [
        "You're being harder on yourself than you'd ever be on a friend.",
        "That's a heavy sentence to carry about yourself.",
        "It sounds like you've been keeping score against yourself.",
    ],
    "marriage": [
        "That kind of distance builds quietly, and it's heavy to carry alone.",
        "You still care. That's usually why it hurts this much.",
        "It sounds like you miss being understood by the person closest to you.",
    ],
    "fatherhood": [
        "Being a father while carrying your own things is a lot to hold at once.",
        "You're trying to protect them from something you're still carrying.",
        "It sounds like you want to be present, and something keeps pulling you away.",
    ],
    "work": [
        "Work has a way of following you home, even when the laptop is closed.",
        "You sound tired in a way a weekend won't fix.",
        "It's less about the work and more about what it's costing you.",
    ],
    "money": [
        "Money worry doesn't stay in one room. It follows you into the others.",
        "That kind of pressure makes everything else louder.",
        "It sounds like you're doing the maths even when you're trying to rest.",
    ],
    "family": [
        "Family is often the hardest place to say the true thing.",
        "You've been keeping the peace, and it's costing you something.",
        "It sounds like you're the one expected to hold it together.",
    ],
    "loneliness": [
        "Being around people and still feeling alone is its own kind of heavy.",
        "You said that quietly, but it landed.",
        "It sounds like you've stopped expecting anyone to ask.",
    ],
    "health": [
        "Your body has been keeping the score for a while now.",
        "It sounds like rest isn't restoring you anymore.",
        "That's not laziness. That's something running low.",
    ],
    "anger": [
        "Anger usually shows up where something else didn't get said.",
        "It sounds like you've been swallowing a lot and it has to go somewhere.",
        "You're not a bad person for feeling that.",
    ],
    "general": [
        "That sounds like a lot to hold on your own.",
        "Thank you for saying that out loud.",
        "I'm still here. Take your time.",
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
    r"i (just )?want to (talk|vent)", r"let me vent", r"listen to me",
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

FOCUS_REFLECTIONS = [
    '"{focus}" — that is the part that stayed with me.',
    'You mentioned "{focus}".',
    'So "{focus}" is what is sitting on you right now.',
    'The way you said "{focus}" landed.',
    'There is more underneath "{focus}" than you said out loud.',
    'So it is "{focus}". Say more, if you want.',
    '"{focus}" — I am still with that.',
    'That line about "{focus}" is the one I keep hearing.',
]

FOCUS_QUESTIONS = [
    'What part of "{focus}" is heaviest right now?',
    'What happened with "{focus}" today?',
    'When did "{focus}" start feeling like this?',
    'What do you wish someone understood about "{focus}"?',
    'Which part of "{focus}" do you keep replaying?',
    'What has "{focus}" been costing you?',
    'What is the part of "{focus}" you have not said yet?',
    'Who else knows about "{focus}"?',
    'What were you feeling right before "{focus}"?',
    'What would you want to say about "{focus}" if I was not here?',
]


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


TOPIC_QUESTIONS = {
    "work": [
        "What happened at work?",
        "What part of work has been the hardest part?",
        "What about work is sitting with you most?",
        "What happened at the workplace today?",
    ],
    "marriage": [
        "What happened between you two?",
        "What part of this relationship is weighing on you most?",
    ],
    "family": [
        "What happened at home?",
        "What part of family is weighing on you most?",
    ],
    "money": [
        "What's been going on with money?",
        "What part of the money worry is heaviest?",
    ],
    "health": [
        "What's been going on with your health?",
        "What has your body been telling you lately?",
    ],
    "loneliness": [
        "When did this feeling of being alone hit you most?",
        "What has that loneliness been like lately?",
    ],
    "anger": [
        "What happened that brought this up?",
        "What was the moment that set it off?",
    ],
    "selfworth": [
        "What made you feel this way about yourself?",
        "When did this feeling about yourself start?",
    ],
    "fatherhood": [
        "What's been hard about being a father lately?",
        "What moment with your child is staying with you?",
    ],
}


def _follow_up(focus: str, topic: str, seed: int, previous: str, profile: Dict) -> str:
    # Prefer topic-specific follow-ups when we know the context (work/family/etc.).
    # Use the person's own focus phrase only when there's no known topic bucket.
    use_focus = bool(focus) and topic == "general"
    if topic in TOPIC_QUESTIONS and not use_focus:
        pool = TOPIC_QUESTIONS[topic]
    elif use_focus:
        pool = FOCUS_QUESTIONS
    else:
        # No clear context yet: use what the user already shared in profile.
        return _profile_context_question(profile, seed)

    for offset in range(len(pool)):
        question = pool[(seed + offset) % len(pool)]
        if use_focus and "{focus}" in question:
            question = question.format(focus=focus)
        if previous and question in previous:
            continue
        return question
    question = pool[seed % len(pool)]
    return question.format(focus=focus) if (use_focus and "{focus}" in question) else question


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
            f'Okay. I\'m listening. Stay with "{focus}" as long as you need.'
            if focus
            else _pick(LISTEN_ACK, seed)
        )
        return {"reply": reply, "mode": "rules", "topic": topic, "end": False}

    if asks_for_help(text):
        reply = (
            f'I won\'t hand you a checklist. What part of "{focus}" feels stuck?'
            if focus
            else "I can stay with this with you. What part feels hardest right now?"
        )
        return {"reply": reply, "mode": "rules", "topic": topic, "end": False}

    content_words = [
        token for token in WORD_RE.findall(text)
        if token.lower() not in STOPWORDS and len(token) > 2
    ]
    substantive = len(content_words) >= 2

    # User gave a real subject: stay on it and dig deeper without leading.
    if focus or topic != "general":
        if focus:
            reply = _pick(FOCUS_REFLECTIONS, seed).format(focus=focus)
        else:
            pool = REFLECTIONS.get(topic, REFLECTIONS["general"])
            reply = _pick(pool, seed)

        # Ask one gentle follow-up about the same subject (not leading).
        if substantive or focus or topic != "general":
            follow = _follow_up(focus, topic, seed + 3, previous, profile)
            if follow and follow not in reply:
                reply = f"{reply} {follow}"
    else:
        # No clear context yet. Don't guess. Use their profile to find context.
        reply = _profile_context_question(profile, seed)

    # Never repeat the exact previous line.
    if previous and reply[:45] == previous[:45]:
        if focus:
            reply = _pick(FOCUS_REFLECTIONS, seed + 1).format(focus=focus)
            follow = _follow_up(focus, topic, seed + 5, previous, profile)
            if follow:
                reply = f"{reply} {follow}"
        elif topic != "general":
            reply = _pick(REFLECTIONS.get(topic, REFLECTIONS["general"]), seed + 1)
            follow = _follow_up("", topic, seed + 5, previous, profile)
            if follow:
                reply = f"{reply} {follow}"
        else:
            reply = _profile_context_question(profile, seed + 1)

    return {"reply": reply, "mode": "rules", "topic": topic, "end": False}


def _snippet(text: str, limit: int = 110) -> str:
    clean = re.sub(r"\s+", " ", text).strip()
    if len(clean) <= limit:
        return clean
    cut = clean[:limit].rsplit(" ", 1)[0]
    return cut + "..."


def reflect(profile: Optional[Dict] = None, history: Optional[List[Dict]] = None) -> Dict:
    """Three honest lines. No fake insight, no diagnosis."""
    profile = profile or {}
    history = history or []
    user_msgs = [(m.get("content") or "").strip() for m in history if m.get("role") == "user"]
    user_msgs = [m for m in user_msgs if m]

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
        f"One thing still open: {_pick(REFLECT_QUESTIONS, seed)}.",
    ]

    return {"title": title, "lines": lines}
