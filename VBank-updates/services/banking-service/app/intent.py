"""
Banking Service - Intent Classification and Entity Extraction
"""
import re
from typing import Optional, Tuple
from loguru import logger

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
import numpy as np

# Training data for intent classification
TRAINING_DATA = {
    "CheckBalance": [
        "what is my balance",
        "check my balance",
        "show balance",
        "how much money do i have",
        "account balance",
        "what's my current balance",
        "balance please",
        "check account balance",
        "show my balance",
        "what is my account balance",
        "how much is in my account",
        "balance inquiry",
        "tell me my balance"
    ],
    "TransferMoney": [
        "transfer money",
        "send money",
        "pay someone",
        "transfer 100 to john",
        "send 500 to alice",
        "pay 200 to bob",
        "transfer funds",
        "send funds to",
        "make a transfer",
        "transfer to account",
        "send 1000 dollars",
        "pay bills",
        "transfer 50 dollars to mike"
    ],
    "GetLastTransactions": [
        "show transactions",
        "transaction history",
        "recent transactions",
        "show last transactions",
        "what are my recent transactions",
        "list transactions",
        "show my history",
        "transaction log",
        "recent activity",
        "show payment history",
        "last 5 transactions",
        "view transactions",
        "my transaction history"
    ]
}

# Initialize model
_vectorizer: TfidfVectorizer = None
_model: LogisticRegression = None


def _train_model():
    """Train the intent classification model"""
    global _vectorizer, _model
    
    # Prepare training data
    texts = []
    labels = []
    
    for intent, examples in TRAINING_DATA.items():
        texts.extend(examples)
        labels.extend([intent] * len(examples))
    
    # Create and fit vectorizer
    _vectorizer = TfidfVectorizer(
        lowercase=True,
        ngram_range=(1, 2),
        max_features=1000
    )
    X = _vectorizer.fit_transform(texts)
    
    # Train classifier
    _model = LogisticRegression(
        max_iter=1000,
        random_state=42
    )
    _model.fit(X, labels)
    
    logger.info("Intent classification model trained")


def predict_intent(text: str) -> Tuple[str, float]:
    """
    Predict intent from text
    
    Args:
        text: User's spoken/typed text
        
    Returns:
        Tuple of (intent_name, confidence_score)
    """
    global _vectorizer, _model
    
    if _vectorizer is None or _model is None:
        _train_model()
    
    # Vectorize input
    X = _vectorizer.transform([text.lower()])
    
    # Predict
    intent = _model.predict(X)[0]
    
    # Get confidence
    probabilities = _model.predict_proba(X)[0]
    confidence = float(max(probabilities))
    
    logger.debug(f"Intent prediction: '{text}' -> {intent} (confidence: {confidence:.2f})")
    
    return intent, confidence


def extract_transfer_entities(text: str) -> Optional[dict]:
    """
    Extract transfer-related entities from text
    
    Args:
        text: User's text containing transfer details
        
    Returns:
        Dict with 'name' and 'amount' if found, None otherwise
    """
    text = text.lower()
    
    # Pattern: "transfer/send/pay [amount] to [name]"
    patterns = [
        r"(?:transfer|send|pay)\s*(?:\$)?(\d+(?:\.\d{2})?)\s*(?:dollars?)?\s*to\s+(\w+)",
        r"(?:transfer|send|pay)\s+(\w+)\s*(?:\$)?(\d+(?:\.\d{2})?)",
        r"(\d+(?:\.\d{2})?)\s*(?:dollars?)?\s*to\s+(\w+)",
    ]
    
    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            groups = match.groups()
            
            # Determine which group is amount and which is name
            if groups[0].replace(".", "").isdigit():
                amount = groups[0]
                name = groups[1] if len(groups) > 1 else None
            else:
                name = groups[0]
                amount = groups[1] if len(groups) > 1 else None
            
            if amount and name:
                return {
                    "name": name.capitalize(),
                    "amount": float(amount)
                }
    
    # Try to extract just amount
    amount_match = re.search(r"\$?(\d+(?:\.\d{2})?)", text)
    if amount_match:
        return {
            "amount": float(amount_match.group(1)),
            "name": None  # Name not found
        }
    
    return None


def classify_and_extract(text: str) -> dict:
    """
    Classify intent and extract entities in one call
    
    Returns:
        Dict with intent, confidence, and entities
    """
    intent, confidence = predict_intent(text)
    
    entities = None
    if intent == "TransferMoney":
        entities = extract_transfer_entities(text)
    
    return {
        "intent": intent,
        "confidence": confidence,
        "entities": entities
    }
