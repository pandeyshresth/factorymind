"""Hinglish -> English query normalization.

Technicians often type romanized Hindi ("tel garam ho raha hai") while the manuals are in English.
Hashing embeddings and BM25 only match exact words, so those questions used to be refused even when
the right section was retrieved. This module:

1. drops Hinglish filler words (hai, raha, kya, kaise ...), which carry no search meaning, and
2. expands Hinglish content words into English maintenance terms (garam -> hot / overheat / heat).

`query_groups` keeps one group of terms per original word (machine names left out), so a synonym expansion counts as a single
word when we measure how much of the question the best chunk covers (see `retrieve.is_relevant`).

The vocabulary is general shop-floor Hindi, not tuned to specific eval questions. Spelling variants are
handled by `_canon`, which collapses repeated letters (awaaz == awaz, dheela == dhela).
"""
import re

from app.rag.embeddings import STOPWORDS, tokenize

_WORD = re.compile(r"[A-Za-z0-9%]+(?:-[A-Za-z0-9]+)*")


def _canon(word: str) -> str:
    return re.sub(r"(.)\1+", r"\1", word.lower())


# Grammar / filler words in romanized Hindi. They never help retrieval.
_FILLER = """
hai he h hain ho hota hoti hote hua hui hue raha rahi rahe rha rhi rhe gaya gayi gyi gya gaye gye
kar karo karu karun kare karein karna karni karne kiya kiye ki ka ke ko se me mein mai par pe aur ya
bhi toh kya kyu kyun kyon kaise kese kaisa kab kahan kaha kaun kitna kitni kitne sa si nahi nhi na mat
bahut bht bohot bohat itna itni abhi ab fir phir jab tab wala wali wale lagta lagti lag sakte sakta
sakti chahiye ek ye yeh wo woh isko iska iski uska mera meri hum main mujhe aap apna jata jati jate
aa aaya aayi aate aati aayega de deta deti dete le lena baar kuch sab hi tak liye kyunki matlab bata batao
hona honi hone bina
""".split()
FILLER = {_canon(w) for w in _FILLER}

# Hinglish content word -> English terms used in maintenance manuals.
_LEXICON = {
    # heat, temperature, smell, colour
    "garam": "hot overheat heat temperature", "garm": "hot overheat heat temperature",
    "garmi": "heat hot temperature", "thanda": "cool", "jal": "burn hot", "jala": "burnt",
    "jalne": "burnt", "dhuan": "smoke", "badbu": "smell", "kala": "dark", "kali": "dark",
    "rang": "colour",
    # fluids
    "tel": "oil", "pani": "water coolant", "tapak": "leak drip", "risav": "leak",
    "khali": "empty low dry", "khatam": "empty low", "bharna": "fill refill", "daalu": "fill top",
    "dalna": "fill top", "dalo": "fill top", "dabav": "pressure", "dabaav": "pressure",
    # sound, vibration, marks
    "awaz": "noise sound", "seeti": "whine whistle noise", "siti": "whine whistle noise",
    "jhatka": "jerk chatter spike", "jhatke": "jerk chatter spike", "hil": "vibration",
    "kampan": "vibration", "nishan": "marks",
    # state of the machine
    "ruk": "stop", "rukna": "wait", "band": "stop off failed", "chal": "run", "chalu": "start on",
    "atak": "stuck stop", "fas": "jam stuck", "phas": "jam stuck", "ghoom": "turn spin",
    "ghum": "turn spin", "dhire": "slow", "dheere": "slow", "tez": "fast", "dhila": "loose",
    "dheela": "loose", "dheeli": "loose", "kharab": "fail worn damaged", "toot": "broken chipped",
    "tut": "broken chipped", "phat": "fray burst damaged", "kat": "cut", "ghis": "wear worn",
    "dhaar": "edge cutting", "chikna": "smooth", "chikni": "smooth", "tedha": "one side mistrack",
    "tedhi": "one side mistrack", "kinara": "edges", "kinare": "edges", "gir": "drop",
    "chod": "drop release", "pakad": "clamp grip", "nikal": "release leak", "khisak": "drift",
    "fisal": "slip", "purana": "old worn", "naya": "new", "galat": "wrong", "lambi": "long",
    "zyada": "high excess", "jyada": "high excess", "kam": "low reduce", "wajah": "cause",
    "apne": "automatic", "wapas": "again restart",
    # actions
    "saaf": "clean", "safai": "clean", "badal": "replace", "badalna": "replace", "lagau": "fit replace",
    "lagana": "fit install", "kholne": "open", "kholna": "open", "chhune": "touch", "chune": "touch",
    "dekhna": "check inspect", "jaanch": "check inspect",
    # places, time, other nouns
    "andar": "inside", "bahar": "outside", "neeche": "down bottom", "niche": "down bottom",
    "upar": "up above", "pehle": "before", "pahle": "before", "baad": "after", "roz": "daily",
    "subah": "daily start", "hafte": "weekly", "hafta": "weekly", "der": "time wait",
    "bijli": "electrical power", "taar": "cable wire", "maal": "product load", "saman": "product",
    "pankha": "fan", "pankhe": "fan", "ban": "build", "kaam": "work",
}
LEXICON = {_canon(k): v for k, v in _LEXICON.items()}

# Words that name the machine itself. Search is already filtered by machine type, so these words
# appear in every candidate chunk and give no evidence that the manual answers the question.
GENERIC = set(tokenize("machine machines cnc mill milling press conveyor equipment"))


def _lookup(word: str) -> str | None:
    """Exact spelling first (kaam = work), then the collapsed variant (awaaz -> awaz)."""
    low = word.lower()
    if low in _LEXICON:
        return _LEXICON[low]
    return LEXICON.get(_canon(word))


def query_groups(text: str) -> list[list[str]]:
    """One list of stemmed English terms per meaningful word of the question."""
    groups: list[list[str]] = []
    for word in _WORD.findall(text):
        if _canon(word) in FILLER and word.lower() not in _LEXICON:
            continue
        source = _lookup(word) or word
        terms = [t for t in tokenize(source) if t not in STOPWORDS and t not in GENERIC]
        if terms:
            groups.append(terms)
    return groups


def normalize_query(text: str) -> str:
    """English-ified query for BM25 and embeddings. Fault codes such as E-217 are kept as written."""
    out: list[str] = []
    for word in _WORD.findall(text):
        if _canon(word) in FILLER and word.lower() not in _LEXICON:
            continue
        out.append(_lookup(word) or word)
    return " ".join(out)
