"""Intent classification for customer utterances.

A scikit-learn pipeline: word 1-2 grams and character 2-5 grams (robust to
ASR spelling noise and Hinglish transliteration) feeding a multinomial
logistic regression. It trains in well under a second at start-up, so the
model always matches the code that ships with it.

Short acknowledgements ("okay", "yes") carry no intent and are filtered out
before classification so they cannot pull the call-level intent around.
"""

from __future__ import annotations

import re
import threading
from dataclasses import dataclass

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import FeatureUnion, Pipeline

from .intent_data import INTENTS, training_set

MIN_CONFIDENCE = 0.30
_FILLER = re.compile(
    r"^(ok(ay)?|yes|yeah|yep|no|hmm+|right|sure|thanks?( you)?|thank you( so much)?|ji|haan|accha|alright|fine|hello|hi)[\s.!?,]*$",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class IntentPrediction:
    intent: str | None
    confidence: float
    top: list[tuple[str, float]]

    @property
    def label(self) -> str | None:
        return INTENTS.get(self.intent) if self.intent else None


def build_pipeline() -> Pipeline:
    features = FeatureUnion(
        [
            ("word", TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, min_df=1, lowercase=True)),
            ("char", TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), sublinear_tf=True, min_df=2)),
        ]
    )
    return Pipeline([("features", features), ("clf", LogisticRegression(C=8.0, max_iter=2000))])


class IntentClassifier:
    def __init__(self) -> None:
        self._model: Pipeline | None = None
        self._lock = threading.Lock()
        self.trained_on = 0

    def _ensure(self) -> Pipeline:
        if self._model is None:
            with self._lock:
                if self._model is None:
                    texts, labels = training_set()
                    model = build_pipeline()
                    model.fit(texts, labels)
                    self.trained_on = len(texts)
                    self._model = model
        return self._model

    def warm(self) -> None:
        self._ensure()

    def predict(self, text: str) -> IntentPrediction:
        cleaned = text.strip()
        if len(cleaned) < 4 or _FILLER.match(cleaned) or len(cleaned.split()) < 2:
            return IntentPrediction(None, 0.0, [])
        model = self._ensure()
        probs = model.predict_proba([cleaned])[0]
        classes = model.classes_
        order = np.argsort(probs)[::-1][:3]
        top = [(str(classes[i]), round(float(probs[i]), 4)) for i in order]
        best, conf = top[0]
        if conf < MIN_CONFIDENCE:
            return IntentPrediction(None, conf, top)
        return IntentPrediction(best, conf, top)

    def predict_call(self, customer_texts: list[str]) -> IntentPrediction:
        """Call-level intent: confidence-weighted vote across customer turns.

        Early turns are weighted higher, because callers state their reason for
        calling first and drift into small talk later.
        """
        scores: dict[str, float] = {}
        for i, text in enumerate(customer_texts):
            pred = self.predict(text)
            if pred.intent:
                weight = 1.0 / (1 + 0.15 * i)
                scores[pred.intent] = scores.get(pred.intent, 0.0) + pred.confidence * weight
        if not scores:
            return IntentPrediction("general_inquiry", 0.0, [])
        total = sum(scores.values())
        ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
        top = [(k, round(v / total, 4)) for k, v in ranked[:3]]
        return IntentPrediction(top[0][0], top[0][1], top)


classifier = IntentClassifier()
