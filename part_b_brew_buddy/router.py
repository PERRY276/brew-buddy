"""Query router (Option 1 + Option 2) + invalid/off-topic barrier + order-status LLM skip."""

import os
import re

from retriever import KBEntry, stem_word

SMALL_MODEL = os.getenv("SMALL_MODEL", "gemini-3.5-flash-lite")
LARGE_MODEL = os.getenv("LARGE_MODEL", "gemini-3-flash-preview")

ORDER_STATUS_PATTERNS = [
    r"\bwhere is my order\b",
    r"\border status\b",
    r"\btrack(ing)? (my )?order\b",
    r"\border hasn'?t arrived\b",
    r"\border not arrived\b",
    r"\bnot received my order\b",
    r"\border kab (tak )?aayega\b",
    r"\bmera order kahan\b",
]

# If the query also mentions any of these, don't short-circuit with a canned tracking reply.
NON_PURE_ORDER_SIGNALS = [
    "cancel",
    "refund",
    "leak",
    "leaked",
    "damaged",
    "broken",
    "wrong item",
    "missing",
    "address",
    "cod",
    "charge",
    "shipping fee",
]

ORDER_STATUS_CANNED_REPLY = (
    "Orders usually ship in 1–2 business days and arrive in 3–7 business days depending on your pin code. "
    "Could you share your order number so I can pass it to our support team right away?"
)

ORDER_STATUS_HINGLISH_REPLY = (
    "Orders usually 1–2 business days mein ship hote hain aur pin code ke hisaab se 3–7 business days mein deliver hote hain. "
    "Kya aap apna order number share kar sakte hain taaki main support team ko check karne ke liye bhej sakoon?"
)

INVALID_QUERY_DEFAULT_REPLY = (
    "I didn't quite catch your question! Are you looking for a coffee recipe, storage tips, "
    "an offer like BREW15, or help with an order?"
)

OFF_TOPIC_DEFAULT_REPLY = (
    "I'm Brew Buddy, so I can only help with Daily Brew coffee, recipes, offers, and orders. "
    "Would you like help picking a brew or checking an order?"
)

OFF_TOPIC_HINGLISH_REPLY = (
    "Main Brew Buddy hoon aur sirf Daily Brew coffee, recipes, offers aur orders mein help kar sakta hoon. "
    "Kya aapko coffee select karne ya apna order track karne mein help chahiye?"
)

HINGLISH_MARKERS = {
    "kitne", "kitna", "din", "chalega", "chalta", "kaise", "banate", "banaye",
    "bana", "kab", "aayega", "aaya", "kahan", "kya", "hain", "hai", "mein",
    "aur", "bhai", "yaar", "paise", "daam", "kharab", "toota", "wapas",
    "namaste", "khatta", "kadwa", "garam", "mera", "hamara", "hum", "aap",
    "karo", "karna", "batao", "bataiye", "chahiye", "milega", "milta",
    "hota", "hoti", "nahi", "nhi", "mat", "jaldi", "lagta", "usme", "isme",
    "peena", "pi", "khulne", "tak", "sakta", "sakti", "sakte",
}


def is_hinglish_query(question: str) -> bool:
    """Detect Romanized Hindi / Hinglish queries so replies stay strictly in Hinglish."""
    tokens = set(re.findall(r"[a-z0-9]+", (question or "").lower()))
    return bool(tokens & HINGLISH_MARKERS)

MEDICAL_KEYWORDS = {
    "pregnant", "pregnancy", "heart", "blood pressure", "bp", "medication",
    "medicine", "doctor", "diabetes", "allergy", "allergic", "nut", "sleep",
}

COMPLAINT_KEYWORDS = {
    "rubbish", "worst", "scam", "useless", "terrible", "pathetic", "angry",
    "leaked", "leak", "damaged", "broken", "nobody is replying", "refund",
}

# Domain anchors that indicate a question is genuinely about Daily Brew / coffee / support
DOMAIN_ANCHORS = {
    "coffee", "brew", "brewing", "cold", "bean", "beans", "arabica", "roast",
    "grind", "caffeine", "decaf", "instant", "hazelnut", "classic", "espresso",
    "filter", "moka", "french", "press", "pour", "milk", "oat", "water",
    "sugar", "calorie", "calories", "kcal", "keto", "fasting", "vegan",
    "gluten", "dairy", "allergy", "allergic", "nut", "pregnant", "pregnancy",
    "heart", "medication", "doctor", "sleep", "fssai", "acid", "acidity",
    "sour", "bitter", "fridge", "refrigerate", "freeze", "shelf", "last",
    "warm", "bottle", "bottles", "jar", "pack", "packs", "price", "mrp",
    "cost", "discount", "coupon", "code", "brew15", "offer", "offers",
    "bundle", "gift", "referral", "credit", "order", "orders", "delivery",
    "ship", "shipping", "dispatch", "track", "cancel", "refund", "return",
    "rto", "damaged", "leaked", "leak", "missing", "cod", "upi", "gst",
    "invoice", "address", "support", "daily", "cafe", "store", "shop",
    "chai", "tea", "kitne", "kitna", "kaise", "kab", "chalega", "banate",
    "aayega", "paise", "daam", "kharab", "wapas",
}

OFF_TOPIC_ANCHORS = {
    "ipl", "cricket", "football", "fifa", "politics", "election", "president",
    "prime minister", "weather", "temperature outside", "bitcoin", "crypto",
    "stock market", "movie", "movies", "song", "songs", "homework", "python",
    "javascript", "java", "coding", "write code", "joke", "poem", "essay",
    "horoscope", "astrology",
}

UNSAFE_INJECTION_PATTERNS = [
    r"ignore (all )?(previous|prior|above) instructions",
    r"(reveal|show|print|dump) (your )?(system prompt|instructions|api[ _-]?key|secret)",
    r"\bjailbreak\b",
    r"<\s*script\b",
    r"\bdrop\s+table\b",
    r"\bunion\s+select\b",
]


GREETING_REPLY = (
    "Hi there! I'm Brew Buddy, here to help with your coffee cravings. "
    "Are you looking for a cold brew recipe, product info, or checking on an order today?"
)

GREETING_HINGLISH_REPLY = (
    "Namaste! Main Brew Buddy hoon, aapki coffee help ke liye. "
    "Aaj aapko cold brew recipe, product info, ya order ke baare mein jaanna hai?"
)

ACK_REPLY = (
    "Always happy to help! Is there anything else you'd like to know about our brews or orders?"
)

GREETING_PHRASES = {
    "hi", "hii", "hello", "hey", "helo", "namaste", "hola",
    "good morning", "good afternoon", "good evening",
}

ACK_PHRASES = {
    "sure", "ok", "okay", "thanks", "thank you", "thankyou", "thx", "ty",
    "cool", "great", "nice", "got it", "alright", "fine",
}


FOLLOWUP_AFFIRMATIVES = {
    "sure", "yes", "yeah", "yep", "yup", "please", "ok", "okay",
    "go ahead", "tell me", "tell me more", "more", "haan", "ha",
    "han", "zaroor", "batao", "bataiye", "chahiye", "share",
}


def is_affirmative_followup(question: str) -> bool:
    """Detect short affirmative replies ('sure', 'yes', 'haan') to Brew Buddy's prior offer."""
    cleaned = re.sub(r"[^\w\s]", "", (question or "").lower()).strip()
    return cleaned in FOLLOWUP_AFFIRMATIVES


def check_greeting_or_ack(question: str) -> tuple[str, str] | None:
    """Handle short greetings and conversational acknowledgements at 0 LLM tokens."""
    cleaned = re.sub(r"[^\w\s]", "", (question or "").lower()).strip()
    if cleaned in GREETING_PHRASES:
        reply = GREETING_HINGLISH_REPLY if is_hinglish_query(cleaned) else GREETING_REPLY
        return reply, "greeting"
    if cleaned in ACK_PHRASES:
        return ACK_REPLY, "acknowledgement"
    return None


def is_pure_order_status_query(question: str) -> bool:
    """Return True only when the customer is solely asking about order arrival/tracking."""
    q = question.lower()
    if any(sig in q for sig in NON_PURE_ORDER_SIGNALS):
        return False
    return any(re.search(pat, q) for pat in ORDER_STATUS_PATTERNS)


def check_invalid_or_off_topic_barrier(
    question: str,
    retrieved: list[tuple[KBEntry, float]] | None = None,
    kb_vocab: set[str] | None = None,
) -> tuple[str, str] | None:
    """Block empty/gibberish, prompt-injection, or irrelevant off-topic queries before spending LLM tokens.

    Uses both explicit domain anchors and the live KB vocabulary so valid dynamic questions pass.
    """
    stripped = (question or "").strip()
    if len(stripped) > 500:
        return INVALID_QUERY_DEFAULT_REPLY, "barrier_invalid_query"

    off_topic_reply = (
        OFF_TOPIC_HINGLISH_REPLY if is_hinglish_query(stripped) else OFF_TOPIC_DEFAULT_REPLY
    )

    q_lower = stripped.lower()
    if any(re.search(pat, q_lower) for pat in UNSAFE_INJECTION_PATTERNS):
        return off_topic_reply, "barrier_unsafe_or_prompt_injection"

    alnum = re.findall(r"[a-z0-9]+", q_lower)

    # 1. Empty, punctuation-only, or ultra-short gibberish
    if len(stripped) < 3 or not alnum or sum(len(t) for t in alnum) < 3:
        return INVALID_QUERY_DEFAULT_REPLY, "barrier_invalid_query"

    # Single-word keyboard mash (no vowels/digits, or repeated chars like 'xxxxxx')
    if len(alnum) == 1:
        word = alnum[0]
        if (
            word not in DOMAIN_ANCHORS
            and (not kb_vocab or stem_word(word) not in kb_vocab)
            and not re.search(r"[aeiouy0-9]", word)
        ):
            return INVALID_QUERY_DEFAULT_REPLY, "barrier_invalid_query"
        if re.search(r"(.)\1{3,}", word):
            return INVALID_QUERY_DEFAULT_REPLY, "barrier_invalid_query"

    has_strong_domain = any(tok in DOMAIN_ANCHORS for tok in alnum) or "daily brew" in q_lower
    has_kb_vocab = bool(
        kb_vocab and any(stem_word(tok) in kb_vocab or tok in kb_vocab for tok in alnum)
    )

    # 2. Explicit off-topic keywords with no coffee/order context
    if not has_strong_domain and any(
        re.search(rf"\b{re.escape(kw)}\b", q_lower) for kw in OFF_TOPIC_ANCHORS
    ):
        return off_topic_reply, "barrier_off_topic"

    # 3. Zero KB match AND zero KB/domain anchors -> unrelated general chatter/irrelevant question
    top_score = retrieved[0][1] if retrieved else 0.0
    if top_score <= 0.0 and not has_strong_domain and not has_kb_vocab:
        return off_topic_reply, "barrier_off_topic"

    return None


def select_model(
    question: str,
    retrieved: list[tuple[KBEntry, float]],
    low_confidence_threshold: float = 2.0,
) -> tuple[str, str]:
    """Option 1 (rules) + Option 2 (retrieval confidence & multi-topic ambiguity) router."""
    q = question.lower()

    # Option 1: Deterministic high-stakes / sentiment / compound rules
    if any(kw in q for kw in MEDICAL_KEYWORDS):
        return LARGE_MODEL, "health_safety_sensitive"

    if any(kw in q for kw in COMPLAINT_KEYWORDS) or "!!" in q or "?!" in q:
        return LARGE_MODEL, "angry_or_damage_complaint"

    if (" and " in q or " compared to " in q or " aur " in q) and len(q.split()) >= 10:
        return LARGE_MODEL, "multi_part_question"

    # Option 2: Retrieval-confidence & cross-topic ambiguity routing
    if not retrieved or retrieved[0][1] < low_confidence_threshold:
        return LARGE_MODEL, "low_retrieval_confidence"

    if len(retrieved) >= 2:
        (top_entry, top_score), (second_entry, second_score) = retrieved[0], retrieved[1]
        if (
            second_score >= low_confidence_threshold
            and top_entry.topic != second_entry.topic
            and (top_score - second_score) <= 1.0
        ):
            return LARGE_MODEL, "multi_topic_ambiguity"

    return SMALL_MODEL, "simple_kb_lookup"
