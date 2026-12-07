from app.ai import qa, sentiment
from app.ai.intent import build_pipeline, classifier
from app.ai.intent_data import HOLDOUT, training_set
from app.ai.knowledge import Doc, KnowledgeIndex
from app.ai.pii import mask_phone, redact
from app.ai.pipeline import LiveCall, final_analysis, parse_transcript
from app.demo_data import SCENARIOS


def test_intent_holdout_accuracy():
    correct = sum(classifier.predict(t).intent == label for t, label in HOLDOUT)
    assert correct / len(HOLDOUT) >= 0.85, f"holdout accuracy {correct}/{len(HOLDOUT)}"


def test_intent_cross_validation():
    from sklearn.model_selection import GroupKFold, cross_val_score

    texts, labels = training_set()
    groups = [i // 5 for i in range(len(texts))]  # keep a seed phrase and its variants in one fold
    scores = cross_val_score(build_pipeline(), texts, labels, cv=GroupKFold(n_splits=5), groups=groups)
    assert scores.mean() >= 0.6  # unseen seed phrases (much harder than the holdout)


def test_filler_has_no_intent():
    assert classifier.predict("okay").intent is None
    assert classifier.predict("thank you").intent is None


def test_hinglish_intent():
    assert classifier.predict("mera refund abhi tak nahi aaya").intent == "refund_request"


def test_sentiment_direction_and_hinglish():
    assert sentiment.score("thank you so much, that was really helpful") > 0.3
    assert sentiment.score("this is pathetic, worst service ever") < -0.3
    assert sentiment.score("bakwas service hai") < 0
    assert sentiment.label(0.0) == "neutral"


def test_escalation_risk_rises():
    calm, _ = sentiment.escalation_risk([("I'd like to check my bill", 0.0)])
    angry, reason = sentiment.escalation_risk([
        ("my internet is down", -0.2), ("this is ridiculous", -0.6),
        ("I want to speak to your manager, I'll go to consumer court", -0.7),
    ])
    assert calm < 20 and angry >= 70
    assert reason


def test_pii_redaction():
    text, kinds = redact("card 4111 1111 1111 1111, mail me at a.b@x.com, call 9876543210, otp is 482913, PAN ABCDE1234F")
    for token in ("[CARD]", "[EMAIL]", "[PHONE]", "[OTP]", "[PAN]"):
        assert token in text
    assert "4111" not in text and "482913" not in text
    assert set(kinds) >= {"card", "email", "phone", "otp", "pan"}


def test_pii_ignores_non_luhn_order_ids():
    text, kinds = redact("order number 1234567890123")
    assert "card" not in kinds


def test_mask_phone():
    assert mask_phone("+91 9876543210") == "+91 98******10"


def _run(script):
    call = LiveCall("t")
    for speaker, text in script:
        call.add(speaker, text)
    return call


def test_good_call_scores_higher_than_bad_call():
    good = _run(SCENARIOS[0]["script"])
    bad = _run(SCENARIOS[1]["script"])
    g, b = final_analysis(good.turns), final_analysis(bad.turns)
    assert g["qa"]["score"] >= 80 and g["resolved"] and not g["escalated"]
    assert b["qa"]["score"] <= 50 and b["escalated"]
    assert set(b["qa"]["critical_failures"]) >= {"No unauthorised promises"}
    assert g["intent"] == "billing_dispute"


def test_criteria_cite_evidence():
    result = qa.evaluate(_run(SCENARIOS[0]["script"]).turns)
    greeting = next(c for c in result["criteria"] if c["key"] == "greeting")
    assert greeting["passed"] and greeting["evidence_seq"] == 0 and "thank you for calling" in greeting["evidence"].lower()


def test_na_criteria_redistribute_weight():
    call = _run([("agent", "Hello, my name is Asha. How can I help?"), ("customer", "what are your working hours")])
    result = qa.evaluate(call.turns)
    hold = next(c for c in result["criteria"] if c["key"] == "hold")
    assert hold["score"] is None and hold["passed"] is None


def test_live_insights_have_suggestions():
    call = _run(SCENARIOS[1]["script"][:8])
    ins = call.insights()
    assert ins["risk"]["value"] >= 70
    kinds = {s["type"] for s in ins["suggestions"]}
    assert "escalation" in kinds
    assert ins["intent"]["key"] in {"technical_issue", "complaint_feedback"}


def test_card_number_redacted_in_live_call():
    call = _run(SCENARIOS[1]["script"][:4])
    assert "[CARD]" in call.turns[3]["text"] and call.pii_count >= 1


def test_parse_transcript():
    pairs = parse_transcript("Agent: Hello there\nCustomer: my bill is wrong\nit is too high\n[00:12] Rep: sorry")
    assert pairs == [("agent", "Hello there"), ("customer", "my bill is wrong it is too high"), ("agent", "sorry")]


def test_knowledge_search():
    idx = KnowledgeIndex()
    idx.rebuild([Doc("1", "Refund timelines", "Refunds", "UPI refunds take 1-3 days", ("refund",)),
                 Doc("2", "Router troubleshooting", "Technical", "restart the router", ("wifi",))])
    assert idx.search("when will my refund come")[0][0].id == "1"
    assert idx.search("wifi router not working")[0][0].id == "2"
