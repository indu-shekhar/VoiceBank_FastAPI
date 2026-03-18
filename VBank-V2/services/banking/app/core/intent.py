"""
Banking Service — Intent classification & entity extraction (TF-IDF + LogReg).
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


def extract_transfer_entities(text: str) -> Optional[dict]:
    text = text.lower()
    patterns = [
        r"(?i)(?:send|transfer|give|forward|pay|dispatch|deliver|allocate|wire|remit)?\s*(?:\$)?(\d+(?:\.\d{2})?)\s*(?:to|for|towards)?\s*([a-zA-Z]+)|([a-zA-Z]+)\s*(?:needs|requires|deserves|expects|asked for|requested|waiting for|could use|should receive|might need)\s*(?:\$)?(\d+(?:\.\d{2})?)"
    ]
    for pat in patterns:
        m = re.search(pat, text)
        if m:
            g = m.groups()
            amount = None
            name = None
            if g[0]:
                amount = g[0]
                name = g[1]
            elif g[3]:
                amount = g[3]
                name = g[2]
            if amount and name:
                try:
                    return {"name": name.capitalize(), "amount": float(amount)}
                except ValueError:
                    pass

    m = re.search(r"\$?(\d+(?:\.\d{2})?)", text)
    if m:
        return {"amount": float(m.group(1)), "name": None}
    return None


def classify_and_extract(text: str) -> dict:
    intent, confidence = predict_intent(text)
    entities = extract_transfer_entities(text) if intent == "TransferMoney" else None
    return {"intent": intent, "confidence": confidence, "entities": entities}
