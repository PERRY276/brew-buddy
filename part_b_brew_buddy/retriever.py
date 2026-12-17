"""Dynamic hybrid retriever: lightweight stemmer + BM25 + character n-gram similarity."""

from dataclasses import dataclass
import glob
import math
from pathlib import Path
import re

HINGLISH_SYNONYMS: dict[str, list[str]] = {
    "kitne": ["how", "many", "days", "price", "cost", "much"],
    "kitna": ["how", "much", "caffeine", "price"],
    "din": ["days", "shelf", "life", "weeks"],
    "chalega": ["last", "finish", "within", "days", "fresh", "storage"],
    "chalta": ["last", "finish", "within", "days", "fresh"],
    "kaise": ["how", "make", "prepare", "brewing", "serve"],
    "banate": ["make", "prepare", "mix", "steep", "brewing"],
    "banaye": ["make", "prepare", "mix", "steep", "brewing"],
    "bana": ["make", "prepare", "mix", "steep"],
    "kab": ["when", "days", "delivery"],
    "aayega": ["delivery", "ship", "arrive", "orders"],
    "aaya": ["delivery", "ship", "arrive", "orders"],
    "paise": ["price", "cost", "mrp", "fee"],
    "daam": ["price", "cost", "mrp"],
    "kharab": ["damaged", "leaking", "refund", "replacement"],
    "toota": ["damaged", "leaking", "refund", "replacement"],
    "preg": ["pregnancy"],
    "dil": ["heart", "doctor", "medical"],
    "dawai": ["medication", "doctor", "medical"],
    "khatta": ["sour", "steep", "bitter", "troubleshooting"],
    "kadwa": ["bitter", "grind", "steep", "troubleshooting"],
    "garam": ["warm", "temperature", "refrigerate", "pasteurized"],
    "wapas": ["returned", "rto", "refund", "reshipment"],
    "brew": ["brewing", "steep", "mix", "prepare", "ratio"],
    "make": ["prepare", "mix", "steep", "brewing", "ratio"],
    "recipe": ["brewing", "mix", "steep", "prepare", "ratio"],
    "black": ["instant", "french", "press", "pour", "water", "cold"],
    "history": ["origin", "estates", "chikmagalur", "arabica", "roast"],
    "story": ["origin", "estates", "chikmagalur", "arabica", "roast"],
    "origin": ["chikmagalur", "estates", "arabica", "roast", "bengaluru"],
    "calories": ["kcal", "nutrition", "sugar", "carbs"],
    "diet": ["nutrition", "keto", "fasting"],
    "routine": ["daily", "morning"],
    "healthy": ["nutrition", "sugar", "acidity"],
    "invoice": ["invoice", "gst", "gstin", "emailed"],
    "bill": ["invoice", "gst", "gstin"],
    "diabetic": ["sugar", "zero", "kcal", "doctor"],
    "diabetes": ["sugar", "zero", "kcal", "doctor"],
    "strong": ["caffeine", "mg", "espresso"],
    "parcel": ["order", "delivery", "ship", "rto"],
    "bangalore": ["bengaluru", "metro"],
    "last": ["finish", "within", "days", "fresh", "storage"],
}

STOPWORDS = {
    "a", "about", "an", "and", "are", "as", "at", "be", "by", "can", "could",
    "do", "does", "for", "from", "get", "have", "how", "i", "if", "in", "is",
    "it", "just", "me", "my", "no", "not", "of", "on", "or", "our", "please",
    "so", "some", "tell", "that", "the", "there", "these", "this", "to", "use",
    "was", "we", "what", "when", "where", "which", "who", "will", "with", "would",
    "you", "your", "hain", "hai", "kya", "aur", "mein", "pe", "par", "bhai",
}

_SUFFIX_RULES = (
    ("ations", "ate"),
    ("ation", "ate"),
    ("ments", ""),
    ("ment", ""),
    ("ingly", ""),
    ("edly", ""),
    ("ities", "y"),
    ("ity", ""),
    ("ic", ""),
    ("ying", "y"),
    ("ings", ""),
    ("ing", ""),
    ("ies", "y"),
    ("ied", "y"),
    ("ers", ""),
    ("er", ""),
    ("ed", ""),
    ("es", ""),
    ("ly", ""),
    ("s", ""),
)


def stem_word(word: str) -> str:
    """Lightweight suffix normalizer so inflections/plurals match dynamically."""
    if len(word) <= 3 or word.isdigit():
        return word
    for suffix, replacement in _SUFFIX_RULES:
        min_root = 4 if suffix in ("ity", "ic") else 3
        if word.endswith(suffix) and len(word) - len(suffix) >= min_root:
            return word[: -len(suffix)] + replacement
    return word


def tokenize(text: str, expand_synonyms: bool = False) -> list[str]:
    """Lowercase alphanumeric tokenization with stemming and optional synonym expansion."""
    raw_tokens = re.findall(r"[a-z0-9]+", text.lower())
    tokens: list[str] = []
    for tok in raw_tokens:
        if tok in STOPWORDS:
            continue
        stemmed = stem_word(tok)
        tokens.append(stemmed)
        if expand_synonyms:
            for syn in HINGLISH_SYNONYMS.get(tok, ()):
                tokens.append(stem_word(syn))
    return tokens


def char_trigrams(text: str) -> set[str]:
    """Build character 3-grams for typo-tolerant fuzzy matching."""
    cleaned = re.sub(r"[^a-z0-9 ]", " ", text.lower())
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if len(cleaned) < 3:
        return set()
    return {cleaned[i : i + 3] for i in range(len(cleaned) - 2)}


@dataclass(frozen=True)
class KBEntry:
    entry_id: str
    topic: str
    text: str
    raw: str


def load_kb_entries(kb_dir: Path) -> list[KBEntry]:
    """Parse all kb/*.txt files into structured KBEntry objects."""
    entries: list[KBEntry] = []
    for path in sorted(glob.glob(str(kb_dir / "*"))):
        with open(path, encoding="utf-8") as f:
            raw = f.read().strip()
        id_match = re.search(r"id:\s*(\S+)", raw)
        topic_match = re.search(r"topic:\s*(\S+)", raw)
        text_match = re.search(r"text:\s*(.+)", raw, flags=re.DOTALL)
        entries.append(
            KBEntry(
                entry_id=id_match.group(1) if id_match else Path(path).stem,
                topic=topic_match.group(1) if topic_match else "general",
                text=text_match.group(1).strip() if text_match else raw,
                raw=raw,
            )
        )
    return entries


class BM25Retriever:
    """Hybrid retriever combining stemmed BM25 + character 3-gram overlap."""

    def __init__(self, entries: list[KBEntry], k1: float = 1.5, b: float = 0.75):
        self.entries = entries
        self.k1 = k1
        self.b = b
        self.doc_tokens: list[list[str]] = []
        self.doc_trigrams: list[set[str]] = []
        self.kb_vocab: set[str] = set()

        for e in entries:
            clean_text = re.sub(r"daily brew", "", e.text, flags=re.IGNORECASE)
            toks = tokenize(f"{e.topic} {clean_text}", expand_synonyms=False)
            self.doc_tokens.append(toks)
            self.kb_vocab.update(toks)
            self.doc_trigrams.append(char_trigrams(f"{e.topic} {clean_text}"))

        self.doc_lens = [len(t) for t in self.doc_tokens]
        self.avgdl = (sum(self.doc_lens) / len(self.doc_lens)) if entries else 1.0

        df: dict[str, int] = {}
        for tokens in self.doc_tokens:
            for term in set(tokens):
                df[term] = df.get(term, 0) + 1

        n_docs = len(entries)
        self.idf: dict[str, float] = {
            term: math.log(1 + (n_docs - freq + 0.5) / (freq + 0.5))
            for term, freq in df.items()
        }

    def search(self, query: str, top_k: int = 4) -> list[tuple[KBEntry, float]]:
        """Return top_k (KBEntry, hybrid_score) pairs sorted by descending score."""
        q_tokens = tokenize(query, expand_synonyms=True)
        q_grams = char_trigrams(re.sub(r"daily brew", "", query, flags=re.IGNORECASE))
        if (not q_tokens and not q_grams) or not self.entries:
            return []

        scored: list[tuple[KBEntry, float]] = []
        for idx, entry in enumerate(self.entries):
            doc = self.doc_tokens[idx]
            dl = self.doc_lens[idx]
            tf_map: dict[str, int] = {}
            for tok in doc:
                tf_map[tok] = tf_map.get(tok, 0) + 1

            bm25 = 0.0
            for q in q_tokens:
                if q not in tf_map:
                    continue
                tf = tf_map[q]
                idf = self.idf.get(q, 0.0)
                denom = tf + self.k1 * (1 - self.b + self.b * (dl / self.avgdl))
                bm25 += idf * ((tf * (self.k1 + 1)) / denom)

            # Fuzzy character trigram Dice similarity helps with typos/variants
            d_grams = self.doc_trigrams[idx]
            fuzzy_bonus = 0.0
            if q_grams and d_grams:
                overlap = len(q_grams & d_grams)
                dice = (2.0 * overlap) / (len(q_grams) + len(d_grams))
                if dice >= 0.14:
                    fuzzy_bonus = dice * 6.0

            total_score = bm25 + fuzzy_bonus
            scored.append((entry, round(total_score, 4)))

        scored.sort(key=lambda pair: pair[1], reverse=True)
        return scored[:top_k]
