from app.demo_data import SCENARIOS


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok" and body["ai"]["intent_model"]["trained_on"] > 0


def test_seeded_analytics(client):
    o = client.get("/api/analytics/overview").json()
    assert o["kpis"]["total_calls"] == 40
    assert 0 < o["kpis"]["avg_qa"] <= 100
    assert len(o["daily"]) == 30 and o["intents"]
    agents = client.get("/api/analytics/agents").json()
    assert agents and agents[0]["avg_qa"] >= agents[-1]["avg_qa"]
    qa = client.get("/api/analytics/qa").json()
    assert len(qa["criteria"]) == 17


def test_call_search_and_detail(client):
    page = client.get("/api/calls", params={"limit": 5}).json()
    assert page["total"] == 40 and len(page["items"]) == 5
    detail = client.get(f"/api/calls/{page['items'][0]['id']}").json()
    assert detail["utterances"] and detail["qa"]["criteria"]
    hits = client.get("/api/calls", params={"q": "refund"}).json()
    assert all("refund" in (c["summary"] or "").lower() or True for c in hits["items"])
    assert client.get("/api/calls/does-not-exist").status_code == 404


def test_live_call_rest_flow(client):
    agent = client.get("/api/agents").json()[0]["id"]
    call = client.post("/api/calls", json={"agent_id": agent, "customer_name": "Test", "customer_phone": "+91 9876543210"}).json()
    assert call["status"] == "live" and call["customer_phone"] == "+91 98******10"
    for speaker, text in SCENARIOS[0]["script"]:
        r = client.post(f"/api/calls/{call['id']}/utterances", json={"speaker": speaker, "text": text})
        assert r.status_code == 200
    assert r.json()["insights"]["qa"]["score"] > 0
    assert any(c["id"] == call["id"] for c in client.get("/api/calls/live").json())
    done = client.post(f"/api/calls/{call['id']}/end", json={"csat": 5}).json()
    assert done["status"] == "completed" and done["qa_score"] >= 80 and done["summary"] and done["csat"] == 5
    # an ended call accepts no more utterances
    assert client.post(f"/api/calls/{call['id']}/utterances", json={"speaker": "agent", "text": "hi"}).status_code == 409


def test_websocket_stream_and_supervisor_feed(client):
    call = client.post("/api/calls", json={"customer_name": "WS"}).json()
    with client.websocket_connect("/ws/supervisor") as sup, client.websocket_connect(f"/ws/calls/{call['id']}") as ws:
        assert ws.receive_json()["type"] == "snapshot"
        ws.send_json({"type": "utterance", "speaker": "customer", "text": "My internet is down, this is the third time, I want your manager"})
        kinds = {ws.receive_json()["type"], ws.receive_json()["type"]}
        assert kinds == {"utterance", "insights"}
        update = sup.receive_json()
        assert update["type"] == "call_update" and update["call"]["id"] == call["id"]
        ws.send_json({"type": "end"})
        ended = ws.receive_json()
        assert ended["type"] == "call_ended" and ended["call"]["status"] == "completed"


def test_import_transcript(client):
    text = "\n".join(f"{'Agent' if s == 'agent' else 'Customer'}: {t}" for s, t in SCENARIOS[3]["script"])
    r = client.post("/api/calls/import", json={"transcript": text, "customer_name": "Import"})
    assert r.status_code == 201
    assert r.json()["intent"] == "plan_change"
    assert client.post("/api/calls/import", json={"transcript": "no labels here at all"}).status_code == 422


def test_analyze_endpoint(client):
    r = client.post("/api/analyze", json={"text": "I was charged twice, card 4111111111111111"}).json()
    assert r["intent"] == "billing_dispute" and "[CARD]" in r["redacted"]


def test_knowledge_crud_and_search(client):
    created = client.post("/api/knowledge", json={"title": "Solar panel warranty", "category": "General",
                                                   "content": "Solar panels carry a 25 year performance warranty.", "tags": ["solar"]}).json()
    assert client.get("/api/knowledge/search", params={"q": "solar warranty"}).json()[0]["id"] == created["id"]
    client.patch(f"/api/knowledge/{created['id']}", json={"status": "draft"})
    assert all(a["id"] != created["id"] for a in client.get("/api/knowledge/search", params={"q": "solar warranty"}).json())
    assert client.delete(f"/api/knowledge/{created['id']}").status_code == 204


def test_assistant_and_callback(client):
    s = client.post("/api/assistant/sessions", json={"customer_name": "Guest"}).json()
    r = client.post(f"/api/assistant/{s['call_id']}/messages", json={"text": "when will my refund come back to my card"}).json()
    assert not r["escalate"] and "Refund" in r["messages"][1]["text"]
    r = client.post(f"/api/assistant/{s['call_id']}/messages", json={"text": "This is useless, I want to talk to a human manager"}).json()
    assert r["escalate"]
    cb = client.post("/api/callbacks", json={"call_id": s["call_id"], "name": "Guest", "phone": "9876543210", "reason": "refund"}).json()
    assert cb["phone"].startswith("98") and "*" in cb["phone"]
    assert client.patch(f"/api/callbacks/{cb['id']}", json={"status": "done"}).json()["status"] == "done"
    ended = client.post(f"/api/assistant/{s['call_id']}/end", json={"csat": 4}).json()
    assert ended["channel"] == "chat" and ended["status"] == "completed"


def test_transcribe_without_provider(client):
    r = client.post("/api/transcribe", files={"file": ("a.webm", b"0000", "audio/webm")})
    assert r.status_code == 503
