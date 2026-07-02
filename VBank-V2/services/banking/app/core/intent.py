"""
Banking Service — Intent classification & entity extraction (TF-IDF + LogReg).

After the multilingual pipeline translates audio to English, this module
receives English text and classifies it. The NER helpers below also handle
Indian number-system terms (lakh, crore, thousand) and currency markers
(rupees, Rs, INR) that survive translation via IndicTrans2.
"""
import re
from typing import Optional, Tuple

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from loguru import logger

TRAINING_DATA = {
    "CheckBalance": [
        "what is my balance", "check my balance", "show balance",
        "how much money do i have", "account balance",
        "what's my current balance", "balance please",
        "check account balance", "show my balance",
        "what is my account balance", "how much is in my account",
        "balance inquiry", "tell me my balance",
    ],
    "TransferMoney": [
        "transfer money", "send money", "pay someone",
        "transfer 100 to john", "send 500 to alice",
        "pay 200 to bob", "transfer funds", "send funds to",
        "make a transfer", "transfer to account",
        "send 1000 dollars", "pay bills",
        "transfer 50 dollars to mike",
    ],
    "GetLastTransactions": [
        "show transactions", "transaction history", "recent transactions",
        "show last transactions", "what are my recent transactions",
        "list transactions", "show my history",
        "transaction log", "recent activity",
        "show payment history", "last 5 transactions",
        "view transactions", "my transaction history",
    ],
}

_vectorizer: TfidfVectorizer = None
_model: LogisticRegression = None


def train_model():
    global _vectorizer, _model
    texts, labels = [], []
    for intent, examples in TRAINING_DATA.items():
        texts.extend(examples)
        labels.extend([intent] * len(examples))

    _vectorizer = TfidfVectorizer(lowercase=True, ngram_range=(1, 2), max_features=1000)
    X = _vectorizer.fit_transform(texts)
    _model = LogisticRegression(max_iter=1000, random_state=42)
    _model.fit(X, labels)
    logger.info("Intent model trained")


def predict_intent(text: str) -> Tuple[str, float]:
    if _vectorizer is None or _model is None:
        train_model()
    X = _vectorizer.transform([text.lower()])
    intent = _model.predict(X)[0]
    confidence = float(max(_model.predict_proba(X)[0]))
    return intent, confidence


# ---------------------------------------------------------------------------
# Indian number system helpers
# ---------------------------------------------------------------------------

_CURRENCY_RE = re.compile(r'\b(?:rupees?|rs\.?|inr|paisa|paise|₹)\b', re.I)

_INDIAN_MULTIPLIERS: dict[str, float] = {
    "lakh":     100_000.0,
    "lac":      100_000.0,
    "crore":  10_000_000.0,
    "cr":     10_000_000.0,
    "thousand":   1_000.0,
}

# Regex fragment matching a numeric amount optionally followed by an Indian multiplier
_AMT_FRAG = r"(?:\$)?(\d+(?:\.\d+)?(?:\s*(?:lakh|lac|crore|cr|thousand))?)"

# Action verbs (English + words IndicTrans2 may produce)
_VERB_FRAG = (
    r"(?:send|transfer|give|forward|pay|dispatch|deliver|"
    r"allocate|wire|remit|deposit|credit)"
)

# Prepositions
_PREP_FRAG = r"(?:to|for|towards|unto)"

# "needs / requires / …" verbs
_NEED_FRAG = (
    r"(?:needs?|requires?|deserves?|expects?|asked\s+for|"
    r"requested|could\s+use|should\s+receive|might\s+need|is\s+waiting\s+for)"
)


def _parse_amount(raw: str) -> Optional[float]:
    """
    Parse a raw amount string that may include Indian multipliers.
    Examples: "2 lakh", "2.5 crore", "100", "$500", "10 thousand"
    """
    raw = _CURRENCY_RE.sub("", raw).strip()
    m = re.search(r'(\d+(?:\.\d+)?)\s*(lakh|lac|crore|cr|thousand)\b', raw, re.I)
    if m:
        return float(m.group(1)) * _INDIAN_MULTIPLIERS[m.group(2).lower()]
    m = re.search(r'\$?(\d+(?:\.\d{1,2})?)', raw)
    if m:
        return float(m.group(1))
    return None


def extract_transfer_entities(text: str) -> Optional[dict]:
    # Work on lower-cased text with currency markers stripped for easier matching
    clean = _CURRENCY_RE.sub("", text.lower()).strip()

    # Pattern A: "[verb?] <amount> [to|for] <name>"
    pat_a = rf"{_VERB_FRAG}?\s*{_AMT_FRAG}\s*(?:(?:rupees?|rs\.?|inr)?\s*)?{_PREP_FRAG}\s*([a-zA-Z]+)"
    m = re.search(pat_a, clean, re.I)
    if m:
        raw_amount, name = m.group(1).strip(), m.group(2).strip()
        amount = _parse_amount(raw_amount)
        if amount is not None and name:
            return {"name": name.capitalize(), "amount": amount}

    # Pattern B: "<name> needs/requires <amount>"
    pat_b = rf"([a-zA-Z]+)\s+{_NEED_FRAG}\s+{_AMT_FRAG}"
    m = re.search(pat_b, clean, re.I)
    if m:
        name, raw_amount = m.group(1).strip(), m.group(2).strip()
        amount = _parse_amount(raw_amount)
        if amount is not None:
            return {"name": name.capitalize(), "amount": amount}

    # Fallback: extract any amount present in the text
    amount = _parse_amount(clean)
    if amount is not None:
        return {"amount": amount, "name": None}
    return None


def classify_and_extract(text: str) -> dict:
    intent, confidence = predict_intent(text)
    entities = extract_transfer_entities(text) if intent == "TransferMoney" else None
    return {"intent": intent, "confidence": confidence, "entities": entities}
