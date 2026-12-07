import uuid

from app.demo_data import SCENARIOS


def test_health_is_public(client):
    r = client.get("/api/health")
    assert r.status_code == 200 and r.json()["status"] == "ok" and r.json()["demo_mode"] is True


def test_everything_else_requires_auth(client):
    for path in ("/api/calls", "/api/analytics/overview", "/api/users", "/api/knowledge", "/api/auth/me"):
        assert client.get(path).status_code == 401, path
    assert client.get("/api/calls", headers={"Authorization": "Bearer garbage"}).status_code == 401


def test_login_with_password_and_bad_password(client):
    ok = client.post("/api/auth/login", json={"email": "supervisor@vaanitel.demo", "password": "Demo@2026"})
    assert ok.status_code == 200 and ok.json()["user"]["role"] == "supervisor"
    bad = client.post("/api/auth/login", json={"email": "supervisor@vaanitel.demo", "password": "nope"})
    assert bad.status_code == 401


def test_rbac(client, admin, supervisor, agent):
    assert client.get("/api/users", headers=agent).status_code == 403
    assert client.get("/api/users", headers=supervisor).status_code == 200
    assert client.post("/api/users", headers=supervisor, json={"name": "X Y", "email": "x@y.io", "role": "agent"}).status_code == 403
    assert client.get("/api/analytics/agents", headers=agent).status_code == 403
    assert client.get("/api/api-keys", headers=supervisor).status_code == 403
    assert client.get("/api/audit", headers=admin).status_code == 200
    assert client.post("/api/knowledge", headers=agent, json={"title": "abc", "category": "x1", "content": "0123456789 content"}).status_code == 403


def test_agent_sees_only_own_calls(client, supervisor, agent):
    me = client.get("/api/auth/me", headers=agent).json()["user"]["id"]
    mine = client.get("/api/calls", headers=agent, params={"limit": 100}).json()
    assert all(c["agent"]["id"] == me for c in mine["items"] if c.get("agent"))
    everyone = client.get("/api/calls", headers=supervisor, params={"limit": 100}).json()
    assert everyone["total"] == 40 and everyone["total"] > mine["total"]
    other = next(c for c in everyone["items"] if c["agent"] and c["agent"]["id"] != me)
    assert client.get(f"/api/calls/{other['id']}", headers=agent).status_code == 404


def test_seeded_analytics(client, supervisor):
    o = client.get("/api/analytics/overview", headers=supervisor).json()
    assert o["kpis"]["total_calls"] == 40 and 0 < o["kpis"]["avg_qa"] <= 100
    assert len(o["daily"]) == 30 and o["intents"]
    agents = client.get("/api/analytics/agents", headers=supervisor).json()
    assert agents and agents[0]["avg_qa"] >= agents[-1]["avg_qa"]
    assert len(client.get("/api/analytics/qa", headers=supervisor).json()["criteria"]) == 17


def test_live_call_flow_with_wrapup(client, agent, supervisor):
    call = client.post("/api/calls", headers=agent, json={"customer_name": "Test", "customer_phone": "+91 9876543210"}).json()
    assert call["status"] == "live" and call["customer_phone"] == "+91 98******10"
    for speaker, text in SCENARIOS[0]["script"]:
        r = client.post(f"/api/calls/{call['id']}/utterances", headers=agent, json={"speaker": speaker, "text": text})
        assert r.status_code == 200
    assert any(c["id"] == call["id"] for c in client.get("/api/calls/live", headers=supervisor).json())
    assert client.post(f"/api/calls/{call['id']}/coach", headers=supervisor, json={"text": "Offer the waiver"}).status_code == 200
    assert client.post(f"/api/calls/{call['id']}/coach", headers=agent, json={"text": "x"}).status_code == 403
    done = client.post(f"/api/calls/{call['id']}/end", headers=agent, json={"csat": 5}).json()
    assert done["status"] == "completed" and done["qa_score"] > 0 and done["summary"]
    assert client.get("/api/auth/me", headers=agent).json()["user"]["status"] == "wrap_up"
    w = client.post(f"/api/calls/{call['id']}/wrap-up", headers=agent, json={"disposition": "Resolved", "notes": "Refund raised"})
    assert w.status_code == 200 and w.json()["disposition"] == "Resolved"
    assert client.get("/api/auth/me", headers=agent).json()["user"]["status"] == "available"


def test_websocket_requires_token_and_streams(client, agent):
    call = client.post("/api/calls", headers=agent, json={"customer_name": "WS"}).json()
    with client.websocket_connect(f"/ws/calls/{call['id']}") as ws:
        assert ws.receive_json()["type"] == "error"
    token = agent["Authorization"].split()[1]
    with client.websocket_connect(f"/ws/calls/{call['id']}?token={token}") as ws:
        assert ws.receive_json()["type"] == "snapshot"
        ws.send_json({"type": "utterance", "speaker": "customer", "text": "I was charged twice for my recharge"})
        kinds = {ws.receive_json()["type"] for _ in range(2)}
        assert {"utterance", "insights"} <= kinds
        ws.send_json({"type": "end"})
        while (msg := ws.receive_json())["type"] != "call_ended":
            pass
        assert msg["call"]["status"] == "completed"


def test_signup_creates_isolated_workspace(client):
    email = f"owner-{uuid.uuid4().hex[:6]}@acme.io"
    r = client.post("/api/auth/signup", json={"company": "Acme Telecom", "name": "Owner One", "email": email, "password": "Str0ng!pass"})
    assert r.status_code == 201, r.text
    h = {"Authorization": f"Bearer {r.json()['token']}"}
    assert r.json()["user"]["role"] == "admin" and r.json()["org"]["slug"].startswith("acme-telecom")
    assert client.get("/api/calls", headers=h).json()["total"] == 0
    assert len(client.get("/api/users", headers=h).json()) == 1
    assert client.get("/api/knowledge", headers=h).json()  # starter KB
    assert client.post("/api/auth/signup", json={"company": "Dup", "name": "Dup", "email": email, "password": "Str0ng!pass"}).status_code == 409
    weak = client.post("/api/auth/signup", json={"company": "W", "name": "We", "email": "w@w.io", "password": "password"})
    assert weak.status_code == 422

    created = client.post("/api/users", headers=h, json={"name": "New Agent", "email": f"a-{email}", "role": "agent"}).json()
    login = client.post("/api/auth/login", json={"email": f"a-{email}", "password": created["temporary_password"]})
    assert login.status_code == 200 and login.json()["user"]["must_change_password"] is True


def test_demo_accounts_are_protected(client, admin):
    users = client.get("/api/users", headers=admin).json()
    sup = next(u for u in users if u["role"] == "supervisor")
    assert client.patch(f"/api/users/{sup['id']}", headers=admin, json={"active": False}).status_code == 403
    assert client.post("/api/auth/password", headers=admin, json={"current_password": "Demo@2026", "new_password": "Other!pass1"}).status_code == 403


def test_api_key_ingest(client, admin, supervisor):
    key = client.post("/api/api-keys", headers=admin, json={"name": "Dialer"}).json()
    assert key["key"].startswith("vd_live_")
    assert client.post("/api/v1/calls", json={}).status_code == 401
    k = {"X-API-Key": key["key"]}
    call = client.post("/api/v1/calls", headers=k, json={"agent_email": "priya@vaanitel.demo", "customer_name": "API"}).json()
    seg = client.post(f"/api/v1/calls/{call['call_id']}/segments", headers=k, json={"segments": [
        {"speaker": "agent", "text": "Thank you for calling VaaniTel, this is Priya. How can I help?"},
        {"speaker": "customer", "text": "My internet has been down since morning"}]})
    assert seg.status_code == 200 and seg.json()["accepted"] == 2
    end = client.post(f"/api/v1/calls/{call['call_id']}/end", headers=k).json()
    assert end["status"] == "completed" and end["source"] == "api"
    client.delete(f"/api/api-keys/{key['id']}", headers=admin)
    assert client.get(f"/api/v1/calls/{call['call_id']}", headers=k).status_code == 401


def test_public_support_page(client, supervisor):
    info = client.get("/api/public/vaanitel").json()
    assert info["name"] == "VaaniTel"
    assert client.get("/api/public/no-such-company").status_code == 404
    s = client.post("/api/public/vaanitel/sessions", json={"customer_name": "Guest"}).json()
    r = client.post(f"/api/public/vaanitel/sessions/{s['call_id']}/messages", json={"text": "How do I get a refund for a failed payment?"}).json()
    assert r["messages"][1]["speaker"] == "ai"
    r = client.post(f"/api/public/vaanitel/sessions/{s['call_id']}/messages", json={"text": "This is useless, I want to talk to a human"}).json()
    assert r["escalate"] is True
    cb = client.post(f"/api/public/vaanitel/sessions/{s['call_id']}/callback", json={"name": "Guest", "phone": "+91 9876543210"})
    assert cb.status_code == 201
    assert any(c["call_id"] == s["call_id"] for c in client.get("/api/callbacks", headers=supervisor).json())
    assert client.post(f"/api/public/vaanitel/sessions/{s['call_id']}/end").json()["ok"]
