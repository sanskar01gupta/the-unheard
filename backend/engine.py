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

CRISIS_REPLY = (
    "I'm glad you said that out loud. What you're describing is more than one "
    "person should carry alone, and it deserves real human support right now. "
    "Please call Tele-MANAS on 14416 (free, 24x7) or KIRAN on 1800-599-0019. "
    "If you are in immediate danger, call 112."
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
        "office", "job", "boss", "deadline", "client", "promotion", "salary",
        "work", "career", "meeting", "layoff", "startup", "business", "team",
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


def _pick(items: List[str], seed: int) -> str:
    return items[seed % len(items)]


def _seed(text: str, turn: int) -> int:
    return zlib.crc32(text.encode("utf-8")) + (turn * 7)


def is_crisis(text: str) -> bool:
    low = text.lower()
    return any(re.search(p, low) for p in CRISIS_PATTERNS)


def wants_listen_only(text: str) -> bool:
    low = text.lower()
    return any(re.search(p, low) for p in LISTEN_ONLY_PATTERNS)


def asks_for_help(text: str) -> bool:
    low = text.lower()
    return any(re.search(p, low) for p in HELP_PATTERNS)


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
        return {"reply": CRISIS_REPLY, "mode": "safety", "topic": "crisis", "end": True}

    seed = _seed(text, turn)

    if wants_listen_only(text):
        return {"reply": _pick(LISTEN_ACK, seed), "mode": "rules", "topic": "general", "end": False}

    if asks_for_help(text):
        return {"reply": _pick(GUIDE_OPENERS, seed), "mode": "rules", "topic": detect_topic(text), "end": False}

    topic = detect_topic(text)
    pool = REFLECTIONS.get(topic, REFLECTIONS["general"])
    reply = _pick(pool, seed)

    # Ask at most one gentle question, and never after every turn.
    if turn % 2 == 1:
        reply = f"{reply} {_pick(QUESTIONS, seed + 3)}"

    # Never repeat the exact previous line.
    previous = ""
    for msg in reversed(history):
        if msg.get("role") == "assistant":
            previous = (msg.get("content") or "").strip()
            break
    if previous and reply.startswith(previous[:40]):
        reply = _pick(pool, seed + 1)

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
