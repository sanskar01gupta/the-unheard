"""Deterministic, keyless conversation engine for The Unheard.

The product must boot with zero API keys, so this module is the default
brain. When a DeepSeek key is configured, ``backend.llm`` can upgrade the
reply, but every path here works offline and returns the same shape:

    {"reply": str, "mode": "rules" | "safety", "topic": str, "end": bool}
"""

from __future__ import annotations

import re
import zlib
from typing import Any, Dict, List, Optional, Tuple

from . import emotion

CRISIS_PATTERNS = [
    r"\bkill myself\b", r"\bkilling myself\b", r"\bsuicide\b", r"\bsuicidal\b",
    r"\bend my life\b", r"\bend it all\b", r"\bwant to die\b", r"\bwanna die\b",
    r"\bno reason to (?:keep )?liv(?:e|ing)\b",
    r"\bi (?:don'?t|do not) want to (?:live|be alive)\b",
    r"\bbetter off dead\b", r"\bhang myself\b",
    r"\bcut myself\b", r"\bself harm\b", r"\bharm myself\b",
    r"\bkhudkhushi\b", r"\batmahatya\b", r"\bkhud ko (?:maar|nuksan)\b",
    r"\bmarna chaht[ai]\b", r"\bmujhe marna hai\b", r"\bmar jaunga\b",
    r"\bmar jaungi\b", r"\bmar jana chaht[ai]\b",
    r"\bjeena nahi chaht[ai]\b", r"\bkhatam kar(?:na|na chaht[ai])?\b",
    r"\bjaan dena\b", r"\bjaan de (?:dunga|dungi)\b",
    r"\bi have a plan to (?:kill myself|end my life|die|hurt myself)\b",
    r"\bi(?:'ve| have) planned (?:my )?(?:suicide|death)\b",
    r"\bi(?:'m| am) not safe\b", r"\bi don'?t want to be here anymore\b",
    r"\bgoodbye forever\b", r"\bthis is my last (?:message|goodbye)\b",
    r"\b(?:took|taking) (?:pills|an overdose)\b", r"\boverdose\b",
    r"\bsomeone is threatening me\b", r"\b(?:he|she|they) has a gun\b",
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
    r"\bheart attack\b", r"\bchest pain\b", r"\bstroke\b", r"\bseizure\b",
    r"\bhearing voices\b", r"\bhallucinat", r"\bcancer\b", r"\bpassed out\b",
]

# Disclosures of violence or abuse. The reply stays warm and non-clinical, does
# not ask for detail, and points to real human support. It is never sent to a
# model and never suggests the person caused it.
SENSITIVE_PATTERNS = [
    r"\b(?:he|she|they|someone|my \w+) (?:hits|hit|beats|beat|hurts|hurt) me\b",
    r"\b(?:physically|sexually|emotionally) (?:abused|abuse|assaulted|assault)\b",
    r"\bdomestic (?:violence|abuse)\b", r"\bsexual assault\b", r"\braped?\b",
    r"\bmolest(?:ed|ation|ing)?\b", r"\bharass(?:ed|ment|ing)\b",
    r"\b(?:marital|date) rape\b", r"\bstoned? me\b",
    r"\bmaar peet\b", r"\bmaar(?:ta|ti) hai\b", r"\bgaali(?:yan)? deta\b",
    r"\bchhedkhani\b", r"\bgalat kaam\b",
]

SENSITIVE_REPLY = (
    "I'm glad you trusted me with this. What happened is not your fault, and you "
    "don't have to share details you don't want to. Please tell someone you trust, "
    "or call Tele-MANAS on 14416 (free, 24x7, Government of India) or KIRAN on "
    "1800-599-0019. If you are in immediate danger, call 112. I'm still here with you."
)

CRISIS_REPLY = (
    "I'm really glad you told me. I want to ask directly: are you thinking about "
    "ending your life, and are you safe right now? You deserve real human support. "
    "Please call Tele-MANAS at 14416 (free, 24x7, Government of India), or KIRAN at "
    "1800-599-0019. If you're in immediate danger, call 112 now. Please also reach "
    "out to your nearest family member or a trusted friend. I'm still here with you."
)

MEDICAL_REPLY = (
    "I'm here to listen, but this sounds like something a medical professional should hear. "
    "Please call Tele-MANAS on 14416 (free, 24x7, Government of India) or KIRAN on "
    "1800-599-0019 for the right support. If this feels urgent or dangerous, call 112 now. "
    "I'm still here if you want to keep talking."
)

# Ordered: the first match wins, so specific topics come before general ones.
TOPICS: List[Tuple[str, str, List[str]]] = [
    ("selfworth", "how you see yourself", [
        "useless", "failure", "not good enough", "worthless", "hate myself",
        "loser", "burden", "disappointment", "fraud", "imposter",
        "nalayak", "bekaar", "khud se nafrat", "kisi kaam ka nahi",
    ]),
    ("marriage", "your relationship", [
        "wife", "marriage", "married", "spouse", "partner", "divorce",
        "girlfriend", "relationship", "she doesn't", "she does not",
        "biwi", "patni", "rishta", "shaadi", "breakup", "relationship",
    ]),
    ("fatherhood", "being a father", [
        "my kid", "my son", "my daughter", "my child", "my children",
        "parenting", "as a father", "being a dad",
        "bachcha", "bachche", "beta", "beti", "papa ban",
    ]),
    ("work", "work", [
        "office", "job", "boss", "manager", "colleague", "deadline", "client", "promotion", "salary",
        "work", "career", "meeting", "layoff", "startup", "business", "team", "workplace",
        "company", "project", "target", "appraisal",
        "naukri", "kaam", "daftar", "sahab", "promotion",
    ]),
    ("money", "money", [
        "money", "loan", "emi", "debt", "rent", "financial", "savings",
        "expenses", "broke", "paisa", "udhar", "karza", "kharcha",
    ]),
    ("family", "family", [
        "family", "mother", "mom", "father", "dad", "parents", "brother",
        "sister", "in-laws", "home", "parivar", "maa", "bhai", "behen", "ghar",
    ]),
    ("friendship", "your friendships", [
        "friend", "friends", "friendship", "buddy", "yaar", "dost", "dosti",
    ]),
    ("study", "studies", [
        "exam", "exams", "college", "study", "studies", "school", "marks",
        "result", "semester", "course", "padhai", "pariksha",
    ]),
    ("loneliness", "feeling alone", [
        "alone", "lonely", "loneliness", "nobody", "no one", "isolated",
        "empty", "no friends", "unseen", "akela", "akele", "tanhai",
    ]),
    ("sadness", "feeling low", [
        "sad", "crying", "cry", "tearful", "feeling low", "feel low",
        "feels low", "so low", "udaas", "dukhi", "rona",
    ]),
    ("overwhelm", "too much at once", [
        "overwhelmed", "overwhelm", "everything at once", "can't handle",
        "cannot handle", "all at once", "sab kuch",
    ]),
    ("health", "your health", [
        "health", "sleep", "insomnia", "tired", "tiredness", "exhausted",
        "exhaustion", "rest", "rested", "burnout", "burnt out", "drained",
        "panic", "anxiety", "anxious", "stress", "stressed", "body", "pain",
        "bp", "blood pressure", "chest", "sehat", "tabiyat", "neend",
        "thakan", "tension", "chinta",
    ]),
    ("anger", "anger", [
        "angry", "anger", "frustrated", "irritated", "rage", "fight",
        "shouting", "snapped", "gussa", "krodh",
    ]),
    ("future", "the future", [
        "future", "what's next", "whats next", "aage", "kal kya", "settle",
        "abroad", "uncertain", "not sure where life", "life ahead",
        "log kya kahenge", "plan",
    ]),
    ("guilt", "what happened", [
        "hurtful", "lost my temper", "i lost my temper",
        "disappointed in myself", "make things right", "replaying the conversation",
        "i said things i didn't mean", "i said things i did not mean",
    ]),
    ("meaning", "what you want", [
        "nothing feels right", "what i'm doing", "what i am doing",
        "where i'm heading", "where i am heading", "something is missing",
        "supposed to do", "every day feels the same", "purpose", "meaning",
        "direction", "what i actually want",
    ]),
    ("confusion", "the confusion", [
        "confused", "confusion", "confusing", "unclear", "mixed up",
        "don't know what to do", "do not know what to do", "samajh nahi",
    ]),
]

# Warm, spoken acknowledgements. No quoted echoes, no clinical phrasing: a
# friend would say these, not a form. A gentle invitation is added separately
# so the person always has room to keep going.
REFLECTIONS: Dict[str, List[str]] = {
    "selfworth": [
        "That's a harsh way to talk about yourself, and I don't think it's fair to you.",
        "You've been carrying a version of yourself you don't deserve to believe.",
        "I hear how convinced you sound, and I'm not sure that's fair to you.",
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
    "sadness": [
        "Some sadness doesn't need a reason to be real.",
        "That low feeling sounds like it has been sitting with you.",
        "You don't have to justify feeling sad.",
    ],
    "overwhelm": [
        "Everything arriving at once is its own kind of heavy.",
        "It sounds like there is more in front of you than room to hold it.",
        "When too much is happening, even small things can feel impossible.",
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
    "future": [
        "Not knowing what comes next can make today feel unsteady.",
        "It sounds like you're carrying the question of what happens after this.",
        "That kind of uncertainty takes up more room than people realise.",
    ],
    "guilt": [
        "Guilt can show that you care. It doesn't have to become a verdict on you.",
        "It sounds like you're holding yourself to a very hard standard right now.",
        "Replaying it again and again is its own kind of punishment.",
    ],
    "meaning": [
        "A life can look fine from the outside and still feel unanswered inside.",
        "It sounds like the question isn't what you have, but what it is for.",
        "Not knowing what you want is uncomfortable, not proof that something is wrong with you.",
    ],
    "confusion": [
        "Not knowing which way to turn is uncomfortable, not a failure.",
        "It sounds like the pieces are all there, but they don't fit together yet.",
        "Confusion often means something in you is trying to be understood.",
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
    r"stop asking questions", r"don'?t ask questions",
    r"(?:just )?(?:want|wanted) someone to listen",
    r"i just want to be heard", r"i want to be heard",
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
    "sadness": [
        "When did the sadness start feeling heaviest?",
        "What does a low day look like for you?",
        "What do you do with it when it arrives?",
    ],
    "overwhelm": [
        "What is taking up the most room right now?",
        "When did it start feeling like too much?",
        "What could be set down first, even for a moment?",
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
    "future": [
        "What part of the future feels most uncertain right now?",
        "What do you keep imagining might happen next?",
        "What would feeling settled look like for you?",
    ],
    "guilt": [
        "What happened in that moment?",
        "What part of it are you replaying most?",
        "What would accountability look like without punishing yourself?",
    ],
    "meaning": [
        "When did the outside stop matching the inside?",
        "What part of the day feels most empty?",
        "What did you think would feel different?",
    ],
}

# Broad starting points, used only after a silence. They are invitations, not
# assumptions: the person still decides whether any of them fit.
STARTER_TOPICS: List[Tuple[str, str, str]] = [
    ("marriage", "Relationships", "What's been happening in your relationship lately?"),
    ("work", "Work", "What's been happening at work lately?"),
    ("health", "Health", "How have you been feeling in your body lately?"),
    ("family", "Family", "What's been happening at home lately?"),
    ("money", "Money", "What's been happening with money lately?"),
    ("selfworth", "Personal growth", "What part of how you see yourself is on your mind?"),
    ("future", "The future", "What's been on your mind about the future?"),
    ("general", "Something else", "What's on your mind? Start anywhere."),
]

# Each topic gets three non-leading angles. The fourth choice is always
# "Leave it here", handled by the UI, so a drill never traps the person.
TOPIC_CASES: Dict[str, List[Tuple[str, str]]] = {
    "work": [
        ("people", "The people at work"),
        ("pressure", "The pressure itself"),
        ("cost", "What it costs outside work"),
    ],
    "marriage": [
        ("distance", "The distance between you"),
        ("words", "What hasn't been said"),
        ("change", "What has changed"),
    ],
    "family": [
        ("home", "What happens at home"),
        ("role", "The role you carry"),
        ("words", "What you can't say to them"),
    ],
    "friendship": [
        ("moment", "What happened with them"),
        ("distance", "The distance now"),
        ("loss", "What you miss about it"),
    ],
    "money": [
        ("numbers", "The numbers themselves"),
        ("pressure", "The pressure to keep up"),
        ("future", "What it means for later"),
    ],
    "health": [
        ("body", "What your body is doing"),
        ("rest", "What rest would take"),
        ("ignored", "What you've been ignoring"),
    ],
    "study": [
        ("pressure", "The pressure to do well"),
        ("failure", "What happens if you don't"),
        ("people", "What others expect"),
    ],
    "loneliness": [
        ("evenings", "The quiet parts of the day"),
        ("people", "Being around people"),
        ("asking", "What asking for company would take"),
    ],
    "anger": [
        ("moment", "The moment it came up"),
        ("underneath", "What is underneath it"),
        ("after", "What happens afterwards"),
    ],
    "selfworth": [
        ("voice", "Whose voice that is"),
        ("proof", "The proof you hold against yourself"),
        ("cost", "What believing it costs you"),
    ],
    "fatherhood": [
        ("moment", "A moment with your child"),
        ("presence", "What being present would look like"),
        ("carry", "What you don't want to pass on"),
    ],
    "future": [
        ("next", "The next step"),
        ("fear", "What you're afraid of"),
        ("want", "What you actually want"),
    ],
    "guilt": [
        ("moment", "The moment itself"),
        ("responsibility", "What is yours to repair"),
        ("mercy", "The judgment you are adding"),
    ],
    "meaning": [
        ("outside", "How it looks from outside"),
        ("missing", "What feels missing"),
        ("want", "What you actually want"),
    ],
    "sadness": [
        ("weight", "The weight itself"),
        ("reason", "What might be underneath it"),
        ("care", "What care would look like"),
    ],
    "overwhelm": [
        ("loudest", "What is loudest right now"),
        ("load", "What you are carrying"),
        ("first", "What could come first"),
    ],
    "confusion": [
        ("pieces", "The pieces that don't fit"),
        ("choice", "The choice underneath"),
        ("fear", "What you're afraid of getting wrong"),
    ],
    "general": [
        ("happened", "Something that happened"),
        ("replay", "Something you keep replaying"),
        ("unsaid", "Something you haven't said yet"),
    ],
}

WHY_QUESTIONS: List[str] = [
    "Why does that matter to you?",
    "And why does that matter?",
    "What makes that important to you?",
    "Why does it stay with you?",
    "And why is that hard to let go of?",
    "What would it mean if that stayed the same?",
    "Why does that matter to you now?",
]

END_PATTERNS = [
    r"\bi(?:'m| am) (?:done|finished)\b(?!\s+with)",
    r"\bthat(?:'s| is) all\b(?!\s+(?:i|we|you)\s+(?:know|have|remember|can))",
    r"\bthat(?:'s| is) all for (?:today|now)\b",
    r"\bi (?:don't|do not) want to (?:talk|continue|keep talking)(?!\s+about)\b",
    r"\bi (?:don't|do not) have anything else\b",
    r"\bi have nothing (?:else|more) (?:to say|left)\b",
    r"\b(?:let(?:'s| us)|i want to) (?:stop|end|finish)\b",
    r"\b(?:stop|end) (?:here|now|this|the conversation)\b",
    r"\bleave it here\b",
    r"\b(?:bas|band) karo\b",
    r"\bab bas\b",
    r"\bmain (?:nahi|aur nahi) bolna\b",
]

EVASIVE_PATTERNS = [
    r"^\s*(?:i\s+)?(?:don'?t|do not) know\s*[.!?]*$",
    r"^\s*(?:i\s+)?(?:don'?t|do not) know (?:what|how) to (?:say|answer)\b",
    r"^\s*(?:i'?m|i am)?\s*not sure\s*[.!?]*$",
    r"^\s*(?:idk|dunno|no idea|pata nahi)\s*[.!?]*$",
    r"^\s*(?:nothing|kuch nahi)\s*[.!?]*$",
    r"^\s*i (?:can'?t|cannot) (?:explain|say)\b",
    r"^\s*(?:skip|pass|next question)\s*[.!?]*$",
]

REFUSE_PATTERNS = [
    r"\bi (?:don'?t|do not) want to (?:answer|talk about) (?:that|this|it)\b",
    r"\bnot (?:that|this) (?:one|question)\b",
    r"\bskip (?:that|this|it)\b",
    r"\bi'?d rather not\b",
]

CRITIQUE_PATTERNS = [
    r"\byou'?re not understanding\b", r"\byou don'?t understand\b",
    r"\byou are not listening\b", r"\byou'?re not listening\b",
    r"\bscripted responses?\b", r"\bsame response\b",
    r"\bthis feels robotic\b", r"\byou don'?t get it\b",
]

SARCASM_PATTERNS = [
    r"\blife is going wonderfully\b",
    r"\bwhat a great (?:year|day|week)\b",
    r"\bjust great\b.*\b(?:rejection|failed|bad|awful)\b",
    r"\bwonderfully\b.*\b(?:rejection|failed|awful|terrible)\b",
]

TOPIC_CHANGE_PATTERNS = [
    r"\bforget (?:that|it|all that)\b",
    r"\bchange the subject\b",
    r"\bdifferent topic\b",
    r"\btalk about something else\b",
    r"\blet'?s talk about something else\b",
    r"\bcan we talk about something else\b",
    r"\banyway,? (?:let'?s|can we) (?:talk|move)\b",
]

EXPLICIT_SWITCH_PATTERNS = [
    r"\bactually\b", r"\bon second thought\b",
    r"\bi want to talk about\b", r"\blet'?s talk about\b",
    r"\bchange the subject\b", r"\bdifferent topic\b",
    r"\bforget (?:that|it)\b",
]

INCOMPLETE_ENDINGS = {
    "i", "i'm", "im", "i was", "i am", "and", "but", "because", "so",
    "the", "a", "an", "to", "of", "my", "we", "he", "she", "they",
}

CONTRADICTION_POSITIVE = {
    "happy", "fine", "good", "great", "love", "enjoy", "okay", "ok",
    "satisfied", "content", "excited",
}
CONTRADICTION_NEGATIVE = {
    "hate", "terrible", "awful", "miserable", "unhappy", "angry",
    "frustrated", "tired", "drained", "stuck", "bad",
}

OVERWHELM_PATTERNS = [
    r"don'?t know where to start", r"too much", r"everything at once",
    r"overwhelmed", r"can'?t handle", r"can'?t cope", r"all at once",
    r"confused", r"sab kuch", r"samajh nahi", r"kahan se",
]

# Explicit signs that the conversation is getting heavier, not just that the
# person arrived with a difficult feeling. A first "I am overwhelmed" is not an
# escalation; "it is getting worse / I cannot cope" is.
ESCALATION_PATTERNS = [
    r"\b(?:getting|feeling) worse\b",
    r"\bworse than before\b",
    r"\bmaking it worse\b",
    r"\bmore (?:anxious|depressed|scared|afraid|panicked)\b",
    r"\bcan'?t (?:do this|take it|cope|breathe|handle it)\b",
    r"\bi(?:'m| am) falling apart\b",
    r"\bpanick(?:ing|ed)\b",
    r"\bnot helping\b",
    r"\bthis isn'?t helping\b",
    r"\bmaking me feel worse\b",
    r"\bi feel worse\b",
    r"\bi (?:don'?t|do not) want to (?:think|talk) about (?:it|this)\b",
    r"\bwant to (?:stop|quit) (?:talking|this)\b",
    r"\baur (?:kharab|bura) (?:lag|ho)\b",
    r"\bzyada (?:tension|darr)\b",
    r"\bbardasht nahi\b",
]

EMOTION_PATTERNS: List[Tuple[str, List[str]]] = [
    ("overwhelmed", [
        r"too much", r"everything at once", r"can'?t handle", r"overwhelmed",
        r"don'?t know where to start", r"sab kuch", r"kahan se",
    ]),
    ("anxious", [
        r"worried", r"worry", r"scared", r"afraid", r"anxious", r"tension",
        r"chinta", r"nervous", r"what if", r"kal kya",
    ]),
    ("angry", [
        r"angry", r"frustrated", r"irritated", r"rage", r"gussa", r"unfair",
    ]),
    ("sad", [
        r"sad", r"hurt", r"crying", r"cry", r"heavy", r"dukhi", r"low",
    ]),
    ("confused", [
        r"confused", r"confusion", r"confusing", r"unclear", r"mixed up",
        r"don'?t know what to do", r"samajh nahi",
    ]),
    ("ashamed", [
        r"ashamed", r"embarrass", r"failure", r"useless", r"not good enough",
        r"sharam", r"nalayak",
    ]),
    ("lonely", [
        r"alone", r"lonely", r"nobody", r"no one", r"akela", r"tanhai",
    ]),
    ("tired", [
        r"tired", r"exhausted", r"drained", r"burnt out", r"burnout",
        r"thakan", r"neend",
    ]),
    ("numb", [
        r"numb", r"empty", r"nothing", r"don'?t feel", r"hollow",
    ]),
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


def is_sensitive(text: str) -> bool:
    low = text.lower()
    return any(re.search(p, low) for p in SENSITIVE_PATTERNS)


def is_escalating(text: str) -> bool:
    low = (text or "").lower()
    return any(re.search(pattern, low) for pattern in ESCALATION_PATTERNS)


def _safety_followup(text: str, risk: str) -> str:
    """Keep a safety disclosure in a safe lane instead of resuming probing."""
    low = re.sub(r"\s+", " ", (text or "").lower()).strip()
    if risk == "crisis":
        denied = bool(
            re.search(r"\b(?:no|not safe|unsafe|i'?m not|i am not)\b", low)
        )
        affirmed = "safe" in low and not denied
        if affirmed:
            return (
                "I'm really glad you're safe right now. Please stay near someone "
                "you trust, and call Tele-MANAS 14416 if the thoughts return. "
                "If you are ever in immediate danger, call 112. I'm still here."
            )
        if denied:
            return (
                "Thank you for telling me. Please call 112 now if you can, and "
                "stay with someone you trust. Tele-MANAS 14416 is also open day "
                "and night. I'm still here with you."
            )
        return (
            "I'm still here. Please tell me honestly: are you safe right now? "
            "If you are in immediate danger, call 112 now. Tele-MANAS 14416 is "
            "open day and night. Please stay near someone you trust."
        )
    if risk == "medical":
        return (
            "I'm still here with you. Please call Tele-MANAS 14416 for the right "
            "support. If this feels urgent or dangerous, call 112 now. I'm not a "
            "medical professional, and I don't want you to sit with this alone."
        )
    return (
        "I'm still here with you. You don't have to share any more detail than "
        "you want to. Please tell someone you trust, or call Tele-MANAS 14416 or "
        "KIRAN 1800-599-0019. If you are in danger right now, call 112."
    )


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


def _find_term(text: str, term: str) -> List[Tuple[int, int]]:
    """Find a topic term without matching it inside an unrelated word."""
    term = (term or "").lower().strip()
    if not term:
        return []
    if " " in term or any(ord(ch) > 127 for ch in term):
        hits: List[Tuple[int, int]] = []
        start = 0
        while True:
            found = text.find(term, start)
            if found < 0:
                break
            hits.append((found, found + len(term)))
            start = found + len(term)
        return hits

    pattern = re.compile(
        r"(?<![a-z0-9])" + re.escape(term) + r"(?:s|es|ed|ing)?(?![a-z0-9])"
    )
    return [(match.start(), match.end()) for match in pattern.finditer(text)]


def _clause_around(text: str, position: int, limit: int = 70) -> str:
    left = max(
        text.rfind(".", 0, position),
        text.rfind(",", 0, position),
        text.rfind(";", 0, position),
        text.rfind("—", 0, position),
        text.rfind(" - ", 0, position),
    )
    right_candidates = [
        index for index in (
            text.find(".", position),
            text.find(",", position),
            text.find(";", position),
            text.find("—", position),
        ) if index >= 0
    ]
    right = min(right_candidates) if right_candidates else len(text)
    return text[left + 1:right].strip(" .,;:—-")[:limit]


def detect_topics(text: str, history: Optional[List[Dict]] = None) -> List[Dict]:
    """Return the distinct subjects in one message, loudest first.

    This is deliberately transparent: keyword groups give a label and a
    position, and simple salience rules order the list. The person still picks
    which one to open. Nothing is diagnosed and nothing is inferred from a
    topic that was not said.
    """
    clean = re.sub(r"\s+", " ", text or "").strip()
    if not clean:
        return []

    low = " " + clean.lower() + " "
    first_positions: List[int] = []
    found: List[Dict] = []

    for key, label, words in TOPICS:
        positions: List[int] = []
        matched: List[str] = []
        for word in words:
            for start, _end in _find_term(low, word):
                positions.append(max(0, start - 1))
                matched.append(word)
        if not positions:
            continue

        positions = sorted(set(positions))
        first = positions[0]
        first_positions.append(first)
        score = 1
        score += min(len(positions) - 1, 3)
        prefix = low[max(0, first - 24):first]
        if re.search(r"\b(but|though|still|lekin|magar|par)\s*$", prefix):
            score += 3
        window = low[max(0, first - 40):first + 60]
        if re.search(
            r"\b(always|constantly|can'?t stop|cannot stop|scared|worried|"
            r"bahut|hamesha|roz|tension|chinta)\b",
            window,
        ):
            score += 2
        if re.search(r"\b(my|mera|meri|mere)\s+(?:\w+\s+){0,2}$", prefix):
            score += 2

        found.append({
            "key": key,
            "label": label,
            "score": score,
            "position": first,
            "evidence": _clause_around(clean, min(first, len(clean) - 1)),
            "matched": matched[:4],
        })

    if not found:
        return []

    earliest = min(first_positions) if first_positions else 0
    for item in found:
        if item["position"] == earliest:
            item["score"] += 1

    # A clearly named feeling should stay the centre of the sentence, even when
    # it mentions work, family or friends in passing.
    emotion_key = detect_emotion(clean)
    boost = {
        "lonely": "loneliness",
        "tired": "health",
        "angry": "anger",
        "ashamed": "selfworth",
        "sad": "sadness",
        "confused": "confusion",
    }.get(emotion_key)
    if boost:
        for item in found:
            if item["key"] == boost:
                item["score"] += 4

    found.sort(key=lambda item: (-item["score"], item["position"]))
    return found[:4]


def detect_topic(text: str) -> str:
    items = detect_topics(text)
    return items[0]["key"] if items else "general"


def detect_emotion(text: str) -> str:
    low = (text or "").lower()
    best = ""
    best_hits = 0
    for name, patterns in EMOTION_PATTERNS:
        hits = sum(1 for pattern in patterns if re.search(pattern, low))
        if hits > best_hits:
            best = name
            best_hits = hits
    return best


def is_overwhelmed(text: str) -> bool:
    low = (text or "").lower()
    return any(re.search(pattern, low) for pattern in OVERWHELM_PATTERNS)


def wants_end(text: str) -> bool:
    low = re.sub(r"\s+", " ", (text or "").lower()).strip()
    return any(re.search(pattern, low) for pattern in END_PATTERNS)


def is_evasive(text: str) -> bool:
    low = re.sub(r"\s+", " ", (text or "").lower()).strip()
    if "where to start" in low or "kahan se" in low:
        return False
    return any(re.search(pattern, low) for pattern in EVASIVE_PATTERNS)


def refuses_question(text: str) -> bool:
    low = re.sub(r"\s+", " ", (text or "").lower()).strip()
    return any(re.search(pattern, low) for pattern in REFUSE_PATTERNS)


def is_critique(text: str) -> bool:
    low = re.sub(r"\s+", " ", (text or "").lower()).strip()
    return any(re.search(pattern, low) for pattern in CRITIQUE_PATTERNS)


def is_sarcastic(text: str) -> bool:
    low = re.sub(r"\s+", " ", (text or "").lower()).strip()
    return any(re.search(pattern, low) for pattern in SARCASM_PATTERNS)


def is_why_question(text: str) -> bool:
    low = re.sub(r"\s+", " ", (text or "").lower()).strip()
    return bool(
        re.match(
            r"^why(?:\s+(?:is that|do you ask|are you asking|does that matter))?\s*\?*$",
            low,
        )
    )


def is_topic_change(text: str) -> bool:
    low = re.sub(r"\s+", " ", (text or "").lower()).strip()
    return any(re.search(pattern, low) for pattern in TOPIC_CHANGE_PATTERNS)


def is_explicit_switch(text: str) -> bool:
    low = re.sub(r"\s+", " ", (text or "").lower()).strip()
    return any(re.search(pattern, low) for pattern in EXPLICIT_SWITCH_PATTERNS)


def looks_incomplete(text: str) -> bool:
    clean = re.sub(r"\s+", " ", (text or "").strip().lower())
    if not clean:
        return False
    if clean.endswith(("...", "…")):
        return True
    words = WORD_RE.findall(clean)
    if not words:
        return False
    return " ".join(words[-2:]) in INCOMPLETE_ENDINGS or words[-1] in {
        "to", "and", "but", "because", "so", "the", "a", "an", "of", "my",
    }


def _stance(text: str) -> str:
    words = set(WORD_RE.findall((text or "").lower()))
    positive = len(words & CONTRADICTION_POSITIVE)
    negative = len(words & CONTRADICTION_NEGATIVE)
    if positive > negative:
        return "positive"
    if negative > positive:
        return "negative"
    return ""


def _last_stance_for_user(history: List[Dict], topic: str) -> str:
    if not topic:
        return ""
    for message in reversed(history or []):
        if message.get("role") != "user":
            continue
        text = message.get("content") or ""
        if detect_topic(text) == topic:
            stance = _stance(text)
            if stance:
                return stance
            return ""
    return ""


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


TOPIC_OPEN_QUESTIONS: Dict[str, List[str]] = {
    "work": [
        "What's been happening at work lately?",
        "What part of work is on your mind most right now?",
    ],
    "marriage": [
        "What's been happening in your relationship lately?",
        "What part of that relationship is on your mind?",
    ],
    "family": [
        "What's been happening at home lately?",
        "What part of family is on your mind most?",
    ],
    "friendship": [
        "What's been happening with your friend lately?",
        "What part of that friendship is on your mind?",
    ],
    "money": [
        "What's been happening with money lately?",
        "Which money worry keeps coming back?",
    ],
    "health": [
        "How have you been feeling in your body lately?",
        "What part of your health is on your mind?",
    ],
    "study": [
        "What's been happening with your studies lately?",
        "What part of the pressure is weighing on you?",
    ],
    "loneliness": [
        "When has the loneliness been loudest lately?",
        "What does an ordinary evening look like for you?",
    ],
    "sadness": [
        "When did the sadness start feeling heaviest?",
        "What has been sitting with you most?",
    ],
    "overwhelm": [
        "What feels like too much right now?",
        "What is taking up the most room?",
    ],
    "anger": [
        "What happened just before the anger came up?",
        "Where does the anger usually land?",
    ],
    "selfworth": [
        "What's been making you talk to yourself this way?",
        "When did you begin believing that about yourself?",
    ],
    "fatherhood": [
        "What's been hardest about being a father lately?",
        "What moment with your child is staying with you?",
    ],
    "future": [
        "What part of the future feels most uncertain right now?",
        "What do you keep imagining might happen next?",
    ],
    "guilt": [
        "What happened, and what part of it is yours to repair?",
        "What are you saying to yourself about it right now?",
    ],
    "meaning": [
        "What feels missing, even though the outside looks okay?",
        "When did you start feeling like something was off?",
    ],
    "confusion": [
        "What part of this feels most unclear right now?",
        "What are the pieces you are trying to fit together?",
    ],
    "general": [
        "What's been on your mind? Start anywhere.",
        "Where would you like to begin?",
    ],
}


def _blank_conversation() -> Dict:
    return {
        "phase": "ready",
        "active_topic": "",
        "pending_topics": [],
        "explored_topics": [],
        "depth": 0,
        "why_count": 0,
        "drill": False,
        "drill_case": "",
        "close_offered": False,
        "emotion": "",
        "clarify": False,
        "followup": True,
        "pause_offered": False,
        "escalations": 0,
        "next_count": 0,
        "language": "",
        "risk": "",
    }


def _clean_topic(value: Any) -> str:
    key = str(value or "").strip()
    if not key:
        return ""
    if key in ("general",) or any(k == key for k, _label, _words in TOPICS):
        return key
    return ""


def _normalise_conversation(
    conversation: Optional[Dict],
    history: Optional[List[Dict]],
    turn: int,
) -> Dict:
    state = _blank_conversation()
    supplied = isinstance(conversation, dict)

    if supplied:
        state["phase"] = str(conversation.get("phase") or "listening")
        state["active_topic"] = _clean_topic(conversation.get("active_topic"))
        pending = conversation.get("pending_topics")
        if isinstance(pending, list):
            state["pending_topics"] = [
                key for key in (_clean_topic(item) for item in pending)
                if key and key != "general" and key != state["active_topic"]
            ][:6]
        explored = conversation.get("explored_topics")
        if isinstance(explored, list):
            state["explored_topics"] = [
                key for key in (_clean_topic(item) for item in explored)
                if key and key != "general"
            ][:8]
        try:
            state["depth"] = max(0, min(int(conversation.get("depth") or 0), 5))
        except (TypeError, ValueError):
            state["depth"] = 0
        try:
            state["why_count"] = max(0, min(int(conversation.get("why_count") or 0), 8))
        except (TypeError, ValueError):
            state["why_count"] = 0
        state["drill"] = bool(conversation.get("drill"))
        state["drill_case"] = str(conversation.get("drill_case") or "")
        state["close_offered"] = bool(conversation.get("close_offered"))
        state["emotion"] = str(conversation.get("emotion") or "")
        state["clarify"] = bool(conversation.get("clarify"))
        state["followup"] = bool(conversation.get("followup", True))
        state["pause_offered"] = bool(conversation.get("pause_offered"))
        try:
            state["escalations"] = max(0, min(int(conversation.get("escalations") or 0), 9))
        except (TypeError, ValueError):
            state["escalations"] = 0
        try:
            state["next_count"] = max(0, min(int(conversation.get("next_count") or 0), 20))
        except (TypeError, ValueError):
            state["next_count"] = 0
        state["language"] = str(conversation.get("language") or "")
        risk = str(conversation.get("risk") or "")
        state["risk"] = risk if risk in ("crisis", "medical", "sensitive") else ""
        return state

    # Older clients do not send state. Derive a safe one from the transcript.
    for message in reversed(history or []):
        if message.get("role") != "user":
            continue
        key = detect_topic(message.get("content") or "")
        if key != "general":
            state["active_topic"] = key
            break
    state["phase"] = "listening" if state["active_topic"] else "ready"
    state["depth"] = max(0, min(int(turn or 0), 5))
    return state


def _add_pending(state: Dict, keys: List[str]) -> List[str]:
    added: List[str] = []
    active = state.get("active_topic") or ""
    for key in keys:
        key = _clean_topic(key)
        if not key or key == "general" or key == active:
            continue
        if key in state["pending_topics"]:
            continue
        state["pending_topics"].append(key)
        added.append(key)
    state["pending_topics"] = state["pending_topics"][:6]
    return added


def _label_list(keys: List[str]) -> str:
    labels = [topic_label(key) for key in keys if key]
    if not labels:
        return "what's been on your mind"
    if len(labels) == 1:
        return labels[0]
    if len(labels) == 2:
        return f"{labels[0]} and {labels[1]}"
    return ", ".join(labels[:-1]) + f", and {labels[-1]}"


def _pick_fresh(items: List[str], seed: int, previous: str = "") -> str:
    for offset in range(len(items)):
        candidate = items[(seed + offset) % len(items)]
        if previous and candidate in previous:
            continue
        return candidate
    return items[seed % len(items)]


def _topic_open_question(topic: str, seed: int, previous: str) -> str:
    pool = TOPIC_OPEN_QUESTIONS.get(topic) or TOPIC_OPEN_QUESTIONS["general"]
    return _pick_fresh(pool, seed, previous)


def _cases_for(topic: str) -> List[Dict]:
    rows = TOPIC_CASES.get(topic) or TOPIC_CASES["general"]
    return [{"id": case_id, "label": label} for case_id, label in rows]


def _public_topics(items: List[Dict]) -> List[Dict]:
    return [
        {
            "key": item.get("key") or "general",
            "label": item.get("label") or topic_label(item.get("key") or "general"),
            "score": int(item.get("score") or 0),
            "evidence": item.get("evidence") or "",
        }
        for item in items
    ]


def _out(
    reply: str,
    state: Dict,
    *,
    action: str = "explore",
    mode: str = "rules",
    end: bool = False,
    topics: Optional[List[Dict]] = None,
    cases: Optional[List[Dict]] = None,
    llm_allowed: bool = False,
    end_reason: str = "",
) -> Dict:
    if (
        state.get("language") == "hinglish"
        and mode != "safety"
        and reply
        and not reply.startswith(("Yaar,", "Samajh", "Theek"))
    ):
        prefix = HINGLISH_PREFIXES[zlib.crc32(reply.encode("utf-8")) % len(HINGLISH_PREFIXES)]
        reply = prefix + reply

    payload: Dict = {
        "reply": reply,
        "mode": mode,
        "topic": state.get("active_topic") or "general",
        "end": bool(end),
        "action": action,
        "phase": state.get("phase") or "listening",
        "emotion": state.get("emotion") or "",
        "pending_topics": list(state.get("pending_topics") or []),
        "topic_labels": {key: label for key, label, _words in TOPICS},
        "conversation": dict(state),
        "llm_allowed": bool(llm_allowed),
    }
    if topics is not None:
        payload["topics"] = _public_topics(topics)
    if cases:
        payload["cases"] = cases
    if end_reason:
        payload["end_reason"] = end_reason
    return payload


def _inventory_reply(keys: List[str], overwhelmed: bool = False) -> str:
    labels = _label_list(keys)
    if len(keys) == 2:
        return (
            f"I hear two things at once — {labels}. "
            "Which one feels loudest right now?"
        )
    if overwhelmed:
        return (
            f"That's a lot to hold at once. I heard {labels}. "
            "Which one feels loudest right now?"
        )
    return (
        f"I heard a few things on your mind — {labels}. That's a lot at once. "
        "Which one feels loudest right now?"
    )


def _park_line(keys: List[str]) -> str:
    if not keys:
        return ""
    if len(keys) == 1:
        return f"I also heard {topic_label(keys[0])} — I'll keep it here."
    return f"I also heard {_label_list(keys)} — I'll keep those here."


def _open_topic(
    state: Dict,
    key: str,
    seed: int,
    previous: str,
    *,
    starter: bool = False,
    old_topic: str = "",
) -> str:
    if starter:
        pool = [question for topic_key, _label, question in STARTER_TOPICS if topic_key == key]
        question = _pick_fresh(pool or TOPIC_OPEN_QUESTIONS["general"], seed, previous)
        return f"Okay. {question}"

    question = _topic_open_question(key, seed, previous)
    remaining = list(state.get("pending_topics") or [])
    if old_topic and old_topic != key:
        lead = f"Okay, let's move to {topic_label(key)}."
        park = f"I'll keep {topic_label(old_topic)} here."
        return f"{lead} {park} {question}"
    if remaining:
        return (
            f"Okay. Let's stay with {topic_label(key)}. "
            f"I'll keep {_label_list(remaining)} here. {question}"
        )
    return f"Okay. Let's stay with {topic_label(key)}. {question}"


def _bridge_reply(state: Dict, seed: int, pending: List[str]) -> str:
    active = state.get("active_topic") or "general"
    if pending:
        parked = _label_list(pending)
        parked = parked[:1].upper() + parked[1:]
        return (
            f"We've been with {topic_label(active)} for a while. "
            f"{parked} {'are' if len(pending) > 1 else 'is'} still here. "
            "Do you want to go to one, stay here, or stop?"
        )
    if seed % 2:
        return (
            f"We've been with {topic_label(active)} for a while. "
            "We can stay a little longer, or stop here. What feels right?"
        )
    return (
        f"We've reached a quieter place with {topic_label(active)}. "
        "We can stop here, or stay a little longer."
    )


def _continue_topic(
    state: Dict,
    seed: int,
    previous: str,
    *,
    park_keys: Optional[List[str]] = None,
    text: str = "",
) -> Dict:
    topic = state.get("active_topic") or "general"
    # A close is offered after several real steps, and only when the person's
    # reply is winding down. A long, still-unfolding answer is never cut across.
    winding_down = len(WORD_RE.findall(text or "")) <= 9
    if (
        state.get("depth", 0) >= 5
        and not state.get("close_offered")
        and winding_down
    ):
        state["close_offered"] = True
        state["phase"] = "exploration"
        return _out(
            _bridge_reply(state, seed, state.get("pending_topics") or []),
            state,
            action="offer_close",
            cases=_cases_for(topic),
        )
    if state.get("depth", 0) >= 5:
        # They chose to keep going after the offer. Do not loop the same offer.
        state["depth"] = 4

    depth_cap = 2 if state.get("pause_offered") else 5
    state["depth"] = min(int(state.get("depth") or 0) + 1, depth_cap)
    state["clarify"] = False
    state["followup"] = True
    reflection = _pick_fresh(REFLECTIONS.get(topic, REFLECTIONS["general"]), seed, previous)
    follow = _depth_question(topic, state["depth"], seed + 3, previous)
    if park_keys:
        park = _park_line(park_keys)
        reply = f"{reflection} {park} {follow}"
    else:
        reply = f"{reflection} {follow}" if follow and follow not in reflection else reflection
    state["phase"] = "exploration"
    return _out(
        reply,
        state,
        action="explore",
        cases=_cases_for(topic),
        llm_allowed=True,
    )


def _switch_topic(
    state: Dict,
    key: str,
    seed: int,
    previous: str,
    *,
    starter: bool = False,
    order: Optional[List[str]] = None,
) -> Dict:
    old_topic = state.get("active_topic") or ""
    if old_topic and old_topic != key:
        if old_topic not in state["explored_topics"]:
            state["explored_topics"].append(old_topic)
        if old_topic not in state["pending_topics"]:
            state["pending_topics"].append(old_topic)
    state["pending_topics"] = [
        item for item in state["pending_topics"] if item and item != key
    ]
    if order:
        # The person's own order is the priority. Anything not in their list
        # (for example the subject they just left) stays at the end.
        wanted = []
        for item in order:
            clean = _clean_topic(item)
            if clean and clean != key and clean not in wanted:
                wanted.append(clean)
        state["pending_topics"] = [
            item for item in wanted if item in state["pending_topics"]
        ] + [item for item in state["pending_topics"] if item not in wanted]
    state["pending_topics"] = state["pending_topics"][:6]
    state["active_topic"] = key
    state["depth"] = 0
    state["why_count"] = 0
    state["drill"] = False
    state["drill_case"] = ""
    state["close_offered"] = False
    state["clarify"] = False
    state["followup"] = True
    state["phase"] = "exploration"

    reply = _open_topic(
        state,
        key,
        seed,
        previous,
        starter=starter,
        old_topic=old_topic,
    )
    return _out(
        reply,
        state,
        action="switch" if old_topic and old_topic != key else "topic_selected",
        cases=_cases_for(key),
        llm_allowed=False,
    )


def _end_reply(state: Dict, reason: str, history: List[Dict]) -> Dict:
    has_spoken = any(
        (message.get("content") or "").strip()
        for message in history
        if message.get("role") == "user"
    )
    state["phase"] = "closing"
    state["drill"] = False
    state["followup"] = False
    state["clarify"] = False
    if reason == "drill_complete":
        reply = (
            "That's seven questions, and we can leave it there. "
            "Thank you for staying with it."
        )
    elif has_spoken:
        reply = "Okay. Let's leave it here. Thank you for saying what you did."
    else:
        reply = "Okay. We can leave it here. The door stays open."
    return _out(reply, state, action="close", end=True, end_reason=reason)


def _handle_control(
    control: Dict,
    state: Dict,
    seed: int,
    previous: str,
    history: List[Dict],
) -> Dict:
    kind = str(control.get("type") or "").strip()

    if kind in ("leave", "end", "stop"):
        return _end_reply(state, "requested", history)

    if kind == "free":
        state["active_topic"] = ""
        state["pending_topics"] = []
        state["depth"] = 0
        state["phase"] = "listening"
        return _out(
            "Okay. Go wherever you want. I'll follow.",
            state,
            action="talk_free",
        )

    if kind in ("select_topic", "starter", "next_topic"):
        key = _clean_topic(control.get("topic"))
        if not key and state.get("pending_topics"):
            key = state["pending_topics"][0]
        if not key:
            key = "general"
        order = control.get("order")
        return _switch_topic(
            state,
            key,
            seed,
            previous,
            starter=(kind == "starter"),
            order=order if isinstance(order, list) else None,
        )

    if kind == "cases":
        topic = _clean_topic(control.get("topic")) or state.get("active_topic") or "general"
        state["phase"] = "topic_selection"
        return _out(
            "Which of these feels closest right now?",
            state,
            action="cases",
            cases=_cases_for(topic),
        )

    if kind in ("next_question", "next"):
        topic = state.get("active_topic") or "general"
        state["next_count"] = int(state.get("next_count") or 0) + 1

        if state.get("drill"):
            next_count = int(state.get("why_count") or 0) + 1
            if next_count > len(WHY_QUESTIONS):
                state["phase"] = "exploration"
                state["close_offered"] = True
                return _out(
                    "That's the last question. We can leave it here, or stay with "
                    "what you have already said.",
                    state,
                    action="offer_close",
                    cases=_cases_for(topic),
                )
            state["why_count"] = next_count
            state["phase"] = "exploration"
            return _out(
                WHY_QUESTIONS[next_count - 1],
                state,
                action="drill",
                cases=_cases_for(topic),
            )

        if topic == "general":
            state["phase"] = "exploration"
            question = _topic_open_question(
                "general", seed + state["next_count"], previous
            )
            return _out(
                question,
                state,
                action="next_question",
                cases=_cases_for("general"),
            )

        state["phase"] = "exploration"
        state["drill"] = False
        state["close_offered"] = False
        depth_cap = 2 if state.get("pause_offered") else 4
        state["depth"] = min(int(state.get("depth") or 0) + 1, depth_cap)
        question = _depth_question(
            topic,
            state["depth"],
            seed + state["next_count"],
            previous,
        )
        return _out(
            question,
            state,
            action="next_question",
            cases=_cases_for(topic),
        )

    if kind == "drill":
        topic = _clean_topic(control.get("topic")) or state.get("active_topic") or "general"
        case_id = str(control.get("case") or "").strip()
        case_label = ""
        for candidate in TOPIC_CASES.get(topic, TOPIC_CASES["general"]):
            if candidate[0] == case_id:
                case_label = candidate[1]
                break
        state["active_topic"] = topic
        state["pending_topics"] = [
            item for item in state.get("pending_topics", []) if item != topic
        ]
        state["depth"] = 0
        state["drill"] = True
        state["drill_case"] = case_id
        state["why_count"] = 1
        state["clarify"] = False
        state["phase"] = "exploration"
        lead = f"Okay. Let's stay with {case_label.lower()}. " if case_label else "Okay. Let's stay with this. "
        reply = lead + WHY_QUESTIONS[0]
        return _out(reply, state, action="drill", cases=_cases_for(topic))

    return _out(
        "I'm here. Say it however it comes out.",
        state,
        action="pause",
    )


def _handle_evasive(
    state: Dict,
    *,
    refuse: bool,
) -> Dict:
    active = state.get("active_topic") or ""
    if state.get("drill"):
        state["phase"] = "exploration"
        state["clarify"] = True
        return _out(
            "That's okay. We don't have to force an answer. "
            "We can try one more angle, or leave it here.",
            state,
            action="cases",
            cases=_cases_for(active or "general"),
        )
    if active:
        state["phase"] = "exploration"
        state["clarify"] = True
        if refuse:
            reply = (
                f"Okay. We can leave that question. "
                f"Do you want to stay with {topic_label(active)} in another way, or stop here?"
            )
        else:
            reply = (
                "That's okay. No answer needed. "
                f"What's one part of {topic_label(active)} you can say without solving it?"
            )
        return _out(
            reply,
            state,
            action="offer_close" if refuse else "clarify",
            cases=_cases_for(active),
        )
    if refuse:
        state["phase"] = "listening"
        return _out(
            "Okay. We can leave that question. Do you want to talk about something else, or stop here?",
            state,
            action="offer_close",
        )
    state["phase"] = "topic_selection"
    state["clarify"] = True
    return _out(
        "That's okay. We don't have to name it yet. Which of these feels closest?",
        state,
        action="cases",
        cases=_cases_for("general"),
    )


def _normalise_text(text: str) -> str:
    return re.sub(r"[^a-z0-9\u0900-\u097F ]+", "", (text or "").lower()).strip()


def _is_repeat(text: str, history: List[Dict]) -> bool:
    current = _normalise_text(text)
    if not current:
        return False
    for message in reversed(history):
        if message.get("role") != "user":
            continue
        previous = _normalise_text(message.get("content") or "")
        return bool(previous) and previous == current
    return False


def respond(
    text: str,
    profile: Optional[Dict] = None,
    history: Optional[List[Dict]] = None,
    turn: int = 0,
    conversation: Optional[Dict] = None,
    control: Optional[Dict] = None,
) -> Dict:
    """Return the next thing The Unheard says.

    The server stays stateless. The browser sends back the small conversation
    state it received last time: active topic, parked topics, per-section depth,
    and whether a seven-question drill is running.
    """
    profile = profile or {}
    history = history or []
    text = (text or "").strip()
    state = _normalise_conversation(conversation, history, turn)
    language = str((profile or {}).get("language") or "").strip().lower()
    if language:
        state["language"] = language
    elif re.search(
        r"\b(?:yaar|pata nahi|nahi|hai|hoon|ho gaya|bahut|thak|tension|chinta)\b",
        text.lower(),
    ):
        state["language"] = "hinglish"
    seed = _seed(text or "quiet", turn)
    previous = _last_assistant(history)

    if isinstance(control, dict) and control.get("type"):
        return _handle_control(control, state, seed, previous, history)

    if not text:
        state["phase"] = "listening"
        return _out("I'm here. Take your time.", state, action="pause")

    # Safety always wins. These replies are never sent to a model and never end
    # the conversation on the person's behalf.
    if is_crisis(text):
        state["phase"] = "listening"
        state["risk"] = "crisis"
        return _out(CRISIS_REPLY, state, action="safety", mode="safety")
    if is_medical(text):
        state["phase"] = "listening"
        state["risk"] = "medical"
        return _out(MEDICAL_REPLY, state, action="safety", mode="safety")
    if is_sensitive(text):
        state["phase"] = "listening"
        state["risk"] = "sensitive"
        return _out(SENSITIVE_REPLY, state, action="safety", mode="safety")

    if wants_end(text):
        return _end_reply(state, "requested", history + [{"role": "user", "content": text}])

    # Once a safety disclosure happens, do not slip back into ordinary probing.
    if state.get("risk"):
        state["phase"] = "listening"
        return _out(
            _safety_followup(text, state["risk"]),
            state,
            action="safety",
            mode="safety",
        )

    if is_why_question(text):
        state["phase"] = "exploration"
        return _out(
            "I don't want to put an answer in your mouth. What do you think is "
            "underneath it?",
            state,
            action="clarify",
        )

    if is_critique(text):
        state["phase"] = "listening"
        return _out(
            "You're right to call that out. I missed what you needed. "
            "What would feel more useful right now?",
            state,
            action="repair",
        )

    if is_topic_change(text):
        state["active_topic"] = ""
        state["pending_topics"] = []
        state["depth"] = 0
        state["phase"] = "listening"
        return _out(
            "Okay. We can leave that. What would you like to talk about instead?",
            state,
            action="choice",
        )

    if is_sarcastic(text):
        state["phase"] = "listening"
        return _out(
            "That sounds like it has been a hard year, even if you're saying it "
            "with a joke. Did I read that right?",
            state,
            action="clarify",
        )

    # If the conversation is getting heavier, stop drilling and offer a way
    # out. The existing frontend already knows how to render offer_close.
    if is_escalating(text):
        state["escalations"] = int(state.get("escalations") or 0) + 1
        state["drill"] = False
        state["why_count"] = 0
        state["depth"] = min(int(state.get("depth") or 0), 2)
        state["close_offered"] = True
        state["phase"] = "paused"
        if not state.get("pause_offered"):
            state["pause_offered"] = True
            return _out(
                "That sounds like it is getting heavier. We can pause here, "
                "change direction, or stop. You don't have to keep going.",
                state,
                action="offer_close",
            )
        return _out(
            "I'm still here. We don't have to go deeper. We can stay with what "
            "you have already said, or stop whenever you want.",
            state,
            action="pause",
        )

    if is_greeting(text):
        state["phase"] = "listening"
        return _out(_pick(GREETING_REPLIES, seed), state, action="greeting")
    if is_small_talk(text):
        state["phase"] = "listening"
        return _out(_pick(SMALL_TALK_REPLIES, seed), state, action="greeting")

    if is_filler(text):
        state["phase"] = "listening"
        state["clarify"] = True
        has_context = any(
            message.get("role") == "user" and not is_filler(message.get("content") or "")
            for message in history
        )
        reply = (
            "I'm listening. Say a little more, in your own words."
            if has_context
            else _profile_context_question(profile, seed)
        )
        return _out(reply, state, action="clarify")

    focus = focus_phrase(text, history)

    if wants_listen_only(text):
        state["phase"] = "listening"
        reply = (
            "Okay. I'm listening. Take as long as you need with it."
            if focus
            else _pick(LISTEN_ACK, seed)
        )
        return _out(reply, state, action="listen")

    if asks_for_help(text):
        state["phase"] = "exploration"
        reply = (
            "I won't hand you a checklist. Let's stay with this together — what part feels stuck?"
            if focus
            else "I can stay with this with you. What part feels hardest right now?"
        )
        return _out(reply, state, action="clarify")

    if looks_incomplete(text):
        state["phase"] = "listening"
        state["clarify"] = True
        return _out(
            "I may have missed the end of that. Could you say the last part again?",
            state,
            action="clarify",
        )

    state["emotion"] = detect_emotion(text) or state.get("emotion") or ""

    if refuses_question(text):
        return _handle_evasive(state, refuse=True)
    if is_evasive(text):
        return _handle_evasive(state, refuse=False)

    if state.get("drill"):
        next_count = int(state.get("why_count") or 0) + 1
        if next_count > len(WHY_QUESTIONS):
            return _end_reply(state, "drill_complete", history + [{"role": "user", "content": text}])
        state["why_count"] = next_count
        state["phase"] = "exploration"
        reply = WHY_QUESTIONS[next_count - 1]
        return _out(reply, state, action="drill")

    details = detect_topics(text)
    keys = [item["key"] for item in details]
    active = state.get("active_topic") or ""
    overwhelmed = is_overwhelmed(text)

    if _is_repeat(text, history) and active:
        state["phase"] = "exploration"
        state["depth"] = min(int(state.get("depth") or 0) + 1, 4)
        follow = _depth_question(active, state["depth"], seed + 7, previous)
        state["close_offered"] = False
        return _out(
            f"You've come back to that more than once. It sounds important. {follow}",
            state,
            action="explore",
            cases=_cases_for(active),
            llm_allowed=False,
        )

    if not keys:
        if active:
            return _continue_topic(state, seed, previous, text=text)
        state["phase"] = "listening"
        if len(WORD_RE.findall(text)) >= 6 or overwhelmed:
            return _out(
                "I'm following you. What part of that feels most present right now?",
                state,
                action="clarify",
            )
        return _out(
            _profile_context_question(profile, seed),
            state,
            action="clarify",
        )

    # A new stance on the same subject is worth naming, not smoothing over.
    if active and active in keys:
        current_stance = _stance(text)
        previous_stance = _last_stance_for_user(history, active)
        if current_stance and previous_stance and current_stance != previous_stance:
            state["phase"] = "exploration"
            state["clarify"] = True
            return _out(
                f"Earlier you said something quite different about {topic_label(active)}. "
                "What changed between then and now?",
                state,
                action="clarify",
            )

    if active and active in keys:
        extras = [key for key in keys if key != active]
        newly_parked = _add_pending(state, extras)
        return _continue_topic(
            state,
            seed,
            previous,
            park_keys=newly_parked,
            text=text,
        )

    if active and active not in keys:
        # A passing mention of another subject is not a command to abandon the
        # current one. Keep the active thread and park the new subjects unless
        # the person explicitly asks to change direction.
        if is_explicit_switch(text):
            key = keys[0]
            _add_pending(state, [item for item in keys if item != key])
            return _switch_topic(state, key, seed, previous)
        newly_parked = _add_pending(state, keys)
        return _continue_topic(
            state,
            seed,
            previous,
            park_keys=newly_parked,
            text=text,
        )

    if len(keys) >= 2:
        top_gap = int(details[0].get("score") or 0) - int(details[1].get("score") or 0)
        if top_gap >= 3:
            key = keys[0]
            state["active_topic"] = key
            state["depth"] = 0
            state["phase"] = "exploration"
            _add_pending(state, keys[1:])
            question = _topic_open_question(key, seed + 5, previous)
            reflection = _pick_fresh(REFLECTIONS.get(key, REFLECTIONS["general"]), seed, previous)
            return _out(
                f"{reflection} {question}",
                state,
                action="explore",
                cases=_cases_for(key),
                llm_allowed=True,
            )

    if len(keys) >= 2:
        state["active_topic"] = ""
        state["pending_topics"] = []
        state["depth"] = 0
        state["phase"] = "topic_selection"
        _add_pending(state, keys)
        return _out(
            _inventory_reply(keys, overwhelmed),
            state,
            action="inventory",
            topics=details,
        )

    key = keys[0]
    state["active_topic"] = key
    state["depth"] = 0
    state["clarify"] = False
    state["phase"] = "exploration"
    question = _topic_open_question(key, seed + 5, previous)
    reflection = _pick_fresh(REFLECTIONS.get(key, REFLECTIONS["general"]), seed, previous)
    reply = f"{reflection} {question}"
    return _out(
        reply,
        state,
        action="explore",
        cases=_cases_for(key),
        llm_allowed=True,
    )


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
    sensitive = any(re.search(p, low) for p in SENSITIVE_PATTERNS)
    if not crisis and not medical and not sensitive:
        return None

    if sensitive and not crisis:
        return {
            "title": "You reached out",
            "lines": [
                "What happened is not your fault.",
                "You don't owe anyone the details, and you don't have to carry it alone.",
                "Tele-MANAS 14416 is free and open day and night. KIRAN 1800-599-0019. Call 112 if you are in danger right now.",
            ],
            "mode": "safety",
        }

    if medical and not crisis:
        return {
            "title": "You reached out",
            "lines": [
                "You said something that matters, and you said it here.",
                "This isn't something to sort out alone.",
                "Tele-MANAS 14416 and KIRAN 1800-599-0019 are free and open day and night. They can tell you what support is available.",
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


HINGLISH_PREFIXES = [
    "Yaar, main yahin hoon. ",
    "Samajh raha hoon. ",
    "Theek hai. ",
]

EMOTION_LINES: Dict[str, str] = {
    "overwhelmed": "It sounded like everything was arriving at once.",
    "anxious": "There was a lot of worry in what you said.",
    "angry": "There was anger in it, and something underneath it.",
    "sad": "Some of it sounded painful to say out loud.",
    "ashamed": "You were hard on yourself in what you said.",
    "lonely": "Being alone came up more than once.",
    "tired": "Tiredness ran through what you said.",
    "numb": "Some of it sounded held for a long time.",
    "confused": "Not knowing which way to turn is uncomfortable.",
}

# Cautious language only. These are possibilities to offer back, never labels
# imposed on the person.
UNDERNEATH_LINES: Dict[str, str] = {
    "overwhelmed": "too much arriving at once, with nowhere to put it",
    "anxious": "fear about what might happen next",
    "angry": "something important that has not felt heard",
    "sad": "a loss or disappointment that has not had room",
    "ashamed": "a harsh judgment of yourself",
    "lonely": "wanting to be met and not feeling met",
    "tired": "weariness that has gone on longer than rest can fix",
    "numb": "feelings held at a distance",
    "confused": "not knowing which way to turn",
}


def reflect(
    profile: Optional[Dict] = None,
    history: Optional[List[Dict]] = None,
    conversation: Optional[Dict] = None,
    state_a: Optional[Dict] = None,
    state_b: Optional[Dict] = None,
) -> Dict:
    """One to four grounded observations. No fake insight, no diagnosis."""
    profile = profile or {}
    history = history or []
    user_msgs = [(m.get("content") or "").strip() for m in history if m.get("role") == "user"]
    user_msgs = [m for m in user_msgs if m]

    safety = safety_reflection(history)
    if safety:
        return safety

    emotional_transition = emotion.transition(state_a, state_b)
    has_states = bool(emotional_transition.get("initial") or emotional_transition.get("final"))

    if not user_msgs:
        # Nothing was said, so there is nothing to interpret. The screen shows
        # a quiet note instead of manufacturing insight.
        return {
            "title": "A quiet session",
            "lines": [],
            "quiet": True,
            "topics": [],
            "remaining_topics": [],
            "emotional_transition": emotional_transition if has_states else None,
            "before_after": {
                "initial": emotional_transition.get("initial"),
                "final": emotional_transition.get("final"),
                "transition": emotional_transition["direction"],
                "delta": emotional_transition.get("delta"),
                "what_i_heard": "Nothing was said out loud.",
                "what_might_be_underneath": "There is nothing to interpret today.",
                "what_you_understand_now": "Nothing has to be understood from a silent session.",
            },
            "mode": "rules",
        }

    scores: Dict[str, int] = {}
    order: List[str] = []
    for msg in user_msgs:
        for item in detect_topics(msg):
            key = item["key"]
            if key == "general":
                continue
            if key not in scores:
                scores[key] = 0
                order.append(key)
            scores[key] += int(item.get("score") or 1)

    found = sorted(order, key=lambda key: (-scores.get(key, 0), order.index(key)))[:4]

    # What was opened is not the same as what was mentioned. Keep parked
    # subjects separate so the note never claims they were explored.
    state = conversation if isinstance(conversation, dict) else {}
    active = _clean_topic(state.get("active_topic"))
    explored: List[str] = []
    for key in state.get("explored_topics") or []:
        clean = _clean_topic(key)
        if clean and clean != "general" and clean not in explored:
            explored.append(clean)
    if active and active != "general" and active not in explored:
        explored.append(active)

    pending: List[str] = []
    for key in state.get("pending_topics") or []:
        clean = _clean_topic(key)
        if clean and clean != "general" and clean != active and clean not in pending:
            pending.append(clean)

    summary_keys = explored or found
    title_key = active if active and active != "general" else (summary_keys[0] if summary_keys else "")
    labels = [topic_label(key) for key in summary_keys]
    if labels:
        phrase = _label_list(summary_keys)
        title = "About " + topic_label(title_key)
    else:
        phrase = "what's been on your mind"
        title = "A conversation"

    longest = max(user_msgs, key=len)
    seed = _seed(longest, len(user_msgs))
    joined = " ".join(user_msgs)
    emotion_key = detect_emotion(joined)

    lines: List[str] = []
    if labels:
        lines.append(
            f"You spoke about {phrase}{' today' if explored else ''}."
        )
    if len(WORD_RE.findall(longest)) >= 5:
        lines.append(f'The part that seemed heaviest: "{_snippet(longest)}"')
    if emotion_key and emotion_key in EMOTION_LINES:
        lines.append(EMOTION_LINES[emotion_key])
    # Only name parked subjects that were not already the summary. This avoids
    # saying "you spoke about family, future and work" and then repeating them.
    parked_keys = [key for key in pending if key not in summary_keys]
    if parked_keys:
        plural = len(parked_keys) > 1
        parked = _label_list(parked_keys)
        parked = parked[:1].upper() + parked[1:]
        lines.append(
            f"{parked} {'are' if plural else 'is'} still there. "
            f"{'They' if plural else 'It'} can wait for another conversation."
        )
    if len(lines) < 4:
        lines.append(
            f"One thing still open: {_pick(REFLECT_QUESTIONS, seed)}. "
            "No need to solve it today."
        )

    initial = emotional_transition.get("initial")
    final = emotional_transition.get("final")
    final_feelings = set((final or {}).get("feelings") or [])

    if labels:
        heard = f"You spoke about {phrase}{' today' if explored else ''}."
        if len(WORD_RE.findall(longest)) >= 5:
            heard += f' The line that stayed: "{_snippet(longest)}"'
    else:
        heard = f'You said: "{_snippet(longest)}"'

    if emotion_key in UNDERNEATH_LINES:
        underneath = (
            "Underneath, there may be "
            + UNDERNEATH_LINES[emotion_key]
            + ". I may be wrong; only you can say."
        )
    elif parked_keys:
        underneath = (
            f"There may be more under the surface about {_label_list(parked_keys)}. "
            "I may be wrong; only you can say."
        )
    else:
        underneath = (
            "I can't name what is underneath for you. That is yours to name, "
            "not mine to assume."
        )

    if "same_as_before" in final_feelings and not (
        final_feelings & emotion.POSITIVE_FEELINGS
    ):
        understand_now = (
            "You said it feels the same as before. That is honest, and it does "
            "not erase the fact that you said it out loud."
        )
    elif active and active != "general":
        understand_now = (
            f"The conversation stayed with {topic_label(active)}. "
            "Naming that may be the clearest thing you have right now."
        )
    elif parked_keys:
        understand_now = (
            f"You named {_label_list(parked_keys)} and left room for them. "
            "Understanding can start with naming."
        )
    elif "understood" in final_feelings:
        understand_now = (
            "You said you feel understood. That can matter even if the situation "
            "has not changed."
        )
    else:
        understand_now = (
            "You stayed with something difficult without forcing an answer. "
            "That is a form of understanding."
        )

    # A list, not a report. Deduplicate and never exceed four observations.
    unique: List[str] = []
    for line in lines:
        if line and line not in unique:
            unique.append(line)
    if initial and final:
        transition_line = (
            f"You came in feeling {initial['label'].lower()} at "
            f"{initial['intensity']}/10 and leave feeling {final['label'].lower()} "
            f"at {final['intensity']}/10. That reads as "
            f"{emotional_transition['direction'].lower()}."
        )
        unique = [transition_line] + [line for line in unique if line != transition_line]
    if not unique:
        unique.append(f'The part that stayed: "{_snippet(longest)}"')

    before_after = {
        "initial": initial,
        "final": final,
        "transition": emotional_transition["direction"],
        "delta": emotional_transition.get("delta"),
        "what_i_heard": heard,
        "what_might_be_underneath": underneath,
        "what_you_understand_now": understand_now,
    }

    return {
        "title": title,
        "lines": unique[:4],
        "topics": labels,
        "remaining_topics": [topic_label(key) for key in pending],
        "emotional_transition": emotional_transition if has_states else None,
        "before_after": before_after,
        "mode": "rules",
    }
