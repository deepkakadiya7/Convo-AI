"""Print evaluation metrics for the ML components.

    python -m app.ai.evaluate
"""

from __future__ import annotations

from sklearn.metrics import accuracy_score, f1_score
from sklearn.model_selection import GroupKFold, cross_val_predict

from ..demo_data import SCENARIOS
from .intent import build_pipeline, classifier
from .intent_data import HOLDOUT, training_set
from .pipeline import LiveCall, final_analysis


def main() -> None:
    texts, labels = training_set()
    groups = [i // 5 for i in range(len(texts))]
    pred = cross_val_predict(build_pipeline(), texts, labels, cv=GroupKFold(n_splits=5), groups=groups)
    print(f"Intent model: {len(set(labels))} classes, {len(texts)} training utterances")
    print(f"  5-fold grouped CV (unseen phrasings): accuracy {accuracy_score(labels, pred):.3f}, macro-F1 {f1_score(labels, pred, average='macro'):.3f}")
    hold_pred = [classifier.predict(t).intent for t, _ in HOLDOUT]
    hold_true = [y for _, y in HOLDOUT]
    print(f"  Held-out set ({len(HOLDOUT)} hand-written utterances): accuracy {accuracy_score(hold_true, [p or '' for p in hold_pred]):.3f}")
    print("QA scorecard on demo scenarios:")
    for s in SCENARIOS:
        call = LiveCall(s["id"])
        for speaker, text in s["script"]:
            call.add(speaker, text)
        r = final_analysis(call.turns)
        print(f"  {s['title']:<40} QA {r['qa']['score']:>5}  intent={r['intent']:<18} resolved={r['resolved']!s:<5} escalated={r['escalated']}")


if __name__ == "__main__":
    main()
